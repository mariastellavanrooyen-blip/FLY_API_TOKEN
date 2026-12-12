"""Encrypted backups: consistent SQLite snapshot -> gzip -> AES-256-GCM -> Google Drive.

File format: b"SWLB1" | 16-byte salt | 12-byte nonce | ciphertext.
The key comes from BACKUP_PASSPHRASE via scrypt; without the passphrase a
backup cannot be read, so keep it somewhere safe (e.g. a password manager)."""
import gzip
import os
import shutil
import sqlite3
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from . import config, db

MAGIC = b"SWLB1"


def _key(passphrase: str, salt: bytes) -> bytes:
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(passphrase.encode())


def encrypt(data: bytes, passphrase: str) -> bytes:
    salt, nonce = os.urandom(16), os.urandom(12)
    return MAGIC + salt + nonce + AESGCM(_key(passphrase, salt)).encrypt(nonce, data, MAGIC)


def decrypt(blob: bytes, passphrase: str) -> bytes:
    if not blob.startswith(MAGIC):
        raise ValueError("Not a Seamwise lead backup")
    salt, nonce, ct = blob[5:21], blob[21:33], blob[33:]
    return AESGCM(_key(passphrase, salt)).decrypt(nonce, ct, MAGIC)


def make_backup(passphrase: str | None = None, upload: bool = True) -> dict:
    passphrase = passphrase or config.BACKUP_PASSPHRASE
    if len(passphrase) < 12:
        raise RuntimeError("Set BACKUP_PASSPHRASE (12+ characters) before backing up")
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    out = config.BACKUP_DIR / f"leads-{stamp}.db.gz.enc"

    with tempfile.TemporaryDirectory() as tmp:
        snap = Path(tmp) / "snap.db"
        src = db.connect()
        dst = sqlite3.connect(snap)
        src.backup(dst)  # consistent copy even while the worker is writing
        dst.close()
        out.write_bytes(encrypt(gzip.compress(snap.read_bytes()), passphrase))
    os.chmod(out, 0o600)

    old = sorted(config.BACKUP_DIR.glob("leads-*.db.gz.enc"))[:-config.BACKUP_KEEP_LOCAL]
    for f in old:
        f.unlink()

    uploaded, upload_error = False, None
    if upload and config.BACKUP_REMOTE:
        if shutil.which("rclone"):
            r = subprocess.run(["rclone", "copy", str(out), config.BACKUP_REMOTE],
                               capture_output=True, text=True, timeout=600)
            uploaded = r.returncode == 0
            upload_error = None if uploaded else r.stderr.strip()[-500:]
        else:
            upload_error = "rclone is not installed"

    if upload and config.BACKUP_COPY_DIR:  # laptop: Google Drive for desktop syncs this folder
        try:
            dest = Path(config.BACKUP_COPY_DIR)
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(out, dest / out.name)
            for f in sorted(dest.glob("leads-*.db.gz.enc"))[:-config.BACKUP_KEEP_DRIVE]:
                f.unlink()
            uploaded, upload_error = True, None
        except OSError as e:
            upload_error = f"could not copy to {config.BACKUP_COPY_DIR}: {e}"

    conn = db.connect()
    db.init(conn)
    conn.execute("UPDATE worker_status SET last_backup=? WHERE id=1",
                 (f"{db.now()} ({'copied to Google Drive' if uploaded else 'local only: ' + (upload_error or 'no Drive folder set')})",))
    db.audit(conn, "system", "backup", f"{out.name} uploaded={uploaded} {upload_error or ''}")
    conn.close()
    return {"file": str(out), "uploaded": uploaded, "error": upload_error}


def restore(backup_file: str, passphrase: str, target: str) -> None:
    data = gzip.decompress(decrypt(Path(backup_file).read_bytes(), passphrase))
    Path(target).write_bytes(data)
