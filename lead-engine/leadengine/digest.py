"""Daily email: your top new leads since the last digest, plus engine health.

Sent through any SMTP account. With Gmail, use an app password (Google
Account > Security > 2-Step Verification > App passwords), never your real
password. Every scraped value is HTML-escaped before it goes into the email."""
import html
import json
import smtplib
import ssl
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from . import config, db, metrics

INK, CYAN, GREY, LINE, MIST = "#0E0F11", "#0BB4E4", "#5B616A", "#DCDFE3", "#EEF0F2"
ACTIVE = "status NOT IN ('excluded','do_not_contact')"


def _get_meta(conn, key):
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def _set_meta(conn, key, value):
    conn.execute("INSERT INTO meta(key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, value))
    conn.commit()


def gather(conn) -> dict:
    """Leads that qualified (or re-qualified) since the last digest.

    Tracked by event id, which only ever grows, so no lead is missed or sent twice."""
    last_event = int(_get_meta(conn, "last_digest_event_id") or 0)
    max_event = conn.execute("SELECT COALESCE(MAX(id), 0) FROM lead_events").fetchone()[0]
    window = ("id IN (SELECT lead_id FROM lead_events WHERE kind IN ('qualified','requalified') "
              "AND id > ? AND id <= ?) AND qualified_at IS NOT NULL")
    w = (last_event, max_event)
    rows = conn.execute(
        f"SELECT *, EXISTS(SELECT 1 FROM lead_events e WHERE e.lead_id = leads.id AND e.kind = 'requalified' "
        f"AND e.id > ? AND e.id <= ?) AS requalified FROM leads WHERE {ACTIVE} AND {window} AND icp_score >= ? "
        "ORDER BY icp_score DESC, id DESC LIMIT ?",
        (*w, *w, config.DIGEST_MIN_SCORE, config.DIGEST_TOP_N),
    ).fetchall()
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    ws = conn.execute("SELECT * FROM worker_status WHERE id=1").fetchone()
    heartbeat = ws["heartbeat"] if ws else None
    alive = bool(heartbeat) and \
        datetime.now(timezone.utc) - datetime.fromisoformat(heartbeat) < timedelta(minutes=15)
    goal = metrics.goal(conn)
    return {
        "max_event": max_event,
        "leads": [dict(r) for r in rows],
        "new_total": one(f"SELECT COUNT(*) FROM leads WHERE {ACTIVE} AND {window}", *w),
        "hot_total": one(f"SELECT COUNT(*) FROM leads WHERE {ACTIVE} AND {window} AND icp_score >= 60", *w),
        "requalified_total": one(
            f"SELECT COUNT(DISTINCT lead_id) FROM lead_events WHERE kind='requalified' AND id > ? AND id <= ?", *w),
        "all_total": one(f"SELECT COUNT(*) FROM leads WHERE {ACTIVE} AND qualified_at IS NOT NULL"),
        "yesterday": goal["last_7_days"][-2]["qualified"],
        "goal_min": goal["min"], "goal_max": goal["max"],
        "engine_alive": alive,
        "heartbeat": heartbeat,
        "last_backup": ws["last_backup"] if ws else None,
    }


def _goal_line(d: dict) -> str:
    y, lo, hi = d["yesterday"], d["goal_min"], d["goal_max"]
    verdict = "below the goal" if y < lo else "on target" if y <= hi else "above the goal"
    return f"Yesterday: {y} qualified leads ({verdict} of {lo}–{hi} a day)."


def _reasons(lead) -> list[str]:
    return json.loads(lead["reasons"] or "[]")


def _contact(lead) -> str:
    who = lead["contact_name"] and f"{lead['contact_name']}" + (f" ({lead['contact_role']})" if lead["contact_role"] else "")
    return " · ".join(x for x in (who, lead["email"], lead["phone"]) if x) or "No contact details yet"


def subject(d: dict) -> str:
    if not d["engine_alive"]:
        return "Seamwise leads: the search engine has stopped"
    if not d["new_total"]:
        return "Seamwise leads: no new qualified leads today"
    return f"Seamwise leads: {d['new_total']} qualified, {d['hot_total']} hot"


def render_text(d: dict) -> str:
    lines = [subject(d), ""]
    if not d["engine_alive"]:
        lines += [f"The search engine hasn't checked in since {d['heartbeat'] or 'it started'}. "
                  "Open the System tab or restart the services on the server.", ""]
    lines.append(f"{d['new_total']} qualified leads since the last email ({d['hot_total']} scoring 60+, "
                 f"{d['requalified_total']} back on the list after a change). "
                 f"{d['all_total']} qualified leads in total.")
    lines.append(_goal_line(d))
    if d["leads"]:
        lines += ["", f"Top {len(d['leads'])}:"]
        for i, l in enumerate(d["leads"], 1):
            back = " (back on the list)" if l.get("requalified") else ""
            lines += [f"{i}. [{l['icp_score']}] {l['company']}{back} — {l['sector']}, {l['town'] or ''}",
                      f"   {_contact(l)}",
                      f"   Why: {'; '.join(_reasons(l)) or '-'}"]
    if config.DASHBOARD_URL:
        lines += ["", f"Open the dashboard: {config.DASHBOARD_URL}"]
    lines += ["", f"Last backup: {d['last_backup'] or 'none yet'}"]
    return "\n".join(lines)


def render_html(d: dict) -> str:
    e = html.escape
    alert = ""
    if not d["engine_alive"]:
        alert = (f'<p style="background:#FBE9E6;border-left:4px solid #C2412D;padding:12px 14px;margin:0 0 18px">'
                 f'<b>The search engine has stopped.</b> Last seen {e(d["heartbeat"] or "never")}. '
                 f'Open the System tab or restart the services on the server.</p>')
    cards = []
    for l in d["leads"]:
        score_bg, score_fg = (INK, CYAN) if l["icp_score"] >= 60 else ("#E3F6FC", INK)
        chips = "".join(f'<span style="display:inline-block;background:{MIST};border-radius:6px;padding:2px 8px;'
                        f'margin:4px 4px 0 0;font-size:12px">{e(r)}</span>' for r in _reasons(l))
        rating = f" · ★ {l['rating']:.1f} ({l['review_count']})" if l["rating"] is not None else ""
        back = (f' <span style="color:{CYAN};font-size:12px;font-weight:500">back on the list</span>'
                if l.get("requalified") else "")
        cards.append(
            f'<tr><td style="padding:12px 0;border-top:1px solid {LINE}">'
            f'<table role="presentation" cellpadding="0" cellspacing="0"><tr>'
            f'<td valign="top" style="width:46px"><div style="width:42px;height:42px;line-height:42px;border-radius:10px;'
            f'text-align:center;font-weight:700;background:{score_bg};color:{score_fg}">{l["icp_score"]}</div></td>'
            f'<td valign="top" style="padding-left:12px"><div style="font-weight:700;font-size:15px">{e(l["company"])}'
            f'{back}</div>'
            f'<div style="color:{GREY};font-size:13px">{e(l["sector"])} · {e(l["town"] or "")}{e(rating)}</div>'
            f'<div style="font-size:13px;margin-top:2px">{e(_contact(l))}</div>{chips}</td></tr></table></td></tr>')
    body = "".join(cards) or (f'<tr><td style="padding:12px 0;color:{GREY}">No new leads scored '
                              f'{config.DIGEST_MIN_SCORE}+ since the last email. The engine keeps searching.</td></tr>')
    button = (f'<p style="margin:22px 0 0"><a href="{e(config.DASHBOARD_URL)}" style="background:{INK};color:#fff;'
              f'text-decoration:none;padding:11px 20px;border-radius:999px;font-weight:500">Open the dashboard</a></p>'
              if config.DASHBOARD_URL else "")
    return f"""<!DOCTYPE html><html><body style="margin:0;background:{MIST};font-family:'DM Sans',Arial,sans-serif;color:{INK}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#fff;border-radius:14px;overflow:hidden">
<tr><td style="background:{INK};padding:18px 24px;color:#fff"><span style="font-weight:700;letter-spacing:.28em">SEAMWISE</span>
<span style="color:{CYAN};font-size:13px;margin-left:8px">Lead Engine · daily leads</span></td></tr>
<tr><td style="padding:22px 24px">{alert}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td style="background:{INK};color:#fff;border-radius:10px;padding:12px 14px;width:33%"><div style="font-size:24px;font-weight:700;color:{CYAN}">{d["new_total"]}</div><div style="font-size:12px;color:#AEB4BC">qualified leads</div></td>
<td style="width:8px"></td>
<td style="border:1px solid {LINE};border-radius:10px;padding:12px 14px;width:33%"><div style="font-size:24px;font-weight:700">{d["hot_total"]}</div><div style="font-size:12px;color:{GREY}">hot (60+)</div></td>
<td style="width:8px"></td>
<td style="border:1px solid {LINE};border-radius:10px;padding:12px 14px;width:33%"><div style="font-size:24px;font-weight:700">{d["all_total"]}</div><div style="font-size:12px;color:{GREY}">qualified in total</div></td>
</tr></table>
<p style="margin:14px 0 0;font-size:13px;color:{GREY}">{e(_goal_line(d))}</p>
<h2 style="font-size:16px;margin:22px 0 4px">Top new leads</h2>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{body}</table>{button}
<p style="color:{GREY};font-size:12px;margin:22px 0 0">Last backup: {e(d["last_backup"] or "none yet")}.
Sent by your Seamwise Lead Engine. Turn it off with DIGEST_ENABLED=0.</p>
</td></tr></table></td></tr></table></body></html>"""


def build_message(d: dict, to: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject(d)
    msg["From"] = config.DIGEST_FROM or config.SMTP_USER
    msg["To"] = to
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="seamwise-leads")
    msg.set_content(render_text(d))
    msg.add_alternative(render_html(d), subtype="html")
    return msg


def send(msg: EmailMessage) -> None:
    ctx = ssl.create_default_context()
    if config.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(config.SMTP_HOST, 465, context=ctx, timeout=30) as s:
            s.login(config.SMTP_USER, config.SMTP_PASSWORD)
            s.send_message(msg)
    else:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=30) as s:
            s.starttls(context=ctx)  # never send the password unencrypted
            s.login(config.SMTP_USER, config.SMTP_PASSWORD)
            s.send_message(msg)


def configured() -> str | None:
    """Returns what is missing, or None if email is ready."""
    missing = [n for n in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "DIGEST_TO") if not getattr(config, n)]
    return ", ".join(missing) if missing else None


def run(conn=None, test: bool = False) -> dict:
    """Send the digest. test=True sends it without moving the 'since' marker."""
    own = conn is None
    conn = conn or db.connect()
    try:
        db.init(conn)
        if not config.DIGEST_ENABLED and not test:
            return {"sent": False, "reason": "DIGEST_ENABLED=0"}
        missing = configured()
        if missing:
            return {"sent": False, "reason": f"Email settings missing: {missing}"}
        d = gather(conn)
        send(build_message(d, config.DIGEST_TO))
        if not test:
            _set_meta(conn, "last_digest_event_id", str(d["max_event"]))
            _set_meta(conn, "last_digest_at", db.now())
        db.audit(conn, "system", "digest_sent" if not test else "digest_test",
                 f"{len(d['leads'])} leads, {d['new_total']} new")
        return {"sent": True, "leads": len(d["leads"]), "new": d["new_total"]}
    finally:
        if own:
            conn.close()
