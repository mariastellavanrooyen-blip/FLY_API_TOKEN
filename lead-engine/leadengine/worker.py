"""The always-on search loop.

Rotates through every town x category x source, oldest first, so all of South
Africa is covered and nothing is searched again before RESEARCH_AFTER_DAYS.
New leads get their website checked and an ICP score straight away."""
import json
import logging
import signal
import time
from datetime import datetime, timedelta, timezone

import httpx

from . import config, db, enrich, scoring
from .finders import google_places, lssa, openstreetmap
from .targets import CATEGORIES, TOWNS

log = logging.getLogger("leadengine.worker")
TOWN_BY_NAME = {t[0]: t for t in TOWNS}
ENRICH_PER_CYCLE = 25
_running = True


def _stop(*_):
    global _running
    _running = False


NATIONWIDE = "All of South Africa"


def area_sources() -> list[str]:
    """Sources searched town by town."""
    s = []
    if google_places.enabled():
        s.append("google_places")
    if config.USE_OPENSTREETMAP:
        s.append("openstreetmap")
    return s


def sources() -> list[str]:
    return area_sources() + (["lssa"] if config.USE_LSSA else [])


def seed_jobs(conn) -> None:
    for town in TOWNS:
        for cat in CATEGORIES:
            for src in area_sources():
                conn.execute("INSERT OR IGNORE INTO search_jobs(town, category, source) VALUES (?,?,?)",
                             (town[0], cat, src))
    if config.USE_LSSA:  # one national list, re-read on the same 30-day cycle
        conn.execute("INSERT OR IGNORE INTO search_jobs(town, category, source) VALUES (?,?,?)",
                     (NATIONWIDE, "attorneys", "lssa"))
    conn.commit()


def next_job(conn, skip_sources: set[str]):
    cutoff = (datetime.now(timezone.utc) - timedelta(days=config.RESEARCH_AFTER_DAYS)).isoformat()
    active = [s for s in sources() if s not in skip_sources]
    if not active:
        return None
    q = ("SELECT * FROM search_jobs WHERE source IN (%s) AND (last_run_at IS NULL OR last_run_at < ?) "
         "ORDER BY last_run_at IS NOT NULL, source != 'lssa', last_run_at, id LIMIT 1") % ",".join("?" * len(active))
    return conn.execute(q, (*active, cutoff)).fetchone()


def heartbeat(conn, current: str) -> None:
    conn.execute("UPDATE worker_status SET heartbeat=?, current=? WHERE id=1", (db.now(), current))
    conn.commit()


def run_job(conn, job, client: httpx.Client) -> int:
    sector, phrases, osm_tags = CATEGORIES[job["category"]]
    if job["source"] == "lssa":
        candidates = lssa.search(client)
    elif job["source"] == "google_places":
        town = TOWN_BY_NAME[job["town"]]
        candidates = []
        for phrase in phrases:
            candidates += google_places.search(conn, town, job["category"], phrase, sector, client)
    else:
        town = TOWN_BY_NAME[job["town"]]
        candidates = openstreetmap.search(town, job["category"], osm_tags, sector, client)

    created = 0
    for c in candidates:
        lead_id, is_new = db.upsert_candidate(conn, c)
        created += is_new
        if not is_new:
            scoring.rescore(conn, lead_id)
    return created


def enrich_pending(conn, client: httpx.Client, limit: int = ENRICH_PER_CYCLE) -> int:
    rows = conn.execute(
        "SELECT * FROM leads WHERE enriched_at IS NULL ORDER BY id LIMIT ?", (limit,)
    ).fetchall()
    for lead in rows:
        if not _running:
            break
        heartbeat(conn, f"Checking website of {lead['company']}")
        email, email_type = lead["email"], lead["email_type"]
        contact_name, contact_role = lead["contact_name"], lead["contact_role"]
        checks = None
        if lead["website"]:
            try:
                checks = enrich.check_website(lead["website"], client)
            except Exception as e:  # one bad site must never stop the loop
                log.warning("website check failed for %s: %s", lead["website"], e)
                checks = {"reachable": False, "error": type(e).__name__}
            email = email or checks.get("email")
            email_type = email_type or checks.get("email_type") or (enrich.classify_email(email) if email else None)
            contact_name = contact_name or checks.get("contact_name")
            contact_role = contact_role or checks.get("contact_role")
        elif email:
            email_type = email_type or enrich.classify_email(email)

        status = lead["status"]
        if db.is_do_not_contact(conn, email, lead["website"], lead["phone"]):
            status = "do_not_contact"
        conn.execute(
            """UPDATE leads SET site_checks=?, email=?, email_type=?, contact_name=?, contact_role=?,
                   status=?, enriched_at=?, updated_at=? WHERE id=?""",
            (json.dumps(checks) if checks else None, email, email_type, contact_name, contact_role,
             status, db.now(), db.now(), lead["id"]),
        )
        conn.commit()
        scoring.rescore(conn, lead["id"])
    return len(rows)


def loop() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    conn = db.connect()
    db.init(conn)
    seed_jobs(conn)
    limit_hit_day = None
    headers = {"User-Agent": config.USER_AGENT}
    with httpx.Client(headers=headers) as client:
        while _running:
            today = datetime.now(timezone.utc).date()
            skip = {"google_places"} if limit_hit_day == today else set()
            job = next_job(conn, skip)
            if job:
                label = f"Searching {job['category']} in {job['town']} ({job['source']})"
                heartbeat(conn, label)
                log.info(label)
                try:
                    found = run_job(conn, job, client)
                    conn.execute("UPDATE search_jobs SET last_run_at=?, last_found=?, last_error=NULL WHERE id=?",
                                 (db.now(), found, job["id"]))
                    log.info("  %d new leads", found)
                except google_places.DailyLimitReached:
                    limit_hit_day = today
                    log.info("  Google daily limit reached; free sources only until tomorrow (UTC)")
                except Exception as e:
                    log.warning("  job failed: %s", e)
                    # Back-date the run so a failed job is retried in about a day, not a month.
                    retry_at = datetime.now(timezone.utc) - timedelta(days=config.RESEARCH_AFTER_DAYS - 1)
                    conn.execute("UPDATE search_jobs SET last_run_at=?, last_error=? WHERE id=?",
                                 (retry_at.isoformat(timespec="seconds"), str(e)[:500], job["id"]))
                conn.commit()
            enrich_pending(conn, client)
            heartbeat(conn, "Resting between searches" if job else "All areas searched recently; waiting")
            for _ in range(config.WORKER_PAUSE_SECONDS if job else 1800):
                if not _running:
                    break
                time.sleep(1)
    conn.close()


if __name__ == "__main__":
    loop()
