"""Law Society of South Africa public membership list.

One page, a table grouped by province: first name | surname | town | firm.
It gives a named attorney for each firm, which Google does not. The LSSA's
robots.txt allows automated access; we still check it before every fetch.

Not used: the Legal Practice Council's lists. Its robots.txt disallows
/list-of-legal-firm/ and /members-of-the-public/list-of-legal-practitioners/,
and its attorneys' roll refuses automated requests."""
import re
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .. import config
from ..targets import CATEGORIES, TOWNS

URL = "https://www.lssa.org.za/law-society-of-south-africa-membership-list/"
ROBOTS = "https://www.lssa.org.za/robots.txt"
PROVINCES = {t[1] for t in TOWNS}


class RobotsDisallowed(Exception):
    pass


def _tidy_name(first: str, last: str) -> str:
    def fix(part):
        # "AC" and "M.W." stay as initials; "van der merwe" -> "Van Der Merwe" is fine for outreach
        return part if re.fullmatch(r"[A-Z.]{1,4}", part) else part.title()
    return " ".join(fix(p) for p in f"{first} {last}".split())


def match_town(raw: str) -> str:
    """Map "Menlyn, Pretoria" to our town "Pretoria" so duplicates from Google merge."""
    lowered = raw.lower()
    for name, *_ in sorted(TOWNS, key=lambda t: -len(t[0])):
        if name.lower().split(" (")[0] in lowered:
            return name
    return raw.split(",")[-1].strip()


def parse(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table")
    if not table:
        return []
    sector = CATEGORIES["attorneys"][0]
    province, out = None, []
    for row in table.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
        if len(cells) == 1 and cells[0] in PROVINCES:
            province = cells[0]
            continue
        if len(cells) != 4 or not cells[3]:
            continue
        first, last, town, firm = cells
        out.append({
            "source": "lssa",
            "source_id": None,
            "company": firm,
            "sector": sector,
            "category": "attorneys",
            "town": match_town(town) if town else None,
            "province": province,
            "address": town or None,
            "contact_name": _tidy_name(first, last) if (first or last) else None,
            "contact_role": "Attorney (LSSA member)",
            "rating": None,
            "review_count": None,
        })
    return out


def search(client: httpx.Client) -> list[dict]:
    r = client.get(ROBOTS, timeout=30)
    if r.status_code < 400:
        rp = RobotFileParser()
        rp.parse(r.text.splitlines())
        if not rp.can_fetch(config.USER_AGENT, URL):
            raise RobotsDisallowed(URL)
    r = client.get(URL, timeout=60, follow_redirects=True)
    r.raise_for_status()
    return parse(r.text)
