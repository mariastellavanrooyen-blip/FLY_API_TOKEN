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


def score(lead: dict, checks: dict | None, size: str) -> tuple[int, list[str], bool]:
    """Returns (score, reasons, excluded)."""
    if size == "large":
        return 0, ["Large firm or chain: outside the small-to-medium ICP"], True

    pts, reasons = 10, []  # base: in a target sector
    website = lead.get("website")

    sources = lead.get("sources") or []
    if isinstance(sources, str):
        sources = json.loads(sources)
    if not website and "google_places" in sources:
        pts += 40
        reasons.append("No website")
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
    if lead.get("email"):
        pts += 3
    if lead.get("contact_name"):
        pts += 2

    return min(pts, 100), reasons, False


def towns_with_name(conn, normalised: str) -> int:
    row = conn.execute(
        "SELECT COUNT(DISTINCT town) AS n FROM leads WHERE substr(dedupe_key, 1, instr(dedupe_key, '|') - 1) = ?",
        (normalised,),
    ).fetchone()
    return row["n"] if row else 0


def rescore(conn, lead_id: int) -> None:
    from .db import normalise_name, now

    lead = dict(conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone())
    checks = json.loads(lead["site_checks"]) if lead["site_checks"] else None
    size = size_band(lead["company"], lead["review_count"], towns_with_name(conn, normalise_name(lead["company"])))
    pts, reasons, excluded = score(lead, checks, size)
    status = lead["status"]
    if excluded and status == "new":
        status = "excluded"
    conn.execute(
        "UPDATE leads SET icp_score=?, reasons=?, size_band=?, status=?, updated_at=? WHERE id=?",
        (pts, json.dumps(reasons), size, status, now(), lead_id),
    )
    conn.commit()
