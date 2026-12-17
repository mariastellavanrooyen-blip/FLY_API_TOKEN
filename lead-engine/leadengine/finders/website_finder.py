"""Find a firm's website (and phone) when the source didn't give one (free, no API key).

Most small South African firms use their name as a .co.za address:
"Botha Attorneys" -> bothaattorneys.co.za, botha.co.za, bothainc.co.za ...
We try a handful of such addresses and keep one only if the page itself names the firm
AND mentions its kind of work or its town, so unrelated sites, parked domains and
"for sale" pages are rejected. If no guess works, the firm's name and town are searched on
the web; directories and social media are skipped, and a phone number is taken from a result only
when that result names the firm. The normal website check then reads the site for
emails, phone numbers and the contact person."""
import re
import socket
import ssl
from urllib.parse import urlparse

import httpx

from .. import enrich
from . import web_search

STOP = {"attorneys", "attorney", "prokureurs", "prokureur", "incorporated", "inc", "and", "en", "associates",
        "the", "law", "legal", "firm", "practice", "dr", "drs", "dental", "clinic", "accountants", "accounting",
        "consulting", "cc", "pty", "ltd", "co", "of", "van", "der", "de", "du", "le", "chartered", "sa",
        "conveyancers", "partners", "group", "services", "medical", "centre", "center"}
SURNAME_PARTICLES = {"van", "der", "de", "du", "le"}
SECTOR_WORDS = {
    "law": ("attorney", "prokureur", "conveyanc", "law firm", "legal", "litigation", "advocate"),
    "health": ("dent", "doctor", "practice", "physio", "clinic", "health", "medical", "therap", "patient",
               "chiropract", "optometr", "dietitian", "audiolog", "podiatr", "psycholog"),
    "finance": ("account", "tax", "financial", "bookkeep", "insurance", "broker", "payroll", "audit", "wealth"),
}
SUFFIXES = {
    "law": ("", "attorneys", "inc", "law", "prokureurs"),
    "health": ("", "dental", "practice", "clinic", "physio"),
    "finance": ("", "accounting", "accountants", "tax", "financial"),
}
PARKED = ("domain is for sale", "buy this domain", "domain for sale", "parked free", "this domain has been",
          "coming soon", "under construction", "website is under", "default web site page", "index of /")
MAX_CANDIDATES = 8
MAX_SEARCH_SITES = 3  # firm-looking sites opened per web search
# Directories, social media and big platforms: a result here is never the firm's own website.
NOT_FIRM_SITES = (
    "property24.com", "privateproperty.co.za", "procompare.co.za", "destinali.com", "bark.com", "attorneys.co.za",
    "findanattorney.co.za", "southafricanlawyer.co.za", "golegal.co.za", "bizcommunity.com", "cylex.net.za",
    "zoominfo.com", "datanyze.com", "dnb.com", "prospeo.io", "d7leadfinder.com", "yellosa.co.za", "brabys.com",
    "snupit.co.za", "hellopeter.com", "lssa.org.za", "lpc.org.za", "gov.za", "justia.com", "findlaw.com",
    "legal500.com", "chambers.com", "bestlawyers.com", "iflr1000.com", "ipstars.com", "lexafrica.com", "mondaq.com",
    "linkedin.com", "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com", "tiktok.com",
    "google.com", "goo.gl", "wikipedia.org", "news24.com", "iol.co.za", "timeslive.co.za", "businesslive.co.za",
    "yelp.com", "tripadvisor.com", "pink-book.co.za", "quicket.co.za", "xero.com", "africa-business.com",
    "goodfirms.co", "populer.com", "neverbounce.com", "pages.dev", "onrender.com", "wixsite.com", "iafl.com",
    "endole.co.uk", "sra.org.uk", "psg.co.za", "bdo.co.za", "medpages.info", "healthbridge.co.za", "doctoralia.co.za",
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
NOT_EMAILS = ("noreply", "no-reply", "example.", "sentry", "wixpress", "@2x", ".png", ".jpg")
PHONE = re.compile(r"(?<![\d+])(?:\+27|0)[\s(-]*\d{2}[\s)-]*\d{3}[\s-]*\d{4}(?!\d)")


def group(sector: str | None) -> str:
    s = (sector or "").lower()
    if s.startswith("law"):
        return "law"
    if s.startswith("finance"):
        return "finance"
    return "health"


def core_words(company: str) -> list[str]:
    """Distinctive words of a firm's name, particles kept attached ('Van Dyk' -> 'vandyk')."""
    raw = re.findall(r"[a-z0-9]+", company.lower().replace("'", ""))
    words, i = [], 0
    while i < len(raw):
        w = raw[i]
        if w in SURNAME_PARTICLES and i + 1 < len(raw):  # van dyk -> vandyk, van der merwe -> vandermerwe
            j = i
            while j < len(raw) and raw[j] in SURNAME_PARTICLES:
                j += 1
            if j < len(raw):
                words.append("".join(raw[i:j + 1]))
                i = j + 1
                continue
        if w not in STOP and len(w) >= 2 and not w.isdigit():
            words.append(w)
        i += 1
    return words


def candidates(company: str, sector: str | None) -> list[str]:
    words = core_words(company)
    if not words:
        return []
    bases = ["".join(words)]
    if len(words) > 1 and len(words[0]) >= 4:
        bases.append(words[0])  # "Bellairs & Solomons" -> bellairs.co.za too
    if len(words) == 2:
        bases.append("-".join(words))
    hosts = []
    for base in bases:
        for suffix in SUFFIXES[group(sector)]:
            h = f"{base}{suffix}.co.za"
            if h not in hosts and len(base + suffix) <= 40:
                hosts.append(h)
    return hosts[:MAX_CANDIDATES]


def page_matches(text: str, company: str, town: str | None, sector: str | None) -> bool:
    t = re.sub(r"\s+", " ", text.lower())
    squashed = re.sub(r"[^a-z0-9]", "", t)
    if any(p in t for p in PARKED) or len(t) < 200:
        return False
    words = core_words(company)
    if not words:
        return False
    hits = sum(1 for w in words if w in squashed)
    name_ok = hits == len(words) if len(words) <= 2 else hits >= 2
    work_ok = any(w in t for w in SECTOR_WORDS[group(sector)])
    town_ok = bool(town) and town.lower() in t
    if len(words) == 1:  # one common word or surname ("Botha", "Van der Merwe"): needs both to be sure
        return name_ok and work_ok and town_ok
    return name_ok and (work_ok or town_ok)


def is_firm_site(host: str) -> bool:
    host = host.lower().removeprefix("www.")
    return not any(host == d or host.endswith("." + d) for d in NOT_FIRM_SITES)


def names_firm(text: str, company: str) -> bool:
    squashed = re.sub(r"[^a-z0-9]", "", text.lower())
    words = core_words(company)
    return bool(words) and all(w in squashed for w in words)


def normalise_phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("27"):
        digits = "0" + digits[2:]
    if len(digits) != 10 or not digits.startswith("0") or digits[1] == "0":
        return None
    return f"{digits[:3]} {digits[3:6]} {digits[6:]}"


def phone_from_results(results, lead: dict) -> str | None:
    """A phone number from a search result that clearly names this firm in this town (or its kind of work)."""
    town = (lead.get("town") or "").lower()
    for r in results:
        text = f"{r.title} {r.snippet}"
        low = text.lower()
        if not names_firm(text, lead["company"]):
            continue
        if not ((town and town in low) or any(w in low for w in SECTOR_WORDS[group(lead.get("sector"))])):
            continue
        for m in PHONE.finditer(r.snippet):
            phone = normalise_phone(m.group())
            if phone:
                return phone
    return None


def email_from_results(results, lead: dict) -> str | None:
    """An email address shown in a search result that clearly names this firm. Directories' own
    addresses are skipped; an address on the firm's own website domain is preferred."""
    site = (urlparse(lead.get("website") or "").hostname or "").lower().removeprefix("www.") or None
    found = set()
    for r in results:
        text = f"{r.title} {r.snippet}"
        if not names_firm(text, lead["company"]):
            continue
        for m in EMAIL.finditer(r.snippet):
            e = m.group().strip(".").lower()
            domain = e.rsplit("@", 1)[-1]
            if any(x in e for x in NOT_EMAILS) or not is_firm_site(domain):
                continue
            found.add(e)
    best, _ = enrich.pick_email(found, site)
    return best


def _verify(url: str, lead: dict, client: httpx.Client) -> str | None:
    """Opens url; returns the address it ended on if the page is this firm, else None."""
    try:
        r = enrich._get(client, url)
    except (httpx.HTTPError, enrich.BlockedAddress, ssl.SSLError, OSError):
        return None
    if r.status_code >= 400:
        return None
    page = enrich.analyse_page(r.text)
    text = f"{page.get('title') or ''} {page['text']}"
    if page_matches(text, lead["company"], lead.get("town"), lead.get("sector")):
        return str(r.request.url) if r.request else url
    return None


def search_query(lead: dict, attempt: int = 0) -> str:
    """attempt 0 is the first search for a firm; later attempts circle back for a missing email
    with different wording, since search results (and their snippets) change with the words used."""
    town = lead.get("town") or ""
    if not town or town == "All of South Africa":
        town = "South Africa"
    site = (urlparse(lead.get("website") or "").hostname or "").removeprefix("www.")
    if attempt == 0:
        return f'"{lead["company"]}" {town}'
    if site and attempt == 1:
        return f'"{site}" email'
    if attempt == 1:
        return f'"{lead["company"]}" {town} email'
    return f'"{lead["company"]}" contact details email address'


def find_details(lead: dict, client: httpx.Client, attempt: int = 0) -> dict:
    """{"website", "phone", "email", "searched"}. The first attempt guesses the address, then searches
    the web; later attempts (circling back for a missing email) only search, with other wording.
    "searched" is False when no web search could run (daily allowance used up or paused)."""
    out = {"website": None, "phone": None, "email": None, "searched": False}
    if attempt == 0 and not lead.get("website"):
        out["website"] = guess(lead, client)
        if out["website"]:
            out["searched"] = True
            return out
    if not web_search.enabled():
        out["searched"] = attempt == 0
        return out
    results = web_search.search(search_query(lead, attempt), client)
    if results is None:
        return out
    out["searched"] = True
    if not lead.get("website"):
        tried = []
        for res in results:
            host = (urlparse(res.url).hostname or "").lower()
            if not host or not is_firm_site(host) or host in tried:
                continue
            tried.append(host)
            if len(tried) > MAX_SEARCH_SITES:
                break
            root = f"{urlparse(res.url).scheme}://{host}"
            for url in dict.fromkeys((res.url, root)):
                final = _verify(url, lead, client)
                if final:
                    u = urlparse(final)
                    out["website"] = f"{u.scheme}://{u.hostname}"
                    break
            if out["website"]:
                break
    out["phone"] = phone_from_results(results, lead)
    out["email"] = email_from_results(results, dict(lead, website=lead.get("website") or out["website"]))
    return out


def guess(lead: dict, client: httpx.Client) -> str | None:
    """Tries likely .co.za addresses made from the firm's name."""
    for host in candidates(lead["company"], lead.get("sector")):
        try:
            socket.getaddrinfo(host, 443)
        except (socket.gaierror, UnicodeError):
            continue  # no such address: most guesses end here, quickly
        for url in (f"https://{host}", f"http://{host}"):
            try:
                r = enrich._get(client, url)
            except (httpx.HTTPError, enrich.BlockedAddress, ssl.SSLError, OSError):
                continue
            if r.status_code >= 400:
                break
            page = enrich.analyse_page(r.text)
            text = f"{page.get('title') or ''} {page['text']}"
            if page_matches(text, lead["company"], lead.get("town"), lead.get("sector")):
                return str(r.request.url) if r.request else url
            break  # the site answered but isn't this firm: try the next address
    return None


def find(lead: dict, client: httpx.Client) -> str | None:
    """Returns the firm's website URL, or None."""
    return find_details(lead, client)["website"]
