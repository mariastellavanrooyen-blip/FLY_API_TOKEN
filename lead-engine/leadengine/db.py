"""SQLite database: schema, connection and lead upserts."""
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id              INTEGER PRIMARY KEY,
    dedupe_key      TEXT UNIQUE NOT NULL,
    company         TEXT NOT NULL,
    sector          TEXT NOT NULL,
    town            TEXT,
    province        TEXT,
    address         TEXT,
    phone           TEXT,
    website         TEXT,
    email           TEXT,
    email_type      TEXT,            -- generic | named
    contact_name    TEXT,
    contact_role    TEXT,
    rating          REAL,
    review_count    INTEGER,
    size_band       TEXT,            -- small | medium | large | unknown
    site_checks     TEXT,            -- JSON from the website check
    icp_score       INTEGER DEFAULT 0,
    reasons         TEXT,            -- JSON list of why it was flagged
    status          TEXT DEFAULT 'new',  -- new | contacted | replied | won | lost | excluded
    notes           TEXT DEFAULT '',
    sources         TEXT,            -- JSON list
    source_ids      TEXT,            -- JSON map source -> id
    enriched_at     TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_leads_score ON leads(icp_score DESC);
CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads(phone);

CREATE TABLE IF NOT EXISTS do_not_contact (
    id          INTEGER PRIMARY KEY,
    value       TEXT UNIQUE NOT NULL,  -- email, domain or phone
    reason      TEXT,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS search_jobs (
    id            INTEGER PRIMARY KEY,
    town          TEXT NOT NULL,
    category      TEXT NOT NULL,
    source        TEXT NOT NULL,
    last_run_at   TEXT,
    last_found    INTEGER DEFAULT 0,
    last_error    TEXT,
    UNIQUE(town, category, source)
);

CREATE TABLE IF NOT EXISTS api_usage (
    day     TEXT NOT NULL,
    api     TEXT NOT NULL,
    calls   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(day, api)
);

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY,
    username        TEXT UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    totp_secret     TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash  TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id),
    csrf_token  TEXT NOT NULL,
    expires_at  TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS login_attempts (
    id          INTEGER PRIMARY KEY,
    key         TEXT NOT NULL,
    at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY,
    at          TEXT NOT NULL,
    actor       TEXT NOT NULL,
    action      TEXT NOT NULL,
    detail      TEXT
);

-- What happened to a lead over time: qualified, requalified, rating_drop, website_down ...
CREATE TABLE IF NOT EXISTS lead_events (
    id          INTEGER PRIMARY KEY,
    lead_id     INTEGER NOT NULL REFERENCES leads(id),
    at          TEXT NOT NULL,
    kind        TEXT NOT NULL,
    detail      TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_lead ON lead_events(lead_id, kind);
CREATE INDEX IF NOT EXISTS idx_events_kind ON lead_events(kind, id);

-- One row per search run, for the yield report and smarter scheduling.
CREATE TABLE IF NOT EXISTS job_runs (
    id          INTEGER PRIMARY KEY,
    job_id      INTEGER NOT NULL,
    source      TEXT NOT NULL,
    town        TEXT NOT NULL,
    category    TEXT NOT NULL,
    ran_at      TEXT NOT NULL,
    calls       INTEGER NOT NULL DEFAULT 0,
    results     INTEGER NOT NULL DEFAULT 0,
    new_leads   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_runs_job ON job_runs(job_id);

-- One row per Google keyword search, to learn which keywords find qualified leads.
CREATE TABLE IF NOT EXISTS phrase_runs (
    id          INTEGER PRIMARY KEY,
    job_id      INTEGER NOT NULL,
    category    TEXT NOT NULL,
    phrase      TEXT NOT NULL,
    town        TEXT NOT NULL,
    ran_at      TEXT NOT NULL,
    calls       INTEGER NOT NULL DEFAULT 0,
    results     INTEGER NOT NULL DEFAULT 0,
    new_leads   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_phrase_runs ON phrase_runs(category, phrase);
CREATE INDEX IF NOT EXISTS idx_phrase_runs_town ON phrase_runs(town, category);

CREATE TABLE IF NOT EXISTS meta (
    key     TEXT PRIMARY KEY,
    value   TEXT
);

CREATE TABLE IF NOT EXISTS worker_status (
    id          INTEGER PRIMARY KEY CHECK (id = 1),
    heartbeat   TEXT,
    current     TEXT,
    last_backup TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path=None) -> sqlite3.Connection:
    path = path or config.DB_PATH
    if str(path) != ":memory:":
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False: FastAPI may hand one request's connection between threads.
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


# Columns added after the first release; added in place on existing databases.
LATER_COLUMNS = {
    "leads": [("qualified_at", "TEXT"), ("found_by_job", "INTEGER"), ("checked_at", "TEXT"),
              ("found_by_phrase", "TEXT"), ("website_searched_at", "TEXT"),
              ("web_searched_at", "TEXT"), ("email_attempts", "INTEGER"), ("email_searched_at", "TEXT")],
}


def init(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    for table, cols in LATER_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, kind in cols:
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_qualified ON leads(qualified_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_job ON leads(found_by_job)")
    conn.execute("INSERT OR IGNORE INTO worker_status(id) VALUES (1)")
    _backfill_qualified(conn)
    conn.commit()


def _backfill_qualified(conn) -> None:
    """One-off for databases from before the goal tracker: mark already-qualified
    leads as qualified on the day they were found, without flooding the next email."""
    if conn.execute("SELECT 1 FROM meta WHERE key='qualified_backfilled'").fetchone():
        return
    rows = conn.execute(
        "SELECT id, created_at FROM leads WHERE icp_score >= ? AND qualified_at IS NULL "
        "AND status NOT IN ('excluded','do_not_contact')", (config.QUALIFIED_SCORE,)).fetchall()
    for r in rows:
        conn.execute("UPDATE leads SET qualified_at=? WHERE id=?", (r["created_at"], r["id"]))
        conn.execute("INSERT INTO lead_events(lead_id, at, kind, detail) VALUES (?,?,?,?)",
                     (r["id"], r["created_at"], "qualified", "before goal tracking"))
    max_event = conn.execute("SELECT COALESCE(MAX(id), 0) FROM lead_events").fetchone()[0]
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('last_digest_event_id', ?)", (str(max_event),))
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES ('qualified_backfilled', '1')")


def add_event(conn, lead_id: int, kind: str, detail: str = "") -> None:
    conn.execute("INSERT INTO lead_events(lead_id, at, kind, detail) VALUES (?,?,?,?)",
                 (lead_id, now(), kind, detail[:500]))


SAST = timezone(timedelta(hours=2))


def sa_day_start_utc(days_ago: int = 0) -> str:
    """Midnight South African time, as a UTC ISO string for comparing with stored times."""
    d = datetime.now(SAST).date() - timedelta(days=days_ago)
    return datetime(d.year, d.month, d.day, tzinfo=SAST).astimezone(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def session(path=None):
    conn = connect(path)
    try:
        init(conn)
        yield conn
    finally:
        conn.close()


def audit(conn, actor: str, action: str, detail: str = "") -> None:
    conn.execute(
        "INSERT INTO audit_log(at, actor, action, detail) VALUES (?,?,?,?)",
        (now(), actor, action, detail[:1000]),
    )
    conn.commit()


# ---------- dedupe ----------

_SUFFIXES = r"\b(inc|incorporated|attorneys?|attys|pty|ltd|limited|cc|and|&|the|sa|south africa)\b"


def normalise_name(name: str) -> str:
    n = name.lower()
    n = re.sub(r"\(.*?\)", " ", n)
    n = re.sub(_SUFFIXES, " ", n)
    n = re.sub(r"[^a-z0-9]+", "", n)
    return n


def normalise_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = re.sub(r"\D", "", phone)
    if digits.startswith("27"):
        digits = "0" + digits[2:]
    return digits if len(digits) >= 9 else None


def domain_of(url: str | None) -> str | None:
    if not url:
        return None
    m = re.match(r"^(?:https?://)?(?:www\.)?([^/:?#]+)", url.strip().lower())
    return m.group(1) if m else None


def dedupe_key(company: str, town: str | None) -> str:
    return f"{normalise_name(company)}|{(town or '').lower()}"


def find_existing(conn, company: str, town: str | None, phone: str | None, website: str | None):
    row = conn.execute("SELECT * FROM leads WHERE dedupe_key=?", (dedupe_key(company, town),)).fetchone()
    if row:
        return row
    p = normalise_phone(phone)
    if p:
        row = conn.execute("SELECT * FROM leads WHERE phone=? AND town IS ?", (p, town)).fetchone()
        if row:
            return row
    d = domain_of(website)
    if d:
        row = conn.execute(
            "SELECT * FROM leads WHERE (website LIKE ? OR website LIKE ?) AND town IS ?",
            (f"%://{d}%", f"%://www.{d}%", town),
        ).fetchone()
        if row:
            return row
    return None


def upsert_candidate(conn, c: dict) -> tuple[int, bool]:
    """Insert a raw candidate from a finder, or merge it into an existing lead.

    Returns (lead_id, created)."""
    phone = normalise_phone(c.get("phone"))
    existing = find_existing(conn, c["company"], c.get("town"), phone, c.get("website"))
    ts = now()
    if existing:
        sources = set(json.loads(existing["sources"] or "[]")) | {c["source"]}
        source_ids = json.loads(existing["source_ids"] or "{}")
        if c.get("source_id"):
            source_ids[c["source"]] = c["source_id"]
        merged = {
            "address": existing["address"] or c.get("address"),
            "phone": existing["phone"] or phone,
            "website": existing["website"] or c.get("website"),
            "rating": c.get("rating") if c.get("rating") is not None else existing["rating"],
            "review_count": c.get("review_count") if c.get("review_count") is not None else existing["review_count"],
            "email": existing["email"] or c.get("email"),
            "contact_name": existing["contact_name"] or c.get("contact_name"),
            # the role belongs to whichever name we keep
            "contact_role": existing["contact_role"] if existing["contact_name"] else c.get("contact_role"),
        }
        old, new = existing["rating"], merged["rating"]
        if old is not None and new is not None and new < old - 0.05:
            add_event(conn, existing["id"], "rating_drop", f"{old:.1f} to {new:.1f}")
        conn.execute(
            """UPDATE leads SET address=?, phone=?, website=?, rating=?, review_count=?, email=?,
                   contact_name=?, contact_role=?, sources=?, source_ids=?, updated_at=? WHERE id=?""",
            (merged["address"], merged["phone"], merged["website"], merged["rating"],
             merged["review_count"], merged["email"], merged["contact_name"], merged["contact_role"],
             json.dumps(sorted(sources)), json.dumps(source_ids), ts, existing["id"]),
        )
        conn.commit()
        return existing["id"], False

    cur = conn.execute(
        """INSERT INTO leads(dedupe_key, company, sector, town, province, address, phone, website,
               email, contact_name, contact_role, rating, review_count, sources, source_ids,
               found_by_job, found_by_phrase, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (dedupe_key(c["company"], c.get("town")), c["company"], c["sector"], c.get("town"),
         c.get("province"), c.get("address"), phone, c.get("website"), c.get("email"),
         c.get("contact_name"), c.get("contact_role"),
         c.get("rating"), c.get("review_count"), json.dumps([c["source"]]),
         json.dumps({c["source"]: c.get("source_id")} if c.get("source_id") else {}),
         c.get("job_id"), c.get("phrase"), ts, ts),
    )
    conn.commit()
    return cur.lastrowid, True


def is_do_not_contact(conn, email: str | None, website: str | None, phone: str | None) -> bool:
    values = [v for v in (
        (email or "").lower() or None,
        domain_of(email.split("@", 1)[1]) if email and "@" in email else None,
        domain_of(website),
        normalise_phone(phone),
    ) if v]
    if not values:
        return False
    q = "SELECT 1 FROM do_not_contact WHERE value IN (%s) LIMIT 1" % ",".join("?" * len(values))
    return conn.execute(q, values).fetchone() is not None


def bump_api_usage(conn, api: str) -> int:
    day = datetime.now(timezone.utc).date().isoformat()
    conn.execute(
        "INSERT INTO api_usage(day, api, calls) VALUES (?,?,1) "
        "ON CONFLICT(day, api) DO UPDATE SET calls = calls + 1",
        (day, api),
    )
    conn.commit()
    return api_calls_today(conn, api)


def api_calls_today(conn, api: str) -> int:
    day = datetime.now(timezone.utc).date().isoformat()
    row = conn.execute("SELECT calls FROM api_usage WHERE day=? AND api=?", (day, api)).fetchone()
    return row["calls"] if row else 0
