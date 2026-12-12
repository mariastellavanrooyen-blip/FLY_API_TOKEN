"""Cold email drafts, one per lead, written from what the engine found about it.

House rules (Seamwise brand voice + email-humanizer):
  - one specific problem per email, named plainly, then the fix, then one ask
  - no em dashes, no "hope you're well", no buzzwords (leverage, streamline, seamless...)
  - peer to peer, never a pitch; short, lumpy paragraphs; one-line sign-off
  - a plain opt-out line (POPIA: a cold approach should be a single, easy-to-decline ask)

Openings rotate by lead so a batch of fifty doesn't read like fifty copies."""
import json
import re
from urllib.parse import urlparse

from . import config

ANGLES = ("website_down", "no_website", "rating_drop", "low_rating", "outdated", "general")

SECTOR_WORDS = {
    # sector label prefix -> (plural for "looking at ... in Town", the workload that clogs them)
    "Law firm": ("law firms", "new matters, consultation requests and follow-ups"),
    "Private practice: medical": ("medical practices", "bookings, reminders and patient follow-ups"),
    "Private practice: dental": ("dental practices", "bookings, recalls and patient reminders"),
    "Private practice: allied health": ("practices", "bookings, reminders and patient follow-ups"),
    "Finance: accounting & tax": ("accounting firms", "client onboarding, document requests and SARS deadlines"),
    "Finance: financial advisers": ("financial advisers", "client onboarding, FICA documents and review meetings"),
    "Finance: insurance brokers": ("insurance brokers", "quotes, renewals and claims follow-ups"),
}
TITLES = ("Dr", "Adv", "Prof", "Mr", "Mrs", "Ms")


def _sector(lead) -> tuple[str, str]:
    return SECTOR_WORDS.get(lead.get("sector") or "", ("firms", "enquiries, bookings and follow-ups"))


def greeting_name(contact: str | None) -> str | None:
    """'Thabo Mokoena' -> 'Thabo'; 'Dr Anika Botha' -> 'Dr Botha'; 'Adv Johan van der Merwe' -> 'Adv van der Merwe'."""
    if not contact:
        return None
    parts = contact.replace(".", " ").split()
    if not parts:
        return None
    if parts[0].rstrip(".") in TITLES and len(parts) >= 2:
        rest = parts[1:]
        # surname = last word plus any lowercase particles before it (van, der, de, du, le)
        i = len(rest) - 1
        while i > 0 and rest[i - 1].lower() in ("van", "der", "de", "du", "le", "von"):
            i -= 1
        surname = " ".join(rest[i:]) if len(rest) > 1 else rest[0]
        return f"{parts[0].rstrip('.')} {surname}"
    first = parts[0]
    if re.fullmatch(r"[A-Z]{1,3}", first):  # initials only ("AC", "M W"): too stiff to use as a first name
        return None
    return first


def domain(url: str | None) -> str | None:
    if not url:
        return None
    host = urlparse(url if "://" in url else "http://" + url).hostname or ""
    return host.removeprefix("www.") or None


def pick_angle(lead: dict) -> str:
    checks = lead.get("site_checks") or {}
    if isinstance(checks, str):
        checks = json.loads(checks or "null") or {}
    reasons = " ".join(lead.get("reasons") or [])
    if lead.get("website") and checks and checks.get("reachable") is False:
        return "website_down"
    if "No website" in reasons and "not yet confirmed" not in reasons:
        return "no_website"
    if "Rating dropped" in reasons:
        return "rating_drop"
    if lead.get("rating") is not None and lead.get("review_count") and lead["rating"] < 4.0:
        return "low_rating"
    if "Outdated website" in reasons:
        return "outdated"
    return "general"


def _site_issues(checks: dict) -> list[str]:
    """Most concrete first; the email names at most three."""
    issues = []
    if checks.get("mobile_friendly") is False:
        issues.append("doesn't display properly on a phone")
    if checks.get("stale_copyright") and checks.get("copyright_year"):
        issues.append(f"still says © {checks['copyright_year']} at the bottom")
    if checks.get("reachable") and not checks.get("has_form") and not checks.get("has_booking"):
        issues.append("has no way to send an enquiry or book online")
    if checks.get("reachable") and not checks.get("https"):
        issues.append("shows as \"not secure\" in most browsers")
    return issues


def possessive(name: str) -> str:
    return name + ("'" if name.endswith("s") else "'s")


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def draft(lead: dict) -> dict:
    """Returns {"to", "subject", "body", "angle"} for one lead."""
    company = lead["company"]
    town = lead.get("town") or "your area"
    plural, workload = _sector(lead)
    checks = lead.get("site_checks") or {}
    if isinstance(checks, str):
        checks = json.loads(checks or "null") or {}
    angle = pick_angle(lead)
    site = domain(lead.get("website"))
    rating, reviews = lead.get("rating"), lead.get("review_count")
    v = (lead.get("id") or 0) % 2  # rotate openings so a batch doesn't read identically
    name = greeting_name(lead.get("contact_name"))
    hello = f"Hi {name}," if name else f"Hi {company} team,"

    if angle == "website_down":
        subject = f"{site or company}: the website isn't loading"
        opening = (f"I tried to open {site} this week and it isn't loading, so anyone who searches for "
                   f"{company} right now hits a dead end. You may already know; if not, it's worth a look today.")
        fix = (f"When it's back, it should do more than sit there. Seamwise rebuilds sites like this so they work "
               f"on every phone, and connects the enquiry form to your inbox and calendar, so {workload} "
               f"stop depending on someone remembering to check.")
    elif angle == "no_website":
        subject = f"{company} on Google"
        listing = f"a Google listing with {reviews} reviews" if reviews else "a Google listing"
        opening = (f"I came across {company} while looking at {plural} in {town}. There's {listing}, "
                   f"but no website behind it, so anyone who wants to know more before calling has nowhere to go."
                   if v == 0 else
                   f"{company} came up when I searched for {plural} in {town}. You have {listing}, "
                   f"but no website, which means the people comparing you with the firm down the road only see "
                   f"half the picture.")
        fix = (f"Seamwise builds the piece that's missing: a simple, fast site connected to how you already work, "
               f"so an enquiry lands in your inbox or WhatsApp, gets answered the same day, and turns into a "
               f"booked appointment without anyone retyping it.")
    elif angle in ("rating_drop", "low_rating"):
        subject = f"{possessive(company)} Google rating"
        if angle == "rating_drop":
            opening = (f"I noticed {company}'s Google rating has dipped recently, and it now sits at "
                       f"{rating:.1f} stars from {reviews} reviews.")
        else:
            opening = (f"I was looking at {plural} in {town} and noticed {company} sits at {rating:.1f} stars "
                       f"on Google, from {reviews} reviews." if v == 0 else
                       f"While researching {plural} in {town}, I saw {company} is rated {rating:.1f} on Google "
                       f"across {reviews} reviews.")
        fix = (f"With firms like yours the complaints are rarely about the work itself; they're about calls not "
               f"returned, bookings that slipped, or waiting days for an answer. That's an admin problem, and it's "
               f"fixable. Seamwise connects the tools you already use and automates {workload}, so nobody waits "
               f"on a reply and happy clients are asked for a review at the right moment.")
    elif angle == "outdated":
        issues = _site_issues(checks) or ["could be working a lot harder for you"]
        subject = f"Enquiries from {site}" if site else f"{possessive(company)} website"
        opening = (f"I had a look at {site or 'your website'} while researching {plural} in {town}. "
                   f"It {_join(issues[:3])}. Most people check a firm on their phone before they call, "
                   f"so that's where enquiries quietly go elsewhere.")
        fix = (f"Seamwise fixes this properly: a site that works on every device, with enquiries and bookings "
               f"going straight into your calendar and inbox, and {workload} handled automatically.")
    else:
        subject = f"Admin at {company}"
        where = "on the Law Society's member list" if "lssa" in (lead.get("sources") or []) else "online"
        opening = f"I came across {company} {where} while looking at {plural} in {town}."
        fix = (f"Most {plural} we speak to lose hours every week to {workload}, typed into three different "
               f"systems by hand. Seamwise connects the tools you already run on and automates that busywork, "
               f"so your team's time goes to clients rather than admin.")

    ask = ("We run a free systems check that shows exactly where enquiries and time are slipping through. "
           + ("This is worth a proper conversation; would a short call next week suit you?" if v == 0 else
              "Let's find time to walk through this properly. Would a short call next week work for you?"))

    sender = config.OUTREACH_SENDER_NAME or "The Seamwise team"
    lines = [sender]
    if config.OUTREACH_SENDER_TITLE:
        lines.append(config.OUTREACH_SENDER_TITLE)
    lines += [x for x in (config.OUTREACH_SENDER_PHONE, config.OUTREACH_WEBSITE) if x]

    body = "\n\n".join([
        hello, opening, fix, ask,
        "Kind regards,\n" + "\n".join(lines),
        "P.S. If this isn't relevant to you, reply \"no thanks\" and I won't contact you again.",
    ])
    return {"to": lead.get("email"), "subject": subject, "body": body, "angle": angle}
