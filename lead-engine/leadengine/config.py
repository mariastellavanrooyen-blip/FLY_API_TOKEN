"""Settings, read from environment variables (see .env.example)."""
import os
from pathlib import Path


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


if os.name == "nt" and os.environ.get("LOCALAPPDATA"):  # Windows laptop: keep data out of the code folder
    _DEFAULT_DATA = Path(os.environ["LOCALAPPDATA"]) / "SeamwiseLeads" / "data"
else:
    _DEFAULT_DATA = Path(__file__).resolve().parent.parent / "data"
DATA_DIR = Path(os.environ.get("LEAD_DATA_DIR", _DEFAULT_DATA))
DB_PATH = DATA_DIR / "leads.db"
BACKUP_DIR = DATA_DIR / "backups"

# Google Places API (New). Leave empty to run on the free sources only.
GOOGLE_PLACES_API_KEY = os.environ.get("GOOGLE_PLACES_API_KEY", "")
# Our own daily ceiling on Places calls, kept under Google's free monthly allowance.
GOOGLE_DAILY_CALL_LIMIT = _int("GOOGLE_DAILY_CALL_LIMIT", 30)

# Use OpenStreetMap (free, no key) as an extra source.
USE_OPENSTREETMAP = os.environ.get("USE_OPENSTREETMAP", "1") == "1"

# Try likely website addresses (firmname.co.za ...) for firms listed without one. Free.
USE_WEBSITE_FINDER = os.environ.get("USE_WEBSITE_FINDER", "1") == "1"
WEBSITE_FINDER_PER_CYCLE = _int("WEBSITE_FINDER_PER_CYCLE", 20)
# Circling back for missing emails: firms per round, tries per firm, days between tries.
EMAIL_FINDER_PER_CYCLE = _int("EMAIL_FINDER_PER_CYCLE", 10)
EMAIL_MAX_ATTEMPTS = _int("EMAIL_MAX_ATTEMPTS", 3)
EMAIL_RETRY_DAYS = _int("EMAIL_RETRY_DAYS", 7)
# Web search for firms whose website can't be guessed: free DuckDuckGo results, or Brave with a key.
USE_WEB_SEARCH = os.environ.get("USE_WEB_SEARCH", "1") == "1"
WEB_SEARCH_PER_DAY = _int("WEB_SEARCH_PER_DAY", 300)
WEB_SEARCH_GAP = _int("WEB_SEARCH_GAP", 30)  # seconds between searches (plus up to half again, at random)
BRAVE_SEARCH_KEY = os.environ.get("BRAVE_SEARCH_KEY", "")
WEB_SEARCH_USER_AGENT = os.environ.get(
    "WEB_SEARCH_USER_AGENT", "Mozilla/5.0 (compatible; SeamwiseLeadBot/1.0; +https://www.seamwise.co.za)")

# Law Society of South Africa public membership list (free, adds named attorneys).
USE_LSSA = os.environ.get("USE_LSSA", "1") == "1"

# How long the worker rests between search jobs, in seconds.
WORKER_PAUSE_SECONDS = _int("WORKER_PAUSE_SECONDS", 45)
# A town + category is searched again only after this many days.
RESEARCH_AFTER_DAYS = _int("RESEARCH_AFTER_DAYS", 30)

# Backups: passphrase that encrypts them, rclone remote to copy them to.
BACKUP_PASSPHRASE = os.environ.get("BACKUP_PASSPHRASE", "")
BACKUP_REMOTE = os.environ.get("BACKUP_REMOTE", "" if os.name == "nt" else "gdrive:SeamwiseLeadBackups")
# Laptop: a folder that Google Drive for desktop syncs (e.g. G:\My Drive\Seamwise backups).
BACKUP_COPY_DIR = os.environ.get("BACKUP_COPY_DIR", "")
BACKUP_KEEP_DRIVE = _int("BACKUP_KEEP_DRIVE", 30)
BACKUP_KEEP_LOCAL = _int("BACKUP_KEEP_LOCAL", 7)

# Daily email of top new leads (sent by the seamwise-digest timer at 07:00 SAST).
DIGEST_ENABLED = os.environ.get("DIGEST_ENABLED", "1") == "1"
DIGEST_TO = os.environ.get("DIGEST_TO", "")
DIGEST_FROM = os.environ.get("DIGEST_FROM", "")
DIGEST_TOP_N = _int("DIGEST_TOP_N", 10)
DIGEST_MIN_SCORE = _int("DIGEST_MIN_SCORE", 40)
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "")
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = _int("SMTP_PORT", 587)
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")

# Cold email drafts: who signs them (leave blank for "The Seamwise team").
OUTREACH_SENDER_NAME = os.environ.get("OUTREACH_SENDER_NAME", "")
OUTREACH_SENDER_TITLE = os.environ.get("OUTREACH_SENDER_TITLE", "")
OUTREACH_SENDER_PHONE = os.environ.get("OUTREACH_SENDER_PHONE", "")
OUTREACH_WEBSITE = os.environ.get("OUTREACH_WEBSITE", "www.seamwise.co.za")

# Daily goal: a lead counts as qualified when its ICP score reaches QUALIFIED_SCORE.
QUALIFIED_SCORE = _int("QUALIFIED_SCORE", 40)
DAILY_GOAL_MIN = _int("DAILY_GOAL_MIN", 50)
DAILY_GOAL_MAX = _int("DAILY_GOAL_MAX", 100)
# Website checks run this many at a time; leads are re-checked after RECHECK_DAYS.
CHECK_WORKERS = _int("CHECK_WORKERS", 5)
RECHECK_DAYS = _int("RECHECK_DAYS", 30)

# Laptop mode (leadengine.desktop): dashboard port, and whether to stop Windows
# going to sleep on its own while plugged in (closing the lid still sleeps).
DESKTOP_PORT = _int("DESKTOP_PORT", 8000)
KEEP_AWAKE = os.environ.get("KEEP_AWAKE", "1") == "1"
# Hour (South African time) after which the daily email goes out, or on the first start after it.
DIGEST_HOUR = _int("DIGEST_HOUR", 7)

# Web security
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "1") == "1"
SESSION_HOURS = _int("SESSION_HOURS", 12)

USER_AGENT = "SeamwiseLeadBot/1.0 (+https://www.seamwise.co.za)"
