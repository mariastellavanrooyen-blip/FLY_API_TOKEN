"""ICP score (0-100) with plain-English reasons.

Rules agreed with Seamwise:
  - no website at all              highest weight
  - Google rating under 4.0
  - outdated or broken website
  - small to medium firms only     large national firms and chains are excluded
"""
import json
import re

from .targets import LARGE_FIRM_MARKERS

LARGE_REVIEW_COUNT = 400        # this many Google reviews usually means a big operation
CHAIN_TOWN_COUNT = 4            # same name found in this many towns = chain/franchise


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", name.lower().replace("&", " "))


def is_large_brand(name: str) -> bool:
    """True if a run of consecutive words in the name spells a known large firm."""
    words = _words(name)
    markers = set(LARGE_FIRM_MARKERS)
    for i in range(len(words)):
        joined = ""
        for w in words[i:i + 4]:
            joined += w
            if joined in markers:
                return True
    return False


def size_band(name: str, review_count: int | None, towns_with_same_name: int) -> str:
    if is_large_brand(name) or towns_with_same_name >= CHAIN_TOWN_COUNT:
        return "large"
    if review_count is None:
        return "unknown"
    if review_count >= LARGE_REVIEW_COUNT:
        return "large"
    if review_count >= 120:
        return "medium"
    return "small"


def score(lead: dict, checks: dict | None, size: str,
          recent_events: list[tuple[str, str]] = ()) -> tuple[int, list[str], bool]:
    """Returns (score, reasons, excluded). recent_events: (kind, detail) from the last 60 days."""
    if size == "large":
        return 0, ["Large firm or chain: outside the small-to-medium ICP"], True

    pts, reasons = 10, []  # base: in a target sector
    website = lead.get("website")

    sources = lead.get("sources") or []
    if isinstance(sources, str):
        sources = json.loads(sources)
    if not website and ("google_places" in sources or "manual_no_website" in sources):
        # Google has the firm with no website, or Maria checked by hand and found none.
        pts += 40
        reasons.append("No website")
    elif not website and lead.get("web_searched_at"):
        # The engine searched the web for the firm by name and town and found no site of its own.
        pts += 30
        reasons.append("No website found online")
    elif not website:
        # Registers and OpenStreetMap often just don't record websites, so this is
        # weaker evidence until Google confirms it.
        pts += 15
        reasons.append("No website listed (not yet confirmed on Google)")
    elif checks:
        if not checks.get("reachable"):
            pts += 35
            reasons.append(f"Website broken or down ({checks.get('error') or 'no response'})")
        else:
            outdated = []
            if not checks.get("https"):
                pts += 10
                outdated.append("no HTTPS")
            if checks.get("mobile_friendly") is False:
                pts += 8
                outdated.append("not mobile-friendly")
            if checks.get("stale_copyright"):
                pts += 7
                outdated.append(f"copyright {checks.get('copyright_year')}")
            if not checks.get("has_form") and not checks.get("has_booking"):
                pts += 5
                outdated.append("no contact form or online booking")
            if outdated:
                reasons.append("Outdated website: " + ", ".join(outdated))

    rating, reviews = lead.get("rating"), lead.get("review_count")
    if rating is not None and reviews:
        if rating < 3.5:
            pts += 30
            reasons.append(f"Low rating: {rating:.1f} from {reviews} reviews")
        elif rating < 4.0:
            pts += 22
            reasons.append(f"Below-4 rating: {rating:.1f} from {reviews} reviews")
    if reviews is not None and reviews < 5:
        pts += 5
        reasons.append("Barely any online reviews")

    if size in ("small", "medium"):
        pts += 5
        reasons.append(f"{size.capitalize()} firm")
    kinds = dict(recent_events)
    if "rating_drop" in kinds:
        pts += 5
        reasons.append(f"Rating dropped recently ({kinds['rating_drop']})")
    if "website_down" in kinds and checks and not checks.get("reachable"):
        reasons.append("Website went down since the last check")

    # Leads you can actually reach rank higher.
    if lead.get("email"):
        pts += 6
    if lead.get("phone"):
        pts += 2
    if lead.get("contact_name"):
        pts += 4
    if not lead.get("email") and not lead.get("phone"):
        pts -= 10
        reasons.append("No contact details found yet")

    return max(0, min(pts, 100)), reasons, False


def towns_with_name(conn, normalised: str) -> int:
    row = conn.execute(
        "SELECT COUNT(DISTINCT town) AS n FROM leads WHERE substr(dedupe_key, 1, instr(dedupe_key, '|') - 1) = ?",
        (normalised,),
    ).fetchone()
    return row["n"] if row else 0


INACTIVE = ("excluded", "do_not_contact")


def rescore(conn, lead_id: int) -> None:
    from datetime import datetime, timedelta, timezone

    from . import config
    from .db import add_event, normalise_name, now

    lead = dict(conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone())
    checks = json.loads(lead["site_checks"]) if lead["site_checks"] else None
    size = size_band(lead["company"], lead["review_count"], towns_with_name(conn, normalise_name(lead["company"])))
    since = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat(timespec="seconds")
    events = [(r["kind"], r["detail"]) for r in conn.execute(
        "SELECT kind, detail FROM lead_events WHERE lead_id=? AND at >= ? "
        "AND kind IN ('rating_drop','website_down') ORDER BY id", (lead_id, since))]
    pts, reasons, excluded = score(lead, checks, size, events)
    status = lead["status"]
    if excluded and status == "new":
        status = "excluded"

    # Goal tracking: note the moment a lead reaches the qualifying score.
    qualified_at = lead["qualified_at"]
    qualifies = pts >= config.QUALIFIED_SCORE and status not in INACTIVE
    if qualifies and not qualified_at:
        before = conn.execute("SELECT 1 FROM lead_events WHERE lead_id=? AND kind IN ('qualified','requalified')",
                              (lead_id,)).fetchone()
        qualified_at = now()
        add_event(conn, lead_id, "requalified" if before else "qualified", "; ".join(reasons)[:500])
    elif not qualifies and qualified_at:
        qualified_at = None
    conn.execute(
        "UPDATE leads SET icp_score=?, reasons=?, size_band=?, status=?, qualified_at=?, updated_at=? WHERE id=?",
        (pts, json.dumps(reasons), size, status, qualified_at, now(), lead_id),
    )
    conn.commit()
