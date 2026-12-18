"""Secure web API + dashboard. Run behind Caddy (HTTPS) on 127.0.0.1."""
import csv
import io
import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import auth, backup, config, db, digest, metrics, outreach, scoring, spreadsheet
from .targets import SECTORS, TOWNS

STATIC = Path(__file__).parent / "static"
COOKIE = "le_session"
STATUSES = ("new", "contacted", "replied", "meeting", "won", "lost", "excluded", "do_not_contact")
SORTS = {"score": "icp_score DESC, id DESC", "newest": "id DESC", "company": "company COLLATE NOCASE"}

@asynccontextmanager
async def lifespan(_app):
    with db.session():  # creates the tables on first start
        pass
    yield


app = FastAPI(title="Seamwise Lead Engine", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


def get_conn():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def current_session(request: Request, conn=Depends(get_conn)):
    sess = auth.get_session(conn, request.cookies.get(COOKIE))
    if not sess:
        raise HTTPException(401, "Please log in")
    if request.method not in ("GET", "HEAD") and not auth.csrf_ok(sess, request.headers.get("X-CSRF-Token")):
        raise HTTPException(403, "Security token missing; reload the page")
    return sess


# ---------- auth ----------

class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)
    code: str = Field(max_length=12)


@app.post("/api/login")
def login(body: LoginIn, request: Request, response: Response, conn=Depends(get_conn)):
    ip = request.client.host if request.client else "unknown"
    if auth.is_locked(conn, ip, body.username):
        raise HTTPException(429, f"Too many attempts. Try again in {auth.LOCKOUT_MINUTES} minutes.")
    user = auth.verify_login(conn, body.username, body.password, body.code)
    if not user:
        auth.record_failure(conn, ip, body.username)
        db.audit(conn, body.username[:64], "login_failed", ip)
        raise HTTPException(401, "Username, password or 6-digit code is wrong")
    token, csrf = auth.new_session(conn, user["id"])
    response.set_cookie(COOKIE, token, httponly=True, secure=config.COOKIE_SECURE, samesite="strict",
                        max_age=config.SESSION_HOURS * 3600, path="/")
    db.audit(conn, user["username"], "login", ip)
    return {"username": user["username"], "csrf": csrf}


@app.post("/api/logout")
def logout(request: Request, response: Response, sess=Depends(current_session), conn=Depends(get_conn)):
    auth.end_session(conn, request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/api/me")
def me(sess=Depends(current_session)):
    return {"username": sess["username"], "csrf": sess["csrf_token"]}


# ---------- leads ----------

def _filters(q, status, sector, province, min_score, flag):
    where, args = [], []
    if q:
        where.append("(company LIKE ? OR town LIKE ? OR email LIKE ? OR contact_name LIKE ?)")
        args += [f"%{q}%"] * 4
    if status:
        where.append("status = ?")
        args.append(status)
    else:
        where.append("status NOT IN ('excluded', 'do_not_contact')")
    if sector:
        where.append("sector = ?")
        args.append(sector)
    if province:
        where.append("province = ?")
        args.append(province)
    if min_score:
        where.append("icp_score >= ?")
        args.append(min_score)
    if flag == "no_website":
        where.append("(website IS NULL OR website = '') AND sources LIKE '%google_places%'")
    elif flag == "low_rating":
        where.append("rating < 4.0 AND review_count > 0")
    elif flag == "outdated":
        where.append("reasons LIKE '%Outdated website%' OR reasons LIKE '%Website broken%'")
    elif flag == "has_email":
        where.append("email IS NOT NULL")
    elif flag == "no_contact":
        where.append("email IS NULL AND COALESCE(phone, '') = '' AND COALESCE(website, '') = '' "
                     "AND sources NOT LIKE '%manual_no_website%'")
    return (" WHERE " + " AND ".join(f"({w})" for w in where)) if where else "", args


def _lead_out(row) -> dict:
    d = dict(row)
    for k in ("reasons", "sources", "site_checks", "source_ids"):
        d[k] = json.loads(d[k]) if d.get(k) else ([] if k in ("reasons", "sources") else None)
    d.pop("dedupe_key", None)
    return d


@app.get("/api/leads")
def list_leads(q: str = "", status: str = "", sector: str = "", province: str = "", min_score: int = 0,
               flag: str = "", sort: str = "score", page: int = 1, per_page: int = 50,
               sess=Depends(current_session), conn=Depends(get_conn)):
    per_page = max(1, min(per_page, 200))
    page = max(1, page)
    where, args = _filters(q[:100], status, sector, province, min_score, flag)
    total = conn.execute(f"SELECT COUNT(*) FROM leads{where}", args).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM leads{where} ORDER BY {SORTS.get(sort, SORTS['score'])} LIMIT ? OFFSET ?",
        (*args, per_page, (page - 1) * per_page),
    ).fetchall()
    return {"total": total, "page": page, "per_page": per_page, "leads": [_lead_out(r) for r in rows]}


@app.get("/api/leads/{lead_id}")
def get_lead(lead_id: int, sess=Depends(current_session), conn=Depends(get_conn)):
    row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Lead not found")
    return _lead_out(row)


@app.get("/api/leads/{lead_id}/email")
def lead_email(lead_id: int, sess=Depends(current_session), conn=Depends(get_conn)):
    lead = get_lead(lead_id, sess, conn)
    if lead["status"] in ("excluded", "do_not_contact") or db.is_do_not_contact(
            conn, lead.get("email"), lead.get("website"), lead.get("phone")):
        raise HTTPException(409, "This firm is excluded or on the do-not-contact list")
    return outreach.draft(lead)


class LeadPatch(BaseModel):
    status: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=5000)
    contact_name: Optional[str] = Field(None, max_length=200)
    contact_role: Optional[str] = Field(None, max_length=200)
    email: Optional[str] = Field(None, max_length=254)
    phone: Optional[str] = Field(None, max_length=40)
    website: Optional[str] = Field(None, max_length=300)
    no_website_checked: Optional[bool] = None  # "I checked: this firm has no website"


CONTACT_FIELDS = ("contact_name", "email", "phone", "website", "no_website_checked")


def _clean_website(value: str) -> str | None:
    """'' clears it; 'smithlaw.co.za' becomes 'https://smithlaw.co.za'. Only http(s) web addresses."""
    from urllib.parse import urlparse
    v = value.strip()
    if not v:
        return None
    if "://" not in v:
        v = "https://" + v
    u = urlparse(v)
    if u.scheme not in ("http", "https") or not u.hostname or "." not in u.hostname or " " in v:
        raise HTTPException(400, "That doesn't look like a website address, e.g. smithlaw.co.za")
    return v


@app.patch("/api/leads/{lead_id}")
def update_lead(lead_id: int, body: LeadPatch, sess=Depends(current_session), conn=Depends(get_conn)):
    changes = body.model_dump(exclude_none=True)
    if "status" in changes and changes["status"] not in STATUSES:
        raise HTTPException(400, "Unknown status")
    if not changes:
        return get_lead(lead_id, sess, conn)
    before = conn.execute("SELECT status, website, sources FROM leads WHERE id=?", (lead_id,)).fetchone()
    if not before:
        raise HTTPException(404, "Lead not found")
    touched_contact = any(k in changes for k in CONTACT_FIELDS)
    for k in ("email", "phone", "contact_name"):  # an emptied field means "none", not ""
        if k in changes and not changes[k].strip():
            changes[k] = None
    if "website" in changes:
        changes["website"] = _clean_website(changes["website"])
        if changes["website"] != before["website"]:
            # new or changed site: the engine checks it on its next round (finds emails, scores the site)
            changes["enriched_at"] = None
            changes["site_checks"] = None
    if "no_website_checked" in changes:
        sources = [s for s in json.loads(before["sources"] or "[]") if s != "manual_no_website"]
        if changes.pop("no_website_checked"):
            sources.append("manual_no_website")
        changes["sources"] = json.dumps(sources)
    if changes:
        sets = ", ".join(f"{k}=?" for k in changes)
        conn.execute(f"UPDATE leads SET {sets}, updated_at=? WHERE id=?", (*changes.values(), db.now(), lead_id))
    if "status" in changes and before["status"] != changes["status"]:
        db.add_event(conn, lead_id, "status_" + changes["status"])
    if touched_contact:
        scoring.rescore(conn, lead_id)
    conn.commit()
    db.audit(conn, sess["username"], "lead_update", f"{lead_id}: {', '.join(changes)}")
    return get_lead(lead_id, sess, conn)


def _csv_safe(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _export_rows(conn, q, status, sector, province, min_score, flag) -> list[dict]:
    """Leads in the current dashboard filter, with reasons as text and the cold email draft added."""
    where, args = _filters(q[:100], status, sector, province, min_score, flag)
    rows = conn.execute(f"SELECT * FROM leads{where} ORDER BY icp_score DESC", args).fetchall()
    out_rows = []
    for r in rows:
        d = dict(r)
        out = _lead_out(r)
        d["reasons"] = "; ".join(out["reasons"])
        d["created_at"] = (d.get("created_at") or "")[:10]
        blocked = d["status"] in ("excluded", "do_not_contact")
        mail = None if blocked else outreach.draft(out)
        d["email_subject"], d["email_body"] = (mail["subject"], mail["body"]) if mail else ("", "")
        out_rows.append(d)
    return out_rows


@app.get("/api/export.csv")
def export_csv(q: str = "", status: str = "", sector: str = "", province: str = "", min_score: int = 0,
               flag: str = "", sess=Depends(current_session), conn=Depends(get_conn)):
    rows = _export_rows(conn, q, status, sector, province, min_score, flag)
    cols = ["company", "sector", "town", "province", "contact_name", "contact_role", "email", "email_type",
            "phone", "website", "rating", "review_count", "size_band", "icp_score", "reasons", "status",
            "notes", "created_at", "email_subject", "email_body"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cols)
    for d in rows:
        w.writerow([_csv_safe(d[c]) for c in cols])
    db.audit(conn, sess["username"], "export", f"{len(rows)} rows")
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="seamwise-leads.csv"'})


@app.get("/api/export.xlsx")
def export_xlsx(q: str = "", status: str = "", sector: str = "", province: str = "", min_score: int = 0,
                flag: str = "", sess=Depends(current_session), conn=Depends(get_conn)):
    rows = [d for d in _export_rows(conn, q, status, sector, province, min_score, flag)
            if d["status"] != "do_not_contact"]  # opted-out firms never leave the dashboard
    data = spreadsheet.build(rows)
    db.audit(conn, sess["username"], "export_xlsx", f"{len(rows)} rows")
    name = f"seamwise-leads-{db.now()[:10]}.xlsx"
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------- do not contact (POPIA opt-outs) ----------

class DncIn(BaseModel):
    value: str = Field(min_length=3, max_length=254)
    reason: str = Field("", max_length=500)


@app.get("/api/dnc")
def list_dnc(sess=Depends(current_session), conn=Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM do_not_contact ORDER BY id DESC").fetchall()]


@app.post("/api/dnc")
def add_dnc(body: DncIn, sess=Depends(current_session), conn=Depends(get_conn)):
    raw = body.value.strip().lower()
    value = raw if "@" in raw else (db.normalise_phone(raw) if raw.replace(" ", "").replace("+", "").isdigit()
                                     else db.domain_of(raw)) or raw
    conn.execute("INSERT OR IGNORE INTO do_not_contact(value, reason, created_at) VALUES (?,?,?)",
                 (value, body.reason, db.now()))
    marked = 0
    for r in conn.execute("SELECT id, email, website, phone FROM leads").fetchall():
        if db.is_do_not_contact(conn, r["email"], r["website"], r["phone"]):
            marked += conn.execute("UPDATE leads SET status='do_not_contact', updated_at=? WHERE id=? "
                                   "AND status != 'do_not_contact'", (db.now(), r["id"])).rowcount
    conn.commit()
    db.audit(conn, sess["username"], "dnc_add", f"{value} ({marked} leads)")
    return {"value": value, "leads_marked": marked}


@app.delete("/api/dnc/{dnc_id}")
def remove_dnc(dnc_id: int, sess=Depends(current_session), conn=Depends(get_conn)):
    conn.execute("DELETE FROM do_not_contact WHERE id=?", (dnc_id,))
    conn.commit()
    db.audit(conn, sess["username"], "dnc_remove", str(dnc_id))
    return {"ok": True}


# ---------- status ----------

@app.get("/api/stats")
def stats(sess=Depends(current_session), conn=Depends(get_conn)):
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    active = "status NOT IN ('excluded','do_not_contact')"
    ws = dict(conn.execute("SELECT * FROM worker_status WHERE id=1").fetchone())
    return {
        "total": one(f"SELECT COUNT(*) FROM leads WHERE {active}"),
        "hot": one(f"SELECT COUNT(*) FROM leads WHERE {active} AND icp_score >= 60"),
        "new_today": one("SELECT COUNT(*) FROM leads WHERE created_at >= date('now')"),
        "no_website": one(f"SELECT COUNT(*) FROM leads WHERE {active} AND (website IS NULL OR website='') AND sources LIKE '%google_places%'"),
        "with_email": one(f"SELECT COUNT(*) FROM leads WHERE {active} AND email IS NOT NULL"),
        "excluded": one("SELECT COUNT(*) FROM leads WHERE status IN ('excluded','do_not_contact')"),
        "by_status": {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM leads GROUP BY status")},
        "by_sector": {r[0]: r[1] for r in conn.execute(
            f"SELECT sector, COUNT(*) FROM leads WHERE {active} GROUP BY sector ORDER BY 2 DESC")},
        "goal": metrics.goal(conn),
        "towns": len(TOWNS),
        "jobs_done": one("SELECT COUNT(*) FROM search_jobs WHERE last_run_at IS NOT NULL"),
        "jobs_total": one("SELECT COUNT(*) FROM search_jobs"),
        "worker": ws,
        "google_calls_today": db.api_calls_today(conn, "google_places"),
        "google_daily_limit": config.GOOGLE_DAILY_CALL_LIMIT,
        "google_enabled": bool(config.GOOGLE_PLACES_API_KEY),
        "digest": {"enabled": config.DIGEST_ENABLED, "to": config.DIGEST_TO, "missing": digest.configured(),
                   "last_sent": (conn.execute("SELECT value FROM meta WHERE key='last_digest_at'").fetchone() or [None])[0]},
        "sectors": SECTORS,
        "provinces": sorted({t[1] for t in TOWNS}),
        "statuses": STATUSES,
    }


@app.get("/api/overview")
def overview(sess=Depends(current_session), conn=Depends(get_conn)):
    return {"user": sess["username"], **metrics.overview(conn)}


@app.get("/api/yield")
def yield_report(sess=Depends(current_session), conn=Depends(get_conn)):
    """Which sources, sectors and towns produce qualified leads, per search spent."""
    towns = metrics.yield_by(conn, "town", "google_places") or metrics.yield_by(conn, "town")
    return {
        "by_source": metrics.yield_by(conn, "source"),
        "by_category": metrics.yield_by(conn, "category"),
        "best_towns": towns[:10],
        "weakest_towns": [t for t in towns if t["calls"] >= 3][-10:][::-1],
        "keywords": metrics.phrase_yield(conn)[:25],
    }


@app.get("/api/audit")
def audit_log(sess=Depends(current_session), conn=Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 100")]


_backup_lock = threading.Lock()


@app.post("/api/backup")
def backup_now(sess=Depends(current_session), conn=Depends(get_conn)):
    if not _backup_lock.acquire(blocking=False):
        raise HTTPException(409, "A backup is already running")

    def run():
        try:
            backup.make_backup()
        finally:
            _backup_lock.release()

    threading.Thread(target=run, daemon=True).start()
    db.audit(conn, sess["username"], "backup_requested")
    return {"started": True}


@app.post("/api/digest/test")
def digest_test(sess=Depends(current_session), conn=Depends(get_conn)):
    try:
        r = digest.run(conn, test=True)
    except Exception as e:  # SMTP errors: show the reason, never the password
        raise HTTPException(502, f"Email failed: {type(e).__name__}: {str(e)[:200]}")
    if not r["sent"]:
        raise HTTPException(400, r["reason"])
    return r


# ---------- dashboard ----------

app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return FileResponse(STATIC / "sw.js", media_type="text/javascript")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.exception_handler(404)
async def not_found(request: Request, exc):
    detail = getattr(exc, "detail", "Not found")
    return JSONResponse({"detail": detail}, status_code=404)
