import json
import os
import sys
from pathlib import Path

import httpx
import pyotp
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def tmp_data(tmp_path, monkeypatch):
    from leadengine import config
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "leads.db")
    monkeypatch.setattr(config, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)
    monkeypatch.setattr(config, "WEB_SEARCH_GAP", 0)
    from leadengine.finders import web_search
    web_search._state.update(last=0.0, day=None, count=0, paused_until=0.0, strikes=0)
    yield tmp_path


@pytest.fixture
def conn():
    from leadengine import db
    c = db.connect()
    db.init(c)
    yield c
    c.close()


# ---------- scoring ----------

def test_no_website_small_firm_scores_high():
    from leadengine.scoring import score
    pts, reasons, excluded = score({"website": None, "rating": 3.2, "review_count": 14, "phone": "0123456789",
                                    "sources": ["google_places"]}, None, "small")
    assert not excluded
    assert pts >= 80
    assert "No website" in reasons
    assert any("Low rating" in r for r in reasons)


def test_large_brands_are_excluded_without_false_positives():
    from leadengine.scoring import is_large_brand, size_band
    assert is_large_brand("Webber Wentzel Attorneys")
    assert is_large_brand("PwC Pretoria")
    assert not is_large_brand("Abdool & Partners Attorneys")   # contains "bdo" inside a word
    assert size_band("Smith Physio", 900, 1) == "large"
    assert size_band("Smith Physio", 40, 5) == "large"         # chain across many towns
    assert size_band("Smith Physio", 40, 1) == "small"


def test_outdated_site_reasons():
    from leadengine.scoring import score
    checks = {"reachable": True, "https": False, "mobile_friendly": False, "stale_copyright": True,
              "copyright_year": 2016, "has_form": False, "has_booking": False}
    pts, reasons, _ = score({"website": "http://x.co.za", "rating": 4.6, "review_count": 30, "phone": "0123456789"},
                            checks, "small")
    assert any(r.startswith("Outdated website") and "no HTTPS" in r for r in reasons)
    assert pts >= 40


def test_reachable_leads_rank_above_unreachable_ones():
    from leadengine.scoring import score
    base = {"website": None, "sources": ["google_places"], "rating": 3.8, "review_count": 20}
    with_contact, _, _ = score({**base, "email": "info@a.co.za", "phone": "0123456789",
                                "contact_name": "A Person"}, None, "small")
    without, reasons, _ = score(base, None, "small")
    assert with_contact - without == 22
    assert "No contact details found yet" in reasons


# ---------- website parsing ----------

PAGE = """<html><head><title>Mokoena Attorneys</title></head><body>
<p>Thabo Mokoena - Director</p>
<a href="mailto:info@mokoena.co.za">Email</a> thabo@mokoena.co.za
<span data-cfemail="{cf}">[protected]</span>
<p>&copy; 2017 Mokoena Attorneys</p></body></html>"""


def _cf(email, key=0x42):
    return f"{key:02x}" + "".join(f"{ord(c) ^ key:02x}" for c in email)


def test_extracts_contact_email_and_staleness():
    from leadengine import enrich
    html = PAGE.replace("{cf}", _cf("reception@mokoena.co.za"))
    page = enrich.analyse_page(html)
    emails = enrich.extract_emails(page["soup"], page["text"])
    assert {"info@mokoena.co.za", "thabo@mokoena.co.za", "reception@mokoena.co.za"} <= emails
    assert enrich.pick_email(emails, "mokoena.co.za")[1] == "generic"
    assert enrich.extract_contacts(page["text"])[0] == ("Thabo Mokoena", "Director")
    assert page["mobile_friendly"] is False
    assert page["copyright_year"] == 2017


def test_refuses_internal_addresses():
    from leadengine import enrich
    with httpx.Client() as client:
        r = enrich.check_website("http://169.254.169.254/computeMetadata/v1/", client)
        assert r["error"].startswith("blocked")
        r = enrich.check_website("http://localhost:8000/", client)
        assert r["error"].startswith("blocked")


# ---------- database ----------

def test_dedupe_merges_sources(conn):
    from leadengine import db
    a = {"source": "openstreetmap", "company": "Naidoo Inc Attorneys", "sector": "Law firm",
         "town": "Durban", "phone": "+27 31 555 1234", "website": None, "email": "info@naidoo.co.za"}
    b = {"source": "google_places", "company": "Naidoo Inc.", "sector": "Law firm", "town": "Durban",
         "phone": "031 555 1234", "website": "https://naidoo.co.za", "rating": 3.4, "review_count": 9}
    id1, new1 = db.upsert_candidate(conn, a)
    id2, new2 = db.upsert_candidate(conn, b)
    assert new1 and not new2 and id1 == id2
    row = conn.execute("SELECT * FROM leads WHERE id=?", (id1,)).fetchone()
    assert json.loads(row["sources"]) == ["google_places", "openstreetmap"]
    assert row["rating"] == 3.4 and row["email"] == "info@naidoo.co.za"


def test_do_not_contact_matches_domain(conn):
    from leadengine import db
    conn.execute("INSERT INTO do_not_contact(value, created_at) VALUES ('naidoo.co.za', 'x')")
    assert db.is_do_not_contact(conn, "thabo@naidoo.co.za", None, None)
    assert db.is_do_not_contact(conn, None, "https://www.naidoo.co.za/contact", None)
    assert not db.is_do_not_contact(conn, "a@other.co.za", None, None)


# ---------- worker job flow (network mocked) ----------

def test_worker_runs_osm_job_and_scores(conn, monkeypatch):
    from leadengine import worker
    from leadengine.finders import openstreetmap

    def fake_search(town, cat, tags, sector, client):
        return [{"source": "openstreetmap", "source_id": "node/1", "company": "Dlamini Dental", "sector": sector,
                 "category": cat, "town": town[0], "province": town[1], "phone": "0123456789", "website": None}]

    monkeypatch.setattr(openstreetmap, "search", fake_search)
    worker.seed_jobs(conn)
    job = worker.next_job(conn, {"google_places", "lssa"})
    with httpx.Client() as client:
        assert worker.run_job(conn, job, client) == 1
        worker.enrich_pending(conn, client)
    lead = conn.execute("SELECT * FROM leads").fetchone()
    assert "No website listed (not yet confirmed on Google)" in lead["reasons"]


# ---------- API security ----------

@pytest.fixture
def client(conn):
    from fastapi.testclient import TestClient
    from leadengine import auth
    from leadengine.app import app
    uri = auth.create_user(conn, "maria", "a-long-test-password")
    secret = uri.split("secret=")[1].split("&")[0]
    c = TestClient(app)
    c.totp = pyotp.TOTP(secret)
    return c


def test_api_requires_login(client):
    assert client.get("/api/leads").status_code == 401
    assert client.get("/api/export.csv").status_code == 401


def test_login_needs_2fa_and_locks_out(client):
    bad = {"username": "maria", "password": "a-long-test-password", "code": "000000"}
    for _ in range(5):
        assert client.post("/api/login", json=bad).status_code == 401
    good = {**bad, "code": client.totp.now()}
    assert client.post("/api/login", json=good).status_code == 429


def test_login_session_and_csrf(client, conn):
    r = client.post("/api/login", json={"username": "maria", "password": "a-long-test-password",
                                        "code": client.totp.now()})
    assert r.status_code == 200
    csrf = r.json()["csrf"]
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/api/stats").status_code == 200
    # writes without the CSRF header are refused
    assert client.post("/api/dnc", json={"value": "x@y.co.za"}).status_code == 403
    assert client.post("/api/dnc", json={"value": "x@y.co.za"}, headers={"X-CSRF-Token": csrf}).status_code == 200
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]


def test_csv_export_neutralises_formulas(client, conn):
    from leadengine import db
    db.upsert_candidate(conn, {"source": "x", "company": "=HYPERLINK(\"evil\")", "sector": "Law firm", "town": "A"})
    r = client.post("/api/login", json={"username": "maria", "password": "a-long-test-password",
                                        "code": client.totp.now()})
    body = client.get("/api/export.csv").text
    assert "'=HYPERLINK" in body


def test_excel_export_for_claude(client, conn):
    import io
    from openpyxl import load_workbook
    from leadengine import db
    db.upsert_candidate(conn, {"source": "x", "company": "=HYPERLINK(\"evil\")", "sector": "Law firm", "town": "A"})
    db.upsert_candidate(conn, {"source": "x", "company": "Mokoena Attorneys", "sector": "Law firm", "town": "Polokwane",
                               "email": "info@mokoena.co.za", "phone": "015 123 4567"})
    db.upsert_candidate(conn, {"source": "x", "company": "Opted Out Inc", "sector": "Law firm", "town": "B"})
    conn.execute("UPDATE leads SET icp_score=72 WHERE company='Mokoena Attorneys'")
    conn.execute("UPDATE leads SET status='do_not_contact' WHERE company='Opted Out Inc'")
    conn.commit()
    client.post("/api/login", json={"username": "maria", "password": "a-long-test-password",
                                    "code": client.totp.now()})
    r = client.get("/api/export.xlsx?status=do_not_contact")
    assert r.status_code == 200
    assert len(load_workbook(io.BytesIO(r.content))["All leads"]["A"]) == 1  # opted-out firms never exported
    r = client.get("/api/export.xlsx")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Qualified leads", "All leads", "Read me"]
    q = [[c.value for c in row] for row in wb["Qualified leads"].iter_rows()]
    assert q[0][1] == "Company" and len(q) == 2
    assert q[1][1] == "Mokoena Attorneys" and q[1][7] == "info@mokoena.co.za" and q[1][13] == 72
    assert q[1][19]  # cold email draft included
    companies = [row[1].value for row in wb["All leads"].iter_rows(min_row=2)]
    assert "=HYPERLINK(\"evil\")" in companies and "Opted Out Inc" not in companies
    evil = next(row[1] for row in wb["All leads"].iter_rows(min_row=2) if row[1].value.startswith("="))
    assert evil.data_type == "s"  # stored as text, never run as a formula
    assert "Prompt for Claude" in [c.value for c in wb["Read me"]["A"]]


# ---------- backups ----------

def test_backup_round_trip(conn, tmp_path, monkeypatch):
    from leadengine import backup, config, db
    db.upsert_candidate(conn, {"source": "x", "company": "Backup Test CC", "sector": "Law firm", "town": "B"})
    monkeypatch.setattr(config, "BACKUP_REMOTE", "")
    r = backup.make_backup("correct horse battery staple", upload=False)
    blob = Path(r["file"]).read_bytes()
    assert b"Backup Test" not in blob
    target = tmp_path / "restored.db"
    backup.restore(r["file"], "correct horse battery staple", str(target))
    import sqlite3
    assert sqlite3.connect(target).execute("SELECT company FROM leads").fetchone()[0] == "Backup Test CC"
    with pytest.raises(Exception):
        backup.restore(r["file"], "wrong passphrase!!", str(tmp_path / "x.db"))


def test_shared_phone_in_other_town_is_not_merged(conn):
    from leadengine import db
    a = {"source": "x", "company": "Alpha Dental", "sector": "d", "town": "Durban", "phone": "0310000000"}
    b = {"source": "x", "company": "Beta Physio", "sector": "d", "town": "Pretoria", "phone": "0310000000"}
    assert db.upsert_candidate(conn, a)[0] != db.upsert_candidate(conn, b)[0]


def test_no_website_only_claimed_when_google_confirms():
    from leadengine.scoring import score
    _, reasons, _ = score({"website": None, "sources": ["lssa"]}, None, "unknown")
    assert "No website" not in reasons
    assert any("not yet confirmed" in r for r in reasons)


LSSA_HTML = """<table>
<tr><td>Gauteng</td></tr>
<tr><td>Aletta Cm</td><td>Prinsloo</td><td>Menlyn, Pretoria</td><td>AC Prinsloo Attorneys</td></tr>
<tr><td>M.W.</td><td>Mpofu</td><td>Sandton</td><td>MW Mpofu Attorneys</td></tr>
<tr><td>Free State</td></tr>
<tr><td>Puseletso</td><td>Tsautse</td><td>Phuthaditjhaba</td><td>Legal Aid South Africa</td></tr>
</table>"""


def test_lssa_parse_and_merge_with_google(conn):
    from leadengine import db, scoring
    from leadengine.finders import lssa
    rows = lssa.parse(LSSA_HTML)
    assert [r["province"] for r in rows] == ["Gauteng", "Gauteng", "Free State"]
    assert rows[0]["town"] == "Pretoria" and rows[0]["contact_name"] == "Aletta Cm Prinsloo"
    assert rows[1]["contact_name"] == "M.W. Mpofu"
    lead_id, _ = db.upsert_candidate(conn, rows[0])
    same_id, new = db.upsert_candidate(conn, {"source": "google_places", "company": "AC Prinsloo Attorneys",
                                              "sector": "Law firm", "town": "Pretoria", "rating": 3.9,
                                              "review_count": 11})
    assert same_id == lead_id and not new
    row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
    assert row["contact_name"] == "Aletta Cm Prinsloo" and row["rating"] == 3.9
    legal_aid, _ = db.upsert_candidate(conn, rows[2])
    scoring.rescore(conn, legal_aid)
    assert conn.execute("SELECT status FROM leads WHERE id=?", (legal_aid,)).fetchone()[0] == "excluded"


def test_lssa_job_runs_first(conn):
    from leadengine import worker
    worker.seed_jobs(conn)
    assert worker.next_job(conn, set())["source"] == "lssa"


# ---------- daily email ----------

class FakeSMTP:
    sent = []

    def __init__(self, host, port, timeout=None):
        self.tls = False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def starttls(self, context=None):
        self.tls = True

    def login(self, user, pw):
        assert self.tls, "password must only be sent after STARTTLS"

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


def test_digest_sends_top_new_leads_once(conn, monkeypatch):
    from leadengine import config, db, digest, scoring
    for k, v in {"SMTP_USER": "me@example.com", "SMTP_PASSWORD": "app-pass", "DIGEST_TO": "me@example.com",
                 "DASHBOARD_URL": "https://leads.example.com"}.items():
        monkeypatch.setattr(config, k, v)
    monkeypatch.setattr(digest.smtplib, "SMTP", FakeSMTP)
    FakeSMTP.sent = []
    for name, rating in (("<script>Evil</script> Attorneys", 3.0), ("Quiet Law", 4.9)):
        lid, _ = db.upsert_candidate(conn, {"source": "google_places", "company": name, "sector": "Law firm",
                                            "town": "Durban", "rating": rating, "review_count": 20})
        scoring.rescore(conn, lid)

    assert digest.run(conn)["sent"]
    msg = FakeSMTP.sent[-1]
    html_part = msg.get_body(("html",)).get_content()
    assert "&lt;script&gt;Evil" in html_part and "<script>" not in html_part
    assert "Seamwise leads:" in msg["Subject"] and msg["To"] == "me@example.com"

    # the next daily email only covers leads found after this one
    assert digest.gather(conn)["new_total"] == 0
    # a test email doesn't move that marker
    later, _ = db.upsert_candidate(conn, {"source": "google_places", "company": "Later Inc", "sector": "Law firm",
                                          "town": "Durban", "rating": 3.0, "review_count": 9, "phone": "0315550000"})
    scoring.rescore(conn, later)
    digest.run(conn, test=True)
    assert digest.gather(conn)["new_total"] == 1


def test_digest_reports_missing_settings(conn, monkeypatch):
    from leadengine import config, digest
    monkeypatch.setattr(config, "SMTP_PASSWORD", "")
    r = digest.run(conn)
    assert not r["sent"] and "SMTP_PASSWORD" in r["reason"]



# ---------- productivity changes ----------

def _google_lead(conn, name, town="Durban", rating=3.2, **extra):
    from leadengine import db, scoring
    lid, _ = db.upsert_candidate(conn, {"source": "google_places", "company": name, "sector": "Law firm",
                                        "town": town, "rating": rating, "review_count": 20,
                                        "phone": extra.pop("phone", "0310000000"), **extra})
    scoring.rescore(conn, lid)
    return lid


def test_goal_counts_qualified_today_and_requalified(conn):
    from leadengine import db, metrics, scoring
    a = _google_lead(conn, "Alpha Attorneys", phone="0310000001")
    _google_lead(conn, "Beta Attorneys", phone="0310000002")
    g = metrics.goal(conn)
    assert g["today"] == 2 and g["status"] == "below" and len(g["last_7_days"]) == 7
    # drops below the bar (gets a website that is fine), then a rating drop brings it back
    conn.execute("UPDATE leads SET website='https://alpha.co.za', site_checks=?, rating=4.8 WHERE id=?",
                 ('{"reachable": true, "https": true, "mobile_friendly": true, "has_form": true}', a))
    scoring.rescore(conn, a)
    assert conn.execute("SELECT qualified_at FROM leads WHERE id=?", (a,)).fetchone()[0] is None
    db.upsert_candidate(conn, {"source": "google_places", "company": "Alpha Attorneys", "sector": "Law firm",
                               "town": "Durban", "rating": 3.1, "review_count": 25})
    scoring.rescore(conn, a)
    kinds = [r[0] for r in conn.execute("SELECT kind FROM lead_events WHERE lead_id=? ORDER BY id", (a,))]
    assert kinds == ["qualified", "rating_drop", "requalified"]
    assert metrics.goal(conn)["requalified_today"] == 1


def test_google_paging_stops_when_page_is_mostly_known(conn, monkeypatch):
    from leadengine import worker
    from leadengine.finders import google_places
    calls = []

    def fake_pages(conn_, town, cat, phrase, sector, client):
        for n in range(3):
            calls.append((phrase, n))
            yield [{"source": "google_places", "company": f"Firm {i}", "sector": sector, "town": town[0],
                    "phone": f"01100000{i:02d}", "rating": 4.5, "review_count": 10} for i in range(20)]

    monkeypatch.setattr(google_places, "search_pages", fake_pages)
    monkeypatch.setattr(google_places, "enabled", lambda: True)
    worker.seed_jobs(conn)
    job = conn.execute("SELECT * FROM search_jobs WHERE source='google_places' AND category='attorneys' "
                       "AND town='Durban'").fetchone()
    with httpx.Client() as client:
        assert worker.run_job(conn, job, client) == 20
    # keyword 1: page 1 all new, page 2 all known -> stop; keywords 2 and 3: page 1 all known -> stop
    assert calls == [("attorneys", 0), ("attorneys", 1), ("law firm", 0), ("divorce attorney", 0)]
    run = conn.execute("SELECT calls, results, new_leads FROM job_runs").fetchone()
    assert tuple(run) == (4, 80, 20)
    per_kw = conn.execute("SELECT phrase, calls, new_leads FROM phrase_runs ORDER BY id").fetchall()
    assert [tuple(r) for r in per_kw] == [("attorneys", 2, 20), ("law firm", 1, 0), ("divorce attorney", 1, 0)]
    assert conn.execute("SELECT DISTINCT found_by_phrase FROM leads").fetchone()[0] == "attorneys"


def test_scheduler_prefers_productive_categories_and_waits_on_dry_searches(conn, monkeypatch):
    from leadengine import db, worker
    from leadengine.finders import google_places
    monkeypatch.setattr(google_places, "enabled", lambda: True)
    worker.seed_jobs(conn)
    job = lambda cat, town: conn.execute("SELECT * FROM search_jobs WHERE source='google_places' AND category=? "
                                         "AND town=?", (cat, town)).fetchone()
    # dental in Polokwane produced 6 qualified leads from 2 calls; medical there produced none from 6
    for cat, calls, qualified in (("dental", 2, 6), ("medical", 6, 0)):
        j = job(cat, "Polokwane")
        conn.execute("INSERT INTO job_runs(job_id, source, town, category, ran_at, calls, results, new_leads) "
                     "VALUES (?, 'google_places', 'Polokwane', ?, ?, ?, 20, ?)", (j["id"], cat, db.now(), calls, qualified))
        for i in range(qualified):
            lid = _google_lead(conn, f"Dental {i}", town="Polokwane", phone=f"01500000{i:02d}")
            conn.execute("UPDATE leads SET found_by_job=? WHERE id=?", (j["id"], lid))
        conn.execute("UPDATE search_jobs SET last_run_at=?, last_found=? WHERE id=?", (db.now(), qualified, j["id"]))
    conn.commit()
    nxt = worker.next_job(conn, {"lssa", "openstreetmap"})
    assert nxt["source"] == "google_places" and nxt["category"] == "dental" and nxt["last_run_at"] is None
    # a dry search isn't due again after 30 days, only after 90
    old = "2000-01-01T00:00:00+00:00"
    from datetime import datetime, timedelta, timezone
    forty_days = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat()
    conn.execute("UPDATE search_jobs SET last_run_at=?, last_found=0 WHERE id=?", (forty_days, job("medical", "Durban")["id"]))
    conn.execute("UPDATE search_jobs SET last_run_at=?, last_found=9 WHERE id=?", (forty_days, job("dental", "Durban")["id"]))
    due = {(j["category"], j["town"]) for j in worker.due_jobs(conn, {"lssa", "openstreetmap"})}
    assert ("dental", "Durban") in due and ("medical", "Durban") not in due


def test_osm_jobs_only_for_categories_with_map_tags(conn):
    from leadengine import worker
    worker.seed_jobs(conn)
    cats = {r[0] for r in conn.execute("SELECT DISTINCT category FROM search_jobs WHERE source='openstreetmap'")}
    assert "conveyancing" not in cats and "payroll_tax" not in cats and "attorneys" in cats


def test_parallel_checks_record_site_going_down_and_drop_dead_emails(conn, monkeypatch):
    import json as _json
    from leadengine import db, enrich, worker
    lid = _google_lead(conn, "Gamma Dental", rating=4.6, website="https://gamma.co.za", email="info@gamma-old.co.za")
    conn.execute("UPDATE leads SET enriched_at='2000-01-01T00:00:00+00:00', site_checks=? WHERE id=?",
                 (_json.dumps({"reachable": True, "https": True, "mobile_friendly": True, "has_form": True}), lid))
    conn.commit()
    monkeypatch.setattr(enrich, "check_website", lambda url, client: {"reachable": False, "error": "ConnectTimeout"})
    monkeypatch.setattr(enrich, "email_domain_ok", lambda e: False if "gamma-old" in e else True)
    with httpx.Client() as client:
        assert worker.enrich_pending(conn, client) == 1
    row = conn.execute("SELECT * FROM leads WHERE id=?", (lid,)).fetchone()
    assert row["email"] is None and "gamma-old" in row["site_checks"]
    assert "Website went down since the last check" in row["reasons"]
    assert row["qualified_at"] is not None  # broken site pushed it over the bar
    assert conn.execute("SELECT kind FROM lead_events WHERE lead_id=? AND kind='website_down'", (lid,)).fetchone()


def test_email_domain_check_keeps_emails_when_dns_is_unreliable(monkeypatch):
    from leadengine import enrich
    monkeypatch.setattr(enrich, "_dns_trusted", False)
    enrich._domain_cache.clear()
    assert enrich.email_domain_ok("someone@made-up-domain.example") is None  # kept, not rejected
    assert enrich.email_domain_ok("x@gmail.com") is True


def test_yield_report_and_backfill(conn, client):
    from leadengine import db
    lid = _google_lead(conn, "Delta Attorneys")
    r = client.post("/api/login", json={"username": "maria", "password": "a-long-test-password",
                                        "code": client.totp.now()})
    stats = client.get("/api/stats").json()
    assert stats["goal"]["today"] == 1 and stats["towns"] > 150
    y = client.get("/api/yield").json()
    assert set(y) == {"by_source", "by_category", "best_towns", "weakest_towns", "keywords"}


def test_backfill_marks_old_qualified_leads_without_flooding_email(tmp_path):
    import sqlite3
    from leadengine import db, digest
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(db.SCHEMA.split("-- What happened")[0])  # leads table as it was before
    old.execute("INSERT INTO leads(dedupe_key, company, sector, icp_score, status, created_at, updated_at) "
                "VALUES ('a|', 'Old Firm', 'Law firm', 70, 'new', '2026-11-01T08:00:00+00:00', 'x')")
    old.commit(); old.close()
    conn = db.connect(path)
    db.init(conn)
    row = conn.execute("SELECT qualified_at FROM leads").fetchone()
    assert row[0] == "2026-11-01T08:00:00+00:00"
    assert digest.gather(conn)["new_total"] == 0



def test_keywords_ranked_by_qualified_leads_and_rotated_per_town(conn):
    from leadengine import db, metrics, worker
    worker.seed_jobs(conn)
    phrases = ["attorneys", "law firm", "divorce attorney", "RAF claims attorney"]
    job = conn.execute("SELECT id FROM search_jobs WHERE category='attorneys' AND town='Polokwane' "
                       "AND source='openstreetmap'").fetchone()[0]
    # in Polokwane, "RAF claims attorney" found 6 qualified leads from 2 calls; "attorneys" found none from 4
    for phrase, calls in (("RAF claims attorney", 2), ("attorneys", 4)):
        conn.execute("INSERT INTO phrase_runs(job_id, category, phrase, town, ran_at, calls) "
                     "VALUES (?, 'attorneys', ?, 'Polokwane', ?, ?)", (job, phrase, db.now(), calls))
    for i in range(6):
        lid = _google_lead(conn, f"RAF Firm {i}", town="Polokwane", phone=f"01500001{i:02d}",
                           job_id=job, phrase="RAF claims attorney")
    conn.commit()
    # in a new town the proven keyword goes first and the dud last
    assert metrics.rank_phrases(conn, "attorneys", phrases, "Durban")[0] == "RAF claims attorney"
    assert metrics.rank_phrases(conn, "attorneys", phrases, "Durban")[-1] == "attorneys"
    # back in Polokwane, keywords already used there step aside for untried ones
    assert metrics.rank_phrases(conn, "attorneys", phrases, "Polokwane")[:2] == ["law firm", "divorce attorney"]
    top = metrics.phrase_yield(conn, "attorneys")[0]
    assert top["phrase"] == "RAF claims attorney" and top["qualified"] == 6


def test_productive_search_returns_after_a_week_for_untried_keywords(conn, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from leadengine import db, worker
    from leadengine.finders import google_places
    monkeypatch.setattr(google_places, "enabled", lambda: True)
    worker.seed_jobs(conn)
    eight_days = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
    conn.execute("UPDATE search_jobs SET last_run_at=?, last_found=0", (db.now(),))  # nothing due
    j = conn.execute("SELECT id FROM search_jobs WHERE source='google_places' AND category='dental' "
                     "AND town='Bloemfontein'").fetchone()[0]
    conn.execute("UPDATE search_jobs SET last_run_at=?, last_found=12 WHERE id=?", (eight_days, j))
    conn.execute("INSERT INTO phrase_runs(job_id, category, phrase, town, ran_at, calls) "
                 "VALUES (?, 'dental', 'dentist', 'Bloemfontein', ?, 1)", (j, eight_days))
    conn.commit()
    assert [r["id"] for r in worker.due_jobs(conn, {"lssa", "openstreetmap"})] == [j]


# ---------- cold email drafts ----------

BANNED = ("—", "hope this", "hope you", "reach out", "touch base", "leverage", "streamline", "seamless",
          "utilize", "delve", "elevate", "empower", "cutting-edge", "game-changer", "don't hesitate", "love")


def _lead(**kw):
    base = {"id": 7, "company": "Botha Attorneys", "sector": "Law firm", "town": "Polokwane",
            "rating": None, "review_count": None, "website": None, "email": "info@botha.co.za",
            "contact_name": None, "reasons": [], "sources": ["google_places"], "site_checks": None}
    return {**base, **kw}


EMAIL_CASES = {
    "website_down": _lead(website="https://www.botha.co.za", site_checks={"reachable": False}),
    "no_website": _lead(reasons=["No website"], review_count=12),
    "rating_drop": _lead(reasons=["Rating dropped"], rating=3.6, review_count=20),
    "low_rating": _lead(rating=3.2, review_count=14),
    "outdated": _lead(website="http://botha.co.za", reasons=["Outdated website: no HTTPS"],
                      site_checks={"reachable": True, "https": False, "mobile_friendly": False,
                                   "stale_copyright": True, "copyright_year": 2016}),
    "general": _lead(sources=["lssa"]),
}


@pytest.mark.parametrize("angle", list(EMAIL_CASES))
@pytest.mark.parametrize("variant", [0, 1])
def test_cold_email_angles_are_specific_and_on_voice(angle, variant):
    from leadengine import outreach
    d = outreach.draft({**EMAIL_CASES[angle], "id": variant})
    assert d["angle"] == angle and d["to"] == "info@botha.co.za"
    text = (d["subject"] + "\n" + d["body"]).lower()
    for phrase in BANNED:
        assert phrase not in text, (angle, phrase)
    assert "botha" in text
    assert 'reply "no thanks"' in d["body"]
    assert d["body"].count("?") == 1  # exactly one ask
    assert "kind regards," in text


def test_cold_email_details_and_greetings():
    from leadengine import outreach
    assert outreach.greeting_name("Dr Anika Botha") == "Dr Botha"
    assert outreach.greeting_name("Adv Johan van der Merwe") == "Adv van der Merwe"
    assert outreach.greeting_name("Thabo Mokoena") == "Thabo"
    assert outreach.greeting_name("AC Smith") is None
    assert outreach.draft(_lead(contact_name="Thabo Mokoena"))["body"].startswith("Hi Thabo,")
    assert outreach.draft(_lead())["body"].startswith("Hi Botha Attorneys team,")
    assert "rated 3.2 on Google across 14 reviews" in outreach.draft(EMAIL_CASES["low_rating"])["body"]
    out = outreach.draft(EMAIL_CASES["outdated"])["body"]
    assert "© 2016" in out and "on a phone" in out and "Polokwane" in out
    # "No website" is only the angle once Google has confirmed it
    unconfirmed = _lead(reasons=["No website listed (not yet confirmed on Google)"])
    assert outreach.pick_angle(unconfirmed) == "general"


def test_cold_email_endpoint_and_csv(client, conn):
    from leadengine import db
    lid = db.upsert_candidate(conn, {"source": "google_places", "company": "Naidoo Dental", "sector": "Private practice: dental",
                                     "town": "Durban", "email": "hello@naidoo.co.za", "phone": "031 000 0000"})
    lid = lid if isinstance(lid, int) else conn.execute("SELECT id FROM leads").fetchone()[0]
    r = client.post("/api/login", json={"username": "maria", "password": "a-long-test-password",
                                        "code": client.totp.now()})
    csrf = r.json()["csrf"]
    d = client.get(f"/api/leads/{lid}/email").json()
    assert d["to"] == "hello@naidoo.co.za" and "Naidoo Dental" in d["body"]
    assert "email_body" in client.get("/api/export.csv").text.splitlines()[0]
    client.post("/api/dnc", json={"value": "hello@naidoo.co.za"}, headers={"X-CSRF-Token": csrf})
    assert client.get(f"/api/leads/{lid}/email").status_code == 409


def test_overview_counts_kpis_pipeline_and_status_events(client, conn):
    from leadengine import db
    for i, sector in enumerate(["Law firm", "Private practice: dental", "Finance: accounting & tax"]):
        db.upsert_candidate(conn, {"source": "google_places", "company": f"Firm {i}", "sector": sector,
                                   "town": "Durban", "email": f"a{i}@firm{i}.co.za", "phone": "031 000 000" + str(i)})
    conn.execute("UPDATE leads SET qualified_at=?, icp_score=60", (db.now(),))
    conn.commit()
    r = client.post("/api/login", json={"username": "maria", "password": "a-long-test-password",
                                        "code": client.totp.now()})
    csrf = r.json()["csrf"]
    lid = conn.execute("SELECT id FROM leads ORDER BY id LIMIT 1").fetchone()[0]
    client.patch(f"/api/leads/{lid}", json={"status": "contacted"}, headers={"X-CSRF-Token": csrf})
    client.patch(f"/api/leads/{lid}", json={"status": "replied"}, headers={"X-CSRF-Token": csrf})
    o = client.get("/api/overview").json()
    assert o["user"] == "maria"
    kpi = {k["label"]: k for k in o["kpis"]}
    assert kpi["Qualified leads"]["value"] == 3 and kpi["Emails sent"]["value"] == 1
    assert kpi["New with an email"]["value"] == 3 and kpi["Qualified leads"]["change_pct"] is None
    assert len(o["series"]) == 30 and {k: o["series"][-1][k] for k in o["groups"]} == {"Law": 1, "Health": 1, "Finance": 1}
    pipe = {p["status"]: p["count"] for p in o["pipeline"]}
    assert pipe["new"] == 2 and pipe["replied"] == 1
    assert [r["label"] for r in o["recent"][:2]] == ["Replied", "Email sent"]
    assert o["follow_ups"][0]["lead_id"] == lid


# ---------- laptop mode ----------

def test_laptop_schedule_catches_up_after_the_laptop_was_off():
    from datetime import datetime, timezone
    from leadengine import desktop
    now = datetime(2026, 12, 12, 9, 30, tzinfo=timezone.utc)  # 11:30 in South Africa
    assert desktop.backup_due(None, now)
    assert desktop.backup_due("2026-12-11T08:00:00+00:00 (copied to Google Drive)", now)
    assert not desktop.backup_due("2026-12-12T02:00:00+00:00 (local only: no Drive folder set)", now)
    # email: once per SA day, from 07:00, even if the laptop only woke up later
    assert desktop.digest_due(None, now, 7)
    assert desktop.digest_due("2026-12-11T05:00:00+00:00", now, 7)
    assert not desktop.digest_due("2026-12-12T05:10:00+00:00", now, 7)
    early = datetime(2026, 12, 12, 4, 0, tzinfo=timezone.utc)  # 06:00 SA
    assert not desktop.digest_due("2026-12-11T05:00:00+00:00", early, 7)


def test_settings_file_and_drive_folder_backup(tmp_path, monkeypatch, conn):
    import leadengine
    from leadengine import backup, config
    f = tmp_path / "settings.env"
    f.write_text("# comment\r\nSW_TEST_A=hello world\r\nSW_TEST_B=\"quoted\"\r\nSW_TEST_C=keep\r\n", encoding="utf-8")
    monkeypatch.setenv("SW_TEST_C", "from environment")
    leadengine.load_settings(f)
    assert os.environ["SW_TEST_A"] == "hello world" and os.environ["SW_TEST_B"] == "quoted"
    assert os.environ["SW_TEST_C"] == "from environment"  # the environment wins
    for k in ("SW_TEST_A", "SW_TEST_B"):
        monkeypatch.delenv(k)
    drive = tmp_path / "My Drive" / "Seamwise backups"
    monkeypatch.setattr(config, "BACKUP_REMOTE", "")
    monkeypatch.setattr(config, "BACKUP_COPY_DIR", str(drive))
    r = backup.make_backup("a long test passphrase", upload=True)
    assert r["uploaded"] and (drive / Path(r["file"]).name).exists()


def test_find_contact_details_flow(client, conn):
    from leadengine import db
    db.upsert_candidate(conn, {"source": "lssa", "company": "Botha Attorneys", "sector": "Law firm", "town": "Polokwane",
                               "contact_name": "J Botha", "contact_role": "Attorney (LSSA member)"})
    db.upsert_candidate(conn, {"source": "lssa", "company": "Naidoo Inc", "sector": "Law firm", "town": "Durban"})
    a, b = [r[0] for r in conn.execute("SELECT id FROM leads ORDER BY id")]
    conn.execute("UPDATE leads SET enriched_at=?", (db.now(),))
    conn.commit()
    r = client.post("/api/login", json={"username": "maria", "password": "a-long-test-password",
                                        "code": client.totp.now()})
    h = {"X-CSRF-Token": r.json()["csrf"]}
    assert len(client.get("/api/leads?flag=no_contact").json()["leads"]) == 2
    # a website typed without https is accepted, queued for a check
    lead = client.patch(f"/api/leads/{a}", json={"website": "bothalaw.co.za", "phone": "015 000 0000"}, headers=h).json()
    assert lead["website"] == "https://bothalaw.co.za" and lead["enriched_at"] is None
    assert client.patch(f"/api/leads/{a}", json={"website": "not a site"}, headers=h).status_code == 400
    # "I checked: no website" plus a phone and email: confirmed no-website, so it qualifies
    lead = client.patch(f"/api/leads/{b}", json={"no_website_checked": True, "phone": "031 000 0000",
                                                 "email": "info@naidoo.co.za"}, headers=h).json()
    assert "No website" in lead["reasons"] and "manual_no_website" in lead["sources"]
    assert lead["icp_score"] >= 40 and lead["qualified_at"]
    assert client.get("/api/leads?flag=no_contact").json()["leads"] == []
    # unticking it takes the confirmation away again
    lead = client.patch(f"/api/leads/{b}", json={"no_website_checked": False}, headers=h).json()
    assert "manual_no_website" not in lead["sources"] and "No website" not in lead["reasons"]


def test_openstreetmap_falls_back_to_another_server_when_busy():
    from leadengine.finders import openstreetmap
    from leadengine.targets import TOWNS
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if len(calls) == 1:
            return httpx.Response(502, text="Bad Gateway")
        return httpx.Response(200, json={"elements": [{"type": "node", "id": 1, "lat": -26.1, "lon": 28.05,
                                                       "tags": {"name": "Sandton Physio", "healthcare": "physiotherapist",
                                                                "phone": "011 000 0000"}}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        found = openstreetmap.search(TOWNS[0], "allied_health", ["healthcare=physiotherapist"], "Private practice: allied health", client)
    assert len(calls) == 2 and calls[0] != calls[1]
    assert [f["company"] for f in found] == ["Sandton Physio"]


# ---------- website finder ----------

def test_website_finder_guesses_and_verifies(conn, monkeypatch):
    import socket
    from leadengine import db, worker
    from leadengine.finders import website_finder as wf
    assert wf.candidates("Van Dyk Saayman Attorneys", "Law firm")[:2] == ["vandyksaayman.co.za", "vandyksaaymanattorneys.co.za"]
    page = "<html><title>Van Dyk Saayman Attorneys | Hermanus</title><body>" + "We are attorneys and conveyancers in Hermanus. " * 10 + \
           "<a href='mailto:info@vandyksaayman.co.za'>info@vandyksaayman.co.za</a></body></html>"
    parked = "<html><body>" + "This domain is for sale. " * 20 + "</body></html>"
    assert wf.page_matches(page, "Van Dyk Saayman Attorneys", "Hermanus", "Law firm")
    assert not wf.page_matches(parked, "Van Dyk Saayman Attorneys", "Hermanus", "Law firm")
    other = "<html><body>" + "Saayman Plumbing in Hermanus fixes pipes. " * 10 + "</body></html>"
    assert not wf.page_matches(other, "Van Dyk Saayman Attorneys", "Hermanus", "Law firm")
    # a one-word name needs the town as well as the kind of work
    botha = "<html><body>" + "Botha attorneys, specialists in property law. " * 10 + "</body></html>"
    assert not wf.page_matches(botha, "Botha Inc", "Polokwane", "Law firm")
    assert wf.page_matches(botha + " Polokwane", "Botha Inc", "Polokwane", "Law firm")

    real_gai = socket.getaddrinfo
    def fake_gai(host, *a, **k):
        if host in ("vandyksaaymanattorneys.co.za",):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        if host.endswith(".co.za"):
            raise socket.gaierror("no such host")
        return real_gai(host, *a, **k)
    monkeypatch.setattr(socket, "getaddrinfo", fake_gai)

    def handler(request):
        if request.url.host == "vandyksaaymanattorneys.co.za":
            if request.url.path == "/robots.txt":
                return httpx.Response(404)
            return httpx.Response(200, text=page, headers={"content-type": "text/html"})
        return httpx.Response(404)

    db.upsert_candidate(conn, {"source": "lssa", "company": "Van Dyk Saayman Attorneys", "sector": "Law firm",
                               "town": "Hermanus", "contact_name": "Lizani Lewis"})
    conn.execute("UPDATE leads SET enriched_at=?", (db.now(),))
    conn.commit()
    monkeypatch.setattr(worker.enrich, "email_domain_ok", lambda e: True)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert worker.find_websites(conn, client) == 1
        assert worker.find_websites(conn, client) == 0  # never searched twice
        worker.enrich_pending(conn, client)
    lead = dict(conn.execute("SELECT * FROM leads").fetchone())
    assert lead["website"] == "https://vandyksaaymanattorneys.co.za"
    assert lead["email"] == "info@vandyksaayman.co.za"
    assert conn.execute("SELECT kind FROM lead_events WHERE kind='website_found'").fetchone()


def ddg_page(results):
    from urllib.parse import quote
    blocks = "".join(
        f'<div class="result results_links web-result"><h2><a class="result__a" '
        f'href="//duckduckgo.com/l/?uddg={quote(url, safe="")}&rut=x">{title}</a></h2>'
        f'<a class="result__snippet">{snippet}</a></div>' for url, title, snippet in results)
    return f"<html><body>{blocks}</body></html>"


def test_web_search_finds_site_and_phone(conn, monkeypatch):
    import socket
    from leadengine import db, worker
    from leadengine.finders import web_search, website_finder as wf
    results = [
        ("https://www.property24.com/attorneys/clarks/1", "Clarks Attorneys | Property24",
         "Clarks Attorneys, Sandton. Tel 011 783 1066"),
        ("https://clarkplumbing.co.za/", "Clark Plumbing Sandton", "Plumbers in Sandton"),
        ("https://www.clarksattorneys.co.za/contact-us/", "Contact | Clarks Attorneys", "Get in touch with our team"),
    ]
    parsed = web_search.parse_ddg(ddg_page(results))
    assert [r.url for r in parsed] == [r[0] for r in results]
    assert wf.phone_from_results(parsed, {"company": "Clarks Attorneys", "town": "Sandton", "sector": "Law firm"}) == "011 783 1066"
    assert not wf.is_firm_site("www.property24.com") and wf.is_firm_site("www.clarksattorneys.co.za")

    site = "<html><title>Clarks Attorneys</title><body>" + "Clarks Attorneys, family law attorneys in Sandton. " * 8 + \
           "<a href='mailto:info@clarksattorneys.co.za'>info@clarksattorneys.co.za</a></body></html>"
    plumber = "<html><title>Clark Plumbing</title><body>" + "Clark Plumbing fixes geysers in Sandton. " * 8 + "</body></html>"
    seen = []

    def handler(request):
        host, path = request.url.host, request.url.path
        seen.append(host)
        if host == "html.duckduckgo.com":
            return httpx.Response(200, text=ddg_page(results))
        if path == "/robots.txt":
            return httpx.Response(404)
        if host == "www.clarksattorneys.co.za":
            return httpx.Response(200, text=site, headers={"content-type": "text/html"})
        if host == "clarkplumbing.co.za":
            return httpx.Response(200, text=plumber, headers={"content-type": "text/html"})
        return httpx.Response(404)

    real_gai = socket.getaddrinfo
    def fake_gai(host, *a, **k):
        if host.endswith(".co.za") or host.endswith(".com"):
            if host in ("www.clarksattorneys.co.za", "clarkplumbing.co.za"):
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
            raise socket.gaierror("no such host")  # the guessed addresses don't exist
        return real_gai(host, *a, **k)
    monkeypatch.setattr(socket, "getaddrinfo", fake_gai)

    db.upsert_candidate(conn, {"source": "lssa", "company": "Clarks Attorneys", "sector": "Law firm", "town": "Sandton"})
    conn.execute("UPDATE leads SET enriched_at=?, website_searched_at=?", (db.now(), db.now()))  # guessed before
    conn.commit()
    monkeypatch.setattr(worker.enrich, "email_domain_ok", lambda e: True)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert worker.find_websites(conn, client) == 1
        assert "property24.com" not in " ".join(seen)  # directories are never opened
        assert worker.find_websites(conn, client) == 0  # searched once only
        worker.enrich_pending(conn, client)
    lead = dict(conn.execute("SELECT * FROM leads").fetchone())
    assert lead["website"] == "https://www.clarksattorneys.co.za"
    assert lead["phone"] == "011 783 1066"
    assert lead["email"] == "info@clarksattorneys.co.za"
    kinds = {r[0] for r in conn.execute("SELECT kind FROM lead_events")}
    assert {"website_found", "phone_found"} <= kinds


def test_web_search_pauses_when_refused(conn, monkeypatch):
    from leadengine import config
    from leadengine.finders import web_search
    monkeypatch.setattr(config, "WEB_SEARCH_PER_DAY", 2)
    calls = []
    def handler(request):
        calls.append(1)
        return httpx.Response(202, text="<div class='anomaly-modal'></div>")
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert web_search.search("x", client) is None
        assert not web_search.available()  # paused for an hour after a refusal
        assert web_search.search("y", client) is None and len(calls) == 1
    web_search._state.update(paused_until=0.0, count=2)
    assert not web_search.available()  # daily allowance used up


def test_web_search_with_no_site_counts_as_no_website():
    from leadengine.scoring import score
    base = {"company": "Botha Inc", "sources": ["lssa"], "contact_name": "J Botha", "phone": "015 291 0000"}
    low, reasons, _ = score(dict(base), None, "small")
    assert low < 40 and "No website listed (not yet confirmed on Google)" in reasons
    searched, reasons, _ = score(dict(base, web_searched_at="2026-12-15T10:00:00+00:00"), None, "small")
    assert searched >= 40 and "No website found online" in reasons
    # still not qualified without any way to reach them
    unreachable, _, _ = score({k: v for k, v in base.items() if k != "phone"} | {"web_searched_at": "x"}, None, "small")
    assert unreachable < 40


def test_username_ignores_capitals_and_spaces(conn):
    from fastapi.testclient import TestClient
    from leadengine import auth, cli
    from leadengine.app import app
    uri = auth.create_user(conn, "Maria van Rooyen", "a-long-test-password")
    totp = pyotp.TOTP(uri.split("secret=")[1].split("&")[0])
    c = TestClient(app)
    for typed in ("MariavanRooyen", "maria van rooyen", " Maria  Van Rooyen "):
        r = c.post("/api/login", json={"username": typed, "password": "a-long-test-password", "code": totp.now()})
        assert r.status_code == 200, typed
    # resetting with a different spelling updates the same login instead of adding a second one
    auth.create_user(conn, "mariavanrooyen", "another-long-password")
    assert [r["username"] for r in conn.execute("SELECT username FROM users")] == ["Maria van Rooyen"]
    # a lockout under one spelling covers the others, and `unlock` clears it
    for _ in range(5):
        auth.record_failure(conn, "1.2.3.4", "MariavanRooyen")
    assert auth.is_locked(conn, "9.9.9.9", "maria van rooyen")
    conn.commit()
    cli.unlock()
    assert not auth.is_locked(conn, "1.2.3.4", "Maria van Rooyen")


def test_circles_back_for_missing_emails(conn, monkeypatch):
    from urllib.parse import parse_qs
    from leadengine import config, db, worker
    queries = []
    pages = {
        0: [("https://www.property24.com/x", "Kemp Attorneys - Property24", "Kemp Attorneys East London. Email info@property24.com")],
        1: [("https://www.yellosa.co.za/kemp", "Kemp Attorneys | East London",
             "Kemp Attorneys, East London. Tel 043 722 1234. Email: reception@kempattorneys.co.za")],
    }

    def handler(request):
        if request.url.host == "html.duckduckgo.com":
            q = parse_qs(request.content.decode())["q"][0]
            queries.append(q)
            return httpx.Response(200, text=ddg_page(pages[min(len(queries) - 1, 1)]))
        return httpx.Response(404)

    monkeypatch.setattr(worker.enrich, "email_domain_ok", lambda e: True)
    db.upsert_candidate(conn, {"source": "lssa", "company": "Kemp Attorneys", "sector": "Law firm", "town": "East London"})
    ts = db.now()
    conn.execute("UPDATE leads SET enriched_at=?, website_searched_at=?, web_searched_at=?", (ts, ts, ts))
    conn.commit()
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert worker.find_missing_emails(conn, client) == 0       # 1st try: only a directory's own address
        assert worker.find_missing_emails(conn, client) == 0       # not due again for a week
        old = "2000-01-01T00:00:00+00:00"
        conn.execute("UPDATE leads SET email_searched_at=?", (old,))
        conn.commit()
        assert worker.find_missing_emails(conn, client) == 1       # 2nd try, other wording: found
    assert queries[0] != queries[1] and "email" in queries[0]
    lead = dict(conn.execute("SELECT * FROM leads").fetchone())
    assert lead["email"] == "reception@kempattorneys.co.za" and lead["phone"] == "043 722 1234"
    assert lead["email_attempts"] == 2
    assert {"email_found", "phone_found"} <= {r[0] for r in conn.execute("SELECT kind FROM lead_events")}
    # a paused search doesn't use up a try
    conn.execute("UPDATE leads SET email=NULL, email_searched_at=?", (old,))
    conn.commit()
    monkeypatch.setattr(config, "WEB_SEARCH_PER_DAY", 0)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert worker.find_missing_emails(conn, client) == 0
    assert conn.execute("SELECT email_attempts FROM leads").fetchone()[0] == 2


def test_openstreetmap_skips_servers_sending_bad_answers():
    from leadengine.finders import openstreetmap
    from leadengine.targets import TOWNS
    openstreetmap._bad_until.clear()
    calls = []
    good = {"elements": [{"type": "node", "id": 7, "lat": -26.1, "lon": 28.05,
                          "tags": {"name": "Lynnwood Therapy", "healthcare": "physiotherapist"}}]}

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "overpass-api.de":
            return httpx.Response(200, json={"elements": [], "remark": "runtime error: Query timed out"})
        if request.url.host == "overpass.private.coffee":
            return httpx.Response(200, text="<html>Too busy</html>", headers={"content-type": "text/html"})
        return httpx.Response(200, json=good)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        found = openstreetmap.search(TOWNS[0], "allied_health", ["healthcare=physiotherapist"], "Private practice: allied health", client)
        assert [f["company"] for f in found] == ["Lynnwood Therapy"]
        assert calls == ["overpass-api.de", "overpass.private.coffee", "overpass.kumi.systems"]
        calls.clear()
        openstreetmap.search(TOWNS[0], "allied_health", ["healthcare=physiotherapist"], "Private practice: allied health", client)
        assert calls[0] == "overpass.kumi.systems"  # the misbehaving servers are skipped for a while
    openstreetmap._bad_until.clear()


def test_web_search_pauses_longer_while_refused_and_resets(monkeypatch):
    import time as _time
    from leadengine import config
    from leadengine.finders import web_search
    monkeypatch.setattr(config, "WEB_SEARCH_GAP", 0)
    answers = [httpx.Response(202, text="")] * 4 + [httpx.Response(200, text="<html></html>")]
    with httpx.Client(transport=httpx.MockTransport(lambda r: answers.pop(0))) as client:
        pauses = []
        for _ in range(4):
            web_search._state["paused_until"] = 0.0
            start = _time.time()
            assert web_search.search("x", client) is None
            pauses.append(round((web_search._state["paused_until"] - start) / 3600))
        assert pauses == [1, 2, 4, 6]  # longer each time, never over 6 hours
        web_search._state["paused_until"] = 0.0
        assert web_search.search("x", client) == []
        assert web_search._state["strikes"] == 0  # a search that works resets it
