"""Login: Argon2 password hashes, required 2FA codes (TOTP), server-side sessions, lockout."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError

from . import config, db

ph = PasswordHasher()
MAX_FAILURES = 5
LOCKOUT_MINUTES = 15
MIN_PASSWORD_LENGTH = 12


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_user(conn, username: str, password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters")
    secret = pyotp.random_base32()
    conn.execute(
        "INSERT INTO users(username, password_hash, totp_secret, created_at) VALUES (?,?,?,?) "
        "ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, totp_secret=excluded.totp_secret",
        (username, ph.hash(password), secret, db.now()),
    )
    conn.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE username=?)", (username,))
    conn.commit()
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="Seamwise Lead Engine")


def _recent_failures(conn, key: str) -> int:
    since = (datetime.now(timezone.utc) - timedelta(minutes=LOCKOUT_MINUTES)).isoformat()
    conn.execute("DELETE FROM login_attempts WHERE at < ?", (since,))
    return conn.execute("SELECT COUNT(*) FROM login_attempts WHERE key=?", (key,)).fetchone()[0]


def is_locked(conn, ip: str, username: str) -> bool:
    return any(_recent_failures(conn, k) >= MAX_FAILURES for k in (f"ip:{ip}", f"user:{username.lower()}"))


def record_failure(conn, ip: str, username: str) -> None:
    for k in (f"ip:{ip}", f"user:{username.lower()}"):
        conn.execute("INSERT INTO login_attempts(key, at) VALUES (?,?)", (k, db.now()))
    conn.commit()


def verify_login(conn, username: str, password: str, code: str):
    user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if not user:
        ph.hash(password)  # same work either way, so timing doesn't reveal usernames
        return None
    try:
        ph.verify(user["password_hash"], password)
    except (VerificationError, InvalidHashError):
        return None
    if not pyotp.TOTP(user["totp_secret"]).verify((code or "").replace(" ", ""), valid_window=1):
        return None
    if ph.check_needs_rehash(user["password_hash"]):
        conn.execute("UPDATE users SET password_hash=? WHERE id=?", (ph.hash(password), user["id"]))
    conn.execute("DELETE FROM login_attempts WHERE key=?", (f"user:{username.lower()}",))
    conn.commit()
    return user


def new_session(conn, user_id: int) -> tuple[str, str]:
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    expires = datetime.now(timezone.utc) + timedelta(hours=config.SESSION_HOURS)
    conn.execute(
        "INSERT INTO sessions(token_hash, user_id, csrf_token, expires_at, created_at) VALUES (?,?,?,?,?)",
        (_hash_token(token), user_id, csrf, expires.isoformat(), db.now()),
    )
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (db.now(),))
    conn.commit()
    return token, csrf


def get_session(conn, token: str | None):
    if not token:
        return None
    return conn.execute(
        "SELECT s.*, u.username FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash=? AND s.expires_at > ?",
        (_hash_token(token), db.now()),
    ).fetchone()


def end_session(conn, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash=?", (_hash_token(token),))
    conn.commit()


def csrf_ok(sess, header_value: str | None) -> bool:
    return bool(header_value) and hmac.compare_digest(sess["csrf_token"], header_value)
