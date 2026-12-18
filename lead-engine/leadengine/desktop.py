"""Laptop mode: the whole engine in one program, for a Windows laptop with no server.

    pythonw -m leadengine.desktop          (started by Windows at log-in, no window)
    python  -m leadengine.desktop --open   (start it by hand and open the dashboard)

One process runs:
  - the dashboard at http://localhost:8000 (this computer only),
  - the search engine (same loop as the server's worker),
  - a small scheduler that makes the nightly backup and sends the 07:00 email,
    catching up when the laptop was off or asleep at the usual time,
  - optionally, a request that Windows doesn't go to sleep on its own while plugged in.
"""
import ctypes
import logging
import logging.handlers
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta, timezone

from . import backup, config, db, digest, worker

log = logging.getLogger("leadengine.desktop")
BACKUP_EVERY = timedelta(hours=20)  # "nightly", but forgiving of a laptop that was off at midnight
CHECK_EVERY_SECONDS = 300


def _setup_logging() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(config.DATA_DIR / "engine.log", maxBytes=2_000_000,
                                                   backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if sys.stderr:  # not under pythonw
        root.addHandler(logging.StreamHandler())


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        t = datetime.fromisoformat(value.split(" ")[0])
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def backup_due(last_backup: str | None, now: datetime) -> bool:
    """worker_status.last_backup looks like '2026-12-12T00:00:05+00:00 (copied to Google Drive)'."""
    last = _parse_time(last_backup)
    return last is None or now - last >= BACKUP_EVERY


def digest_due(last_sent: str | None, now: datetime, hour: int) -> bool:
    """Due once per South African day, at or after `hour`, the first time the laptop is on."""
    sa_now = now.astimezone(db.SAST)
    if sa_now.hour < hour:
        return False
    last = _parse_time(last_sent)
    return last is None or last.astimezone(db.SAST).date() < sa_now.date()


def scheduler(stop: threading.Event) -> None:
    while not stop.is_set():
        now = datetime.now(timezone.utc)
        try:
            conn = db.connect()
            db.init(conn)
            ws = conn.execute("SELECT last_backup FROM worker_status WHERE id=1").fetchone()
            sent = conn.execute("SELECT value FROM meta WHERE key='last_digest_at'").fetchone()
            conn.close()
            if len(config.BACKUP_PASSPHRASE) >= 12 and backup_due(ws[0] if ws else None, now):
                log.info("Backup: %s", backup.make_backup())
            if config.DIGEST_ENABLED and not digest.configured() and \
                    digest_due(sent[0] if sent else None, now, config.DIGEST_HOUR):
                log.info("Daily email: %s", digest.run())
        except Exception:
            log.exception("Scheduled task failed; trying again in %d minutes", CHECK_EVERY_SECONDS // 60)
        stop.wait(CHECK_EVERY_SECONDS)


def keep_awake(stop: threading.Event) -> None:
    """Windows only. While on mains power, ask Windows not to sleep on its own.
    It stops asking as soon as the laptop runs on battery. Closing the lid still sleeps."""
    if os.name != "nt" or not config.KEEP_AWAKE:
        return
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001

    class PowerStatus(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

    kernel = ctypes.windll.kernel32
    status = PowerStatus()
    while not stop.is_set():
        plugged = kernel.GetSystemPowerStatus(ctypes.byref(status)) and status.ACLineStatus == 1
        kernel.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if plugged else 0))
        stop.wait(60)
    kernel.SetThreadExecutionState(ES_CONTINUOUS)


def already_running(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def open_dashboard(url: str) -> None:
    if shutil.which("termux-open-url"):  # Android tablet: Termux opens Chrome this way
        subprocess.run(["termux-open-url", url], check=False)
    else:
        webbrowser.open(url)


def main() -> None:
    _setup_logging()
    port = config.DESKTOP_PORT
    url = f"http://localhost:{port}"
    if already_running(port):
        log.info("Already running at %s", url)
        if "--open" in sys.argv:
            open_dashboard(url)
        return

    import uvicorn  # imported late so a second copy exits quickly

    conn = db.connect()  # create the database once, before the dashboard, scheduler and search loop share it
    db.init(conn)
    conn.close()

    server = uvicorn.Server(uvicorn.Config("leadengine.app:app", host="127.0.0.1", port=port,
                                           log_config=None, access_log=False))
    server.install_signal_handlers = lambda: None  # the search loop owns Ctrl+C
    stop = threading.Event()
    threads = [threading.Thread(target=server.run, name="dashboard", daemon=True),
               threading.Thread(target=scheduler, args=(stop,), name="scheduler", daemon=True),
               threading.Thread(target=keep_awake, args=(stop,), name="keep-awake", daemon=True)]
    for t in threads:
        t.start()
    log.info("Seamwise Lead Engine started: dashboard at %s, data in %s", url, config.DATA_DIR)

    if "--open" in sys.argv:
        for _ in range(50):
            if already_running(port):
                break
            time.sleep(0.2)
        open_dashboard(url)
    try:
        worker.loop()  # runs until Ctrl+C, log-off or shut-down
    finally:
        stop.set()
        server.should_exit = True
        log.info("Stopped")


if __name__ == "__main__":
    main()
