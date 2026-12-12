"""Visit a firm's own website: contact person, business email, and signs it is outdated.

Respects robots.txt, reads at most 3 pages per firm, and never connects to
private or internal network addresses (the URLs come from outside data)."""
import ipaddress
import re
import socket
import ssl
from datetime import date
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from . import config

MAX_BYTES = 1_500_000
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
GENERIC_LOCALPARTS = {
    "info", "admin", "office", "reception", "enquiries", "enquiry", "inquiries", "hello", "contact",
    "mail", "accounts", "practice", "frontdesk", "bookings", "appointments", "general", "support",
}
BAD_EMAIL_HINTS = ("example.", "sentry", "wixpress", "domain.com", ".png", ".jpg", ".gif", ".webp", "@2x")
ROLE_WORDS = r"(?:Director|Managing Partner|Senior Partner|Partner|Principal|Founder|Owner|Practice Manager|Office Manager|Managing Director|CEO|Attorney|Dentist|Physiotherapist|Psychologist|Optometrist|Financial Advis[eo]r|Financial Planner|Accountant)"
NAME = r"(?:(?:Dr|Adv|Mr|Mrs|Ms|Prof)\.?[ \t]+)?[A-Z][a-z'’-]+(?:[ \t]+(?:van|de|du|der|le|von)\b)?(?:[ \t]+[A-Z][a-z'’-]+){1,2}"
NAME_ROLE_RE = re.compile(rf"({NAME})\s*(?:[,\-–|:]|\n|\s)\s*(?:the\s+)?({ROLE_WORDS})")
ROLE_NAME_RE = re.compile(rf"({ROLE_WORDS})\s*[:\-–]\s*({NAME})")
BOOKING_HINTS = ("book an appointment", "book online", "book now", "make a booking", "calendly",
                 "appointment request", "schedule a consultation", "healthbridge", "bookem", "setmore")
SUBPAGE_HINTS = ("contact", "about", "team", "our-people", "people", "attorneys", "directors", "staff", "who-we-are")
STALE_COPYRIGHT_YEARS = 3


class BlockedAddress(Exception):
    pass


def _check_public(url: str) -> None:
    host = urlparse(url).hostname
    if not host:
        raise BlockedAddress(url)
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise httpx.ConnectError(f"DNS failed for {host}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise BlockedAddress(f"{host} resolves to non-public {ip}")


def _get(client: httpx.Client, url: str) -> httpx.Response:
    """GET with manual redirects, checking every hop is a public address."""
    for _ in range(5):
        if urlparse(url).scheme not in ("http", "https"):
            raise BlockedAddress(url)
        _check_public(url)
        with client.stream("GET", url, timeout=20, follow_redirects=False) as r:
            if r.is_redirect and "location" in r.headers:
                url = urljoin(url, r.headers["location"])
                continue
            body = b""
            for chunk in r.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    break
            # iter_bytes already decompressed the body, so drop the encoding headers.
            headers = {k: v for k, v in r.headers.items() if k.lower() not in ("content-encoding", "content-length")}
            return httpx.Response(r.status_code, headers=headers, content=body, request=r.request)
    raise httpx.TooManyRedirects("too many redirects")


def _robots_allows(client: httpx.Client, base: str) -> bool:
    try:
        r = _get(client, urljoin(base, "/robots.txt"))
        if r.status_code >= 400:
            return True
        rp = RobotFileParser()
        rp.parse(r.text.splitlines())
        return rp.can_fetch(config.USER_AGENT, base)
    except (httpx.HTTPError, BlockedAddress):
        return True


def _decode_cfemail(hexstr: str) -> str:
    key = int(hexstr[:2], 16)
    return "".join(chr(int(hexstr[i:i + 2], 16) ^ key) for i in range(2, len(hexstr), 2))


def extract_emails(soup: BeautifulSoup, text: str) -> set[str]:
    found = set()
    for a in soup.select('a[href^="mailto:"]'):
        found.add(a["href"][7:].split("?")[0].strip())
    for el in soup.select("[data-cfemail]"):
        try:
            found.add(_decode_cfemail(el["data-cfemail"]))
        except (ValueError, KeyError):
            pass
    found.update(EMAIL_RE.findall(text))
    clean = set()
    for e in found:
        e = e.strip().strip(".").lower()
        if EMAIL_RE.fullmatch(e) and not any(h in e for h in BAD_EMAIL_HINTS):
            clean.add(e)
    return clean


def extract_contacts(text: str) -> list[tuple[str, str]]:
    people = []
    for m in NAME_ROLE_RE.finditer(text):
        people.append((m.group(1).strip(), m.group(2).strip()))
    for m in ROLE_NAME_RE.finditer(text):
        people.append((m.group(2).strip(), m.group(1).strip()))
    seen, out = set(), []
    bad_starts = ("Our ", "The ", "Contact ", "About ", "Meet ", "Read ", "View ", "Call ", "Email ")
    for name, role in people:
        if name.startswith(bad_starts) or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append((name, role))
    return out


def classify_email(email: str) -> str:
    return "generic" if email.split("@")[0] in GENERIC_LOCALPARTS else "named"


def pick_email(emails: set[str], site_domain: str | None) -> tuple[str | None, str | None]:
    if not emails:
        return None, None

    def rank(e):
        on_domain = bool(site_domain) and e.endswith("@" + site_domain)
        return (0 if on_domain else 1, 0 if classify_email(e) == "generic" else 1, e)

    best = sorted(emails, key=rank)[0]
    return best, classify_email(best)


def analyse_page(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text("\n", strip=True)
    lower = html.lower()
    years = [int(y) for y in re.findall(r"(?:©|&copy;|copyright)\s*(?:\d{4}\s*[-–]\s*)?((?:19|20)\d{2})", lower)]
    return {
        "soup": soup,
        "text": text,
        "mobile_friendly": soup.find("meta", attrs={"name": re.compile("viewport", re.I)}) is not None,
        "has_form": any(f.find(["textarea", "input"]) for f in soup.find_all("form")),
        "has_booking": any(h in lower for h in BOOKING_HINTS),
        "copyright_year": max(years) if years else None,
        "title": (soup.title.string or "").strip()[:200] if soup.title and soup.title.string else None,
    }


def subpage_links(soup: BeautifulSoup, base: str) -> list[str]:
    host = urlparse(base).hostname
    links = []
    for a in soup.find_all("a", href=True):
        href = urljoin(base, a["href"]).split("#")[0]
        if urlparse(href).hostname != host:
            continue
        label = (a["href"] + " " + a.get_text(" ")).lower()
        if any(h in label for h in SUBPAGE_HINTS) and href not in links and href.rstrip("/") != base.rstrip("/"):
            links.append(href)
    links.sort(key=lambda u: 0 if "contact" in u.lower() else 1)
    return links[:2]


def check_website(url: str, client: httpx.Client) -> dict:
    """Returns a dict of checks plus best email and contact person."""
    result = {"url": url, "reachable": False, "https": False, "mobile_friendly": None, "has_form": None,
              "has_booking": None, "copyright_year": None, "stale_copyright": None, "robots_blocked": False,
              "error": None, "email": None, "email_type": None, "contact_name": None, "contact_role": None}
    if not re.match(r"^https?://", url, re.I):
        url = "http://" + url
    parsed = urlparse(url)
    https_url = parsed._replace(scheme="https").geturl()

    resp = None
    for candidate in (https_url, url):
        try:
            r = _get(client, candidate)
            if r.status_code < 400:
                resp = r
                break
            result["error"] = f"HTTP {r.status_code}"
        except BlockedAddress as e:
            result["error"] = f"blocked: {e}"
            return result
        except (httpx.HTTPError, ssl.SSLError) as e:
            result["error"] = type(e).__name__
    if resp is None:
        return result

    final_url = str(resp.request.url) if resp.request else url
    result.update(reachable=True, https=final_url.startswith("https://"), url=final_url, error=None)

    if not _robots_allows(client, final_url):
        result["robots_blocked"] = True
        return result

    page = analyse_page(resp.text)
    for key in ("mobile_friendly", "has_form", "has_booking", "copyright_year"):
        result[key] = page[key]
    emails = extract_emails(page["soup"], page["text"])
    contacts = extract_contacts(page["text"])

    for link in subpage_links(page["soup"], final_url):
        try:
            sub = _get(client, link)
        except (httpx.HTTPError, BlockedAddress, ssl.SSLError):
            continue
        if sub.status_code >= 400:
            continue
        sp = analyse_page(sub.text)
        emails |= extract_emails(sp["soup"], sp["text"])
        contacts += extract_contacts(sp["text"])
        result["has_form"] = result["has_form"] or sp["has_form"]
        result["has_booking"] = result["has_booking"] or sp["has_booking"]

    site_domain = (urlparse(final_url).hostname or "").removeprefix("www.")
    result["email"], result["email_type"] = pick_email(emails, site_domain)
    if contacts:
        result["contact_name"], result["contact_role"] = contacts[0]
    if result["copyright_year"]:
        result["stale_copyright"] = result["copyright_year"] <= date.today().year - STALE_COPYRIGHT_YEARS
    return result



# ---------- email deliverability ----------

FREE_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
             "icloud.com", "mweb.co.za", "telkomsa.net", "webmail.co.za", "vodamail.co.za", "iafrica.com"}
_domain_cache: dict[str, bool | None] = {}
_dns_trusted: bool | None = None


def _dns_works() -> bool:
    """Only trust 'no such domain' answers if DNS can see gmail.com's mail servers."""
    global _dns_trusted
    if _dns_trusted is None:
        import dns.resolver
        try:
            _dns_trusted = bool(dns.resolver.resolve("gmail.com", "MX", lifetime=5))
        except Exception:
            _dns_trusted = False
    return _dns_trusted


def email_domain_ok(email: str) -> bool | None:
    """True: the domain can receive mail. False: it definitely can't (no MX and no A record).
    None: couldn't tell, so the email is kept."""
    import dns.exception
    import dns.resolver

    domain = email.rsplit("@", 1)[-1].lower()
    if domain in FREE_MAIL:
        return True
    if domain in _domain_cache:
        return _domain_cache[domain]
    if not _dns_works():
        return None
    result: bool | None
    try:
        dns.resolver.resolve(domain, "MX", lifetime=5)
        result = True
    except dns.resolver.NXDOMAIN:
        result = False
    except dns.resolver.NoAnswer:
        try:  # no MX record: mail falls back to the domain's own address
            dns.resolver.resolve(domain, "A", lifetime=5)
            result = True
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            result = False
        except dns.exception.DNSException:
            result = None
    except dns.exception.DNSException:
        result = None
    _domain_cache[domain] = result
    return result
