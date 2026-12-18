"""The always-on search loop.

Each cycle: run the most promising search that's due, then check websites.

- Scheduling: due searches are ranked by how many qualified leads per call their
  category and town have produced so far (smoothed, so new places get a fair try).
  Google searches go first each day, while the free allowance lasts; then free sources.
- Searches that keep finding new firms are repeated every RESEARCH_AFTER_DAYS;
  ones that found almost nothing new wait three times as long.
- Google pages stop early once a page is mostly firms we already have.
- Each Google search uses the PHRASES_PER_RUN best keywords for its practice type
  (learned from qualified leads per call), trying untested keywords along the way.
- New leads get their website checked (CHECK_WORKERS at a time); every lead's
  website is checked again after RECHECK_DAYS, and a site going down is recorded."""
import json
import logging
import signal
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import httpx

from . import config, db, enrich, metrics, scoring
from .finders import google_places, lssa, openstreetmap, web_search, website_finder
from .targets import CATEGORIES, TOWNS

log = logging.getLogger("leadengine.worker")
TOWN_BY_NAME = {t[0]: t for t in TOWNS}
NATIONWIDE = "All of South Africa"
NEW_PER_CYCLE = 50
RECHECK_PER_CYCLE = 10
KNOWN_STOP = 0.7        # stop paging once 70% of a page is firms we already have
LOW_YIELD_NEW = 3       # a search that found fewer new firms than this...
LOW_YIELD_WAIT = 3      # ...waits this many times longer before it runs again
RERUN_WEIGHT = 0.5      # repeat searches mostly find known firms, so rank them lower
SOURCE_ORDER = {"lssa": 0, "google_places": 1, "openstreetmap": 2}
PHRASES_PER_RUN = 3     # Google keywords tried per search; the best-performing go first
FOLLOW_UP_DAYS = 7      # a productive town gets its untried keywords a week later, not a month
_running = True


def _stop(*_):
    global _running
    _running = False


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
        for cat, (_, _, osm_tags) in CATEGORIES.items():
            for src in area_sources():
                if src == "openstreetmap" and not osm_tags:
                    continue
                conn.execute("INSERT OR IGNORE INTO search_jobs(town, category, source) VALUES (?,?,?)",
                             (town[0], cat, src))
    if config.USE_LSSA:  # one national list
        conn.execute("INSERT OR IGNORE INTO search_jobs(town, category, source) VALUES (?,?,?)",
                     (NATIONWIDE, "attorneys", "lssa"))
    conn.commit()


def due_jobs(conn, skip_sources: set[str]) -> list:
    active = [s for s in sources() if s not in skip_sources]
    if not active:
        return []
    now = datetime.now(timezone.utc)
    normal = (now - timedelta(days=config.RESEARCH_AFTER_DAYS)).isoformat()
    slow = (now - timedelta(days=config.RESEARCH_AFTER_DAYS * LOW_YIELD_WAIT)).isoformat()
    follow_up = (now - timedelta(days=FOLLOW_UP_DAYS)).isoformat()
    q = ("SELECT * FROM search_jobs WHERE source IN (%s) AND (last_run_at IS NULL "
         "OR (last_run_at < ? AND (last_found >= ? OR last_error IS NOT NULL)) OR last_run_at < ?)"
         ) % ",".join("?" * len(active))
    jobs = conn.execute(q, (*active, normal, LOW_YIELD_NEW, slow)).fetchall()
    if "google_places" in active:
        # Productive Google searches with keywords not yet tried in that town come back after a week.
        seen = {j["id"] for j in jobs}
        for j in conn.execute("SELECT * FROM search_jobs WHERE source = 'google_places' AND last_run_at < ? "
                              "AND last_found >= ? AND last_error IS NULL", (follow_up, LOW_YIELD_NEW)):
            if j["id"] not in seen and metrics.untried_phrases(
                    conn, j["category"], CATEGORIES[j["category"]][1], j["town"]):
                jobs.append(j)
    return jobs


def next_job(conn, skip_sources: set[str]):
    jobs = due_jobs(conn, skip_sources)
    if not jobs:
        return None
    rate_cache = {}

    def priority(job) -> float:
        if job["source"] == "lssa":
            return 1.0
        if job["source"] not in rate_cache:
            rate_cache[job["source"]] = metrics.rates(conn, job["source"])
        cat_rates, town_rates, overall = rate_cache[job["source"]]
        p = cat_rates.get(job["category"], overall) * town_rates.get(job["town"], overall) / overall
        return p * (RERUN_WEIGHT if job["last_run_at"] else 1.0)

    return min(jobs, key=lambda j: (SOURCE_ORDER.get(j["source"], 9), -priority(j),
                                    j["last_run_at"] is not None, j["id"]))


def heartbeat(conn, current: str) -> None:
    conn.execute("UPDATE worker_status SET heartbeat=?, current=? WHERE id=1", (db.now(), current))
    conn.commit()


def _save(conn, candidates: list[dict], job_id: int) -> tuple[int, int]:
    """Upsert a batch. Returns (new leads, how many were already known)."""
    created = known = 0
    for c in candidates:
        c["job_id"] = job_id
        lead_id, is_new = db.upsert_candidate(conn, c)
        if is_new:
            created += 1
        else:
            known += 1
            scoring.rescore(conn, lead_id)
    return created, known


def run_job(conn, job, client: httpx.Client) -> int:
    """Runs one search and records it in job_runs. Returns the number of new leads."""
    sector, phrases, osm_tags = CATEGORIES[job["category"]]
    calls = results = created = 0
    try:
        if job["source"] == "google_places":
            town = TOWN_BY_NAME[job["town"]]
            best = metrics.rank_phrases(conn, job["category"], phrases, job["town"])[:PHRASES_PER_RUN]
            for phrase in best:
                p_calls = p_results = p_new = 0
                try:
                    for page in google_places.search_pages(conn, town, job["category"], phrase, sector, client):
                        p_calls += 1
                        p_results += len(page)
                        for c in page:
                            c["phrase"] = phrase
                        new, known = _save(conn, page, job["id"])
                        p_new += new
                        if not page or known / len(page) >= KNOWN_STOP:
                            break  # the rest of this search is mostly firms we have
                finally:
                    calls, results, created = calls + p_calls, results + p_results, created + p_new
                    if p_calls:
                        conn.execute(
                            "INSERT INTO phrase_runs(job_id, category, phrase, town, ran_at, calls, results, new_leads) "
                            "VALUES (?,?,?,?,?,?,?,?)",
                            (job["id"], job["category"], phrase, job["town"], db.now(), p_calls, p_results, p_new))
        else:
            calls = 1
            if job["source"] == "lssa":
                candidates = lssa.search(client)
            else:
                candidates = openstreetmap.search(TOWN_BY_NAME[job["town"]], job["category"], osm_tags,
                                                  sector, client)
            results = len(candidates)
            created, _ = _save(conn, candidates, job["id"])
    finally:
        if calls:
            conn.execute(
                "INSERT INTO job_runs(job_id, source, town, category, ran_at, calls, results, new_leads) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (job["id"], job["source"], job["town"], job["category"], db.now(), calls, results, created))
            conn.commit()
    return created


# ---------- website checks ----------

def _check(lead: dict, client: httpx.Client) -> dict:
    """Network work for one lead (runs in a thread): website check and email domain check."""
    out = {"checks": None, "email_ok": {}}
    if lead["website"]:
        try:
            out["checks"] = enrich.check_website(lead["website"], client)
        except Exception as e:  # one bad site must never stop the loop
            log.warning("website check failed for %s: %s", lead["website"], e)
            out["checks"] = {"reachable": False, "error": type(e).__name__}
    for email in {lead["email"], (out["checks"] or {}).get("email")} - {None}:
        try:
            out["email_ok"][email] = enrich.email_domain_ok(email)
        except Exception:
            out["email_ok"][email] = None
    return out


def _apply(conn, lead: dict, result: dict) -> None:
    """Write one lead's check results (main thread only)."""
    checks = result["checks"]
    bad = {e for e, ok in result["email_ok"].items() if ok is False}
    email = lead["email"] if lead["email"] not in bad else None
    email_type = lead["email_type"] if email else None
    contact_name, contact_role = lead["contact_name"], lead["contact_role"]
    if checks:
        found = checks.get("email")
        if not email and found and found not in bad:
            email, email_type = found, checks.get("email_type")
        if not contact_name and checks.get("contact_name"):
            contact_name, contact_role = checks["contact_name"], checks.get("contact_role")
        if bad:
            checks["emails_rejected"] = sorted(bad)
        previous = json.loads(lead["site_checks"]) if lead["site_checks"] else None
        if previous and previous.get("reachable") and not checks.get("reachable"):
            db.add_event(conn, lead["id"], "website_down", checks.get("error") or "no response")
    if email and not email_type:
        email_type = enrich.classify_email(email)

    status = lead["status"]
    if db.is_do_not_contact(conn, email, lead["website"], lead["phone"]):
        status = "do_not_contact"
    ts = db.now()
    conn.execute(
        """UPDATE leads SET site_checks=?, email=?, email_type=?, contact_name=?, contact_role=?, status=?,
               enriched_at=COALESCE(enriched_at, ?), checked_at=?, updated_at=? WHERE id=?""",
        (json.dumps(checks) if checks else lead["site_checks"], email, email_type, contact_name, contact_role,
         status, ts, ts, ts, lead["id"]),
    )
    conn.commit()
    scoring.rescore(conn, lead["id"])


def leads_to_check(conn, new_limit: int = NEW_PER_CYCLE, recheck_limit: int = RECHECK_PER_CYCLE) -> list[dict]:
    new = conn.execute("SELECT * FROM leads WHERE enriched_at IS NULL ORDER BY id LIMIT ?", (new_limit,)).fetchall()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=config.RECHECK_DAYS)).isoformat(timespec="seconds")
    old = conn.execute(
        "SELECT * FROM leads WHERE enriched_at IS NOT NULL AND website IS NOT NULL "
        "AND status NOT IN ('excluded','do_not_contact','won','lost') "
        "AND COALESCE(checked_at, enriched_at) < ? ORDER BY COALESCE(checked_at, enriched_at) LIMIT ?",
        (cutoff, recheck_limit)).fetchall()
    return [dict(r) for r in new] + [dict(r) for r in old]


def enrich_pending(conn, client: httpx.Client, new_limit: int = NEW_PER_CYCLE,
                   recheck_limit: int = RECHECK_PER_CYCLE) -> int:
    leads = leads_to_check(conn, new_limit, recheck_limit)
    if not leads:
        return 0
    heartbeat(conn, f"Checking {len(leads)} websites")
    with ThreadPoolExecutor(max_workers=max(1, config.CHECK_WORKERS)) as pool:
        results = pool.map(lambda lead: _check(lead, client), leads)
        for lead, result in zip(leads, results):
            if not _running:
                break
            _apply(conn, lead, result)
    return len(leads)


def leads_without_website(conn, limit: int) -> list[dict]:
    """Checked leads with no website and no email that we haven't tried to find a site for
    (or only guessed for, before web search was available)."""
    untried = "(website_searched_at IS NULL OR web_searched_at IS NULL)" if web_search.available() \
        else "website_searched_at IS NULL"
    return [dict(r) for r in conn.execute(
        f"SELECT * FROM leads WHERE enriched_at IS NOT NULL AND {untried} "
        "AND COALESCE(website, '') = '' AND email IS NULL "
        "AND status NOT IN ('excluded','do_not_contact','won','lost') "
        "AND sources NOT LIKE '%manual_no_website%' ORDER BY id LIMIT ?", (limit,)).fetchall()]


def rescore_searched_without_site(conn) -> None:
    """Firms already searched on the web with no site found: score them with today's rules."""
    for (lead_id,) in conn.execute(
            "SELECT id FROM leads WHERE web_searched_at IS NOT NULL AND COALESCE(website, '') = '' "
            "AND status NOT IN ('excluded','do_not_contact')").fetchall():
        scoring.rescore(conn, lead_id)
    conn.commit()


def _save_found(conn, lead: dict, res: dict, ts: str) -> bool:
    """Stores what a search turned up. Returns True if a new website was found (it gets read next)."""
    phone, email, url = res.get("phone"), res.get("email"), res.get("website")
    changed = False
    if phone and not lead.get("phone") and not db.is_do_not_contact(conn, None, None, phone):
        conn.execute("UPDATE leads SET phone=?, updated_at=? WHERE id=?", (phone, ts, lead["id"]))
        db.add_event(conn, lead["id"], "phone_found", phone)
        log.info("  found phone %s for %s", phone, lead["company"])
        changed = True
    if email and not lead.get("email") and enrich.email_domain_ok(email) is not False \
            and not db.is_do_not_contact(conn, email, None, None):
        conn.execute("UPDATE leads SET email=?, email_type=?, updated_at=? WHERE id=?",
                     (email, enrich.classify_email(email), ts, lead["id"]))
        db.add_event(conn, lead["id"], "email_found", email)
        log.info("  found email %s for %s", email, lead["company"])
        changed = True
    new_site = bool(url) and not lead.get("website") and not db.is_do_not_contact(conn, None, url, None)
    if new_site:
        conn.execute("UPDATE leads SET website=?, enriched_at=NULL, site_checks=NULL, updated_at=? "
                     "WHERE id=?", (url, ts, lead["id"]))
        db.add_event(conn, lead["id"], "website_found", url)
        log.info("  found %s for %s", url, lead["company"])
    elif changed or res.get("searched"):
        scoring.rescore(conn, lead["id"])  # new contact details, or "searched, no site": both count
    return new_site


def _search_many(client, leads: list[dict], attempt_of) -> list[dict]:
    def one(lead):
        try:
            return website_finder.find_details(lead, client, attempt_of(lead))
        except Exception as e:  # never let one firm stop the loop
            log.warning("web search failed for %s: %s", lead["company"], e)
            return {"website": None, "phone": None, "email": None, "searched": False}
    with ThreadPoolExecutor(max_workers=config.CHECK_WORKERS) as pool:
        return list(pool.map(one, leads))


def find_websites(conn, client: httpx.Client, limit: int | None = None) -> int:
    """First pass for firms listed without a website or email: guess the address, then search the web.
    Found sites get the normal check next round."""
    if not config.USE_WEBSITE_FINDER:
        return 0
    leads = leads_without_website(conn, limit or config.WEBSITE_FINDER_PER_CYCLE)
    if not leads:
        return 0
    heartbeat(conn, f"Looking for websites of {len(leads)} firms")
    found = 0
    for lead, res in zip(leads, _search_many(client, leads, lambda _: 0)):
        ts = db.now()
        web_ts = ts if res["searched"] else None
        conn.execute("UPDATE leads SET website_searched_at=?, web_searched_at=COALESCE(?, web_searched_at) "
                     "WHERE id=?", (ts, web_ts, lead["id"]))
        found += _save_found(conn, lead, res, ts)
    conn.commit()
    return found


def leads_missing_email(conn, limit: int) -> list[dict]:
    """Firms already looked at once that still have no email, due for another try."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=config.EMAIL_RETRY_DAYS)).isoformat(timespec="seconds")
    return [dict(r) for r in conn.execute(
        "SELECT * FROM leads WHERE email IS NULL AND enriched_at IS NOT NULL "
        "AND status NOT IN ('excluded','do_not_contact','won','lost') "
        "AND COALESCE(email_attempts, 0) < ? "
        "AND (COALESCE(website, '') <> '' OR web_searched_at IS NOT NULL) "
        "AND (email_searched_at IS NULL OR email_searched_at < ?) "
        "ORDER BY icp_score DESC, id LIMIT ?",
        (config.EMAIL_MAX_ATTEMPTS, cutoff, limit)).fetchall()]


def find_missing_emails(conn, client: httpx.Client, limit: int | None = None) -> int:
    """Circle back: search again, with different wording, for firms still missing an email.
    Each firm gets up to EMAIL_MAX_ATTEMPTS tries, EMAIL_RETRY_DAYS apart; best-scoring firms first."""
    if not (config.USE_WEBSITE_FINDER and web_search.available()):
        return 0
    leads = leads_missing_email(conn, limit or config.EMAIL_FINDER_PER_CYCLE)
    if not leads:
        return 0
    heartbeat(conn, f"Circling back for the email addresses of {len(leads)} firms")
    found = 0
    attempt = lambda lead: (lead.get("email_attempts") or 0) + 1
    for lead, res in zip(leads, _search_many(client, leads, attempt)):
        if not res["searched"]:
            continue  # the search didn't run (paused or limit reached): try again later, not a lost attempt
        ts = db.now()
        conn.execute("UPDATE leads SET email_attempts=?, email_searched_at=? WHERE id=?",
                     (attempt(lead), ts, lead["id"]))
        _save_found(conn, lead, dict(res, searched=False), ts)
        found += bool(res.get("email"))
    conn.commit()
    return found


def loop() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    conn = db.connect()
    db.init(conn)
    seed_jobs(conn)
    rescore_searched_without_site(conn)
    limit_hit_day = None
    headers = {"User-Agent": config.USER_AGENT}
    limits = httpx.Limits(max_connections=config.CHECK_WORKERS * 2 + 4)
    with httpx.Client(headers=headers, limits=limits) as client:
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
            if find_websites(conn, client):
                enrich_pending(conn, client)  # read the new sites now: emails, contact names, scores
            if find_missing_emails(conn, client):
                enrich_pending(conn, client)
            heartbeat(conn, "Resting between searches" if job else "All areas searched recently; waiting")
            for _ in range(config.WORKER_PAUSE_SECONDS if job else 1800):
                if not _running:
                    break
                time.sleep(1)
    conn.close()


if __name__ == "__main__":
    loop()
