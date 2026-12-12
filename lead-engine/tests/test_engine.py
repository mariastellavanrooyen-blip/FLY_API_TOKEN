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
    pts, reasons, excluded = score({"website": None, "rating": 3.2, "review_count": 14,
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
    pts, reasons, _ = score({"website": "http://x.co.za", "rating": 4.6, "review_count": 30}, checks, "small")
    assert any(r.startswith("Outdated website") and "no HTTPS" in r for r in reasons)
    assert pts >= 40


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
    db.upsert_candidate(conn, {"source": "x", "company": "Later Inc", "sector": "Law firm", "town": "Durban"})
    digest.run(conn, test=True)
    assert digest.gather(conn)["new_total"] == 1


def test_digest_reports_missing_settings(conn, monkeypatch):
    from leadengine import config, digest
    monkeypatch.setattr(config, "SMTP_PASSWORD", "")
    r = digest.run(conn)
    assert not r["sent"] and "SMTP_PASSWORD" in r["reason"]
