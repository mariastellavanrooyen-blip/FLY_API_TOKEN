"""Search the web for a firm, free and without an API key.

Uses DuckDuckGo's plain HTML results page by default. If BRAVE_SEARCH_KEY is set, the Brave
Search API is used instead (it has a small free allowance). Searches are spaced out
(WEB_SEARCH_GAP seconds, plus a random extra of up to half that) and capped per day
(WEB_SEARCH_PER_DAY) so the engine stays a polite, light user. If the search site starts refusing,
the engine pauses web searching: 1 hour, then 2, 4 and at most 6 hours if refusals continue. A search
that works resets the pause back to 1 hour."""
import logging
import random
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup

from .. import config

log = logging.getLogger("leadengine.web_search")
DDG_URL = "https://html.duckduckgo.com/html/"
BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
PAUSE_AFTER_REFUSAL = 3600
MAX_PAUSE = 6 * 3600

_lock = threading.Lock()
_state = {"last": 0.0, "day": None, "count": 0, "paused_until": 0.0, "strikes": 0}


@dataclass
class Result:
    url: str
    title: str
    snippet: str


def enabled() -> bool:
    return config.USE_WEB_SEARCH


def available() -> bool:
    """False when today's allowance is used up or the search site asked us to slow down."""
    if not enabled():
        return False
    today = datetime.now(timezone.utc).date().isoformat()
    with _lock:
        if _state["day"] != today:
            _state["day"], _state["count"] = today, 0
        return _state["count"] < config.WEB_SEARCH_PER_DAY and time.time() >= _state["paused_until"]


def _wait_turn() -> bool:
    """Spaces searches out across all threads. Returns False if no search may run now."""
    if not available():
        return False
    with _lock:
        spacing = config.WEB_SEARCH_GAP * random.uniform(1.0, 1.5)
        gap = spacing - (time.time() - _state["last"])
        if gap > 0:
            time.sleep(gap)
        _state["last"] = time.time()
        _state["count"] += 1
    return True


def _pause(reason: str) -> None:
    with _lock:
        if time.time() < _state["paused_until"]:
            return  # another search already started this pause
        seconds = min(PAUSE_AFTER_REFUSAL * 2 ** _state["strikes"], MAX_PAUSE)
        _state["strikes"] += 1
        _state["paused_until"] = time.time() + seconds
    hours = seconds / 3600
    log.warning("web search paused for %s: %s", "an hour" if hours == 1 else f"{hours:g} hours", reason)


def _worked() -> None:
    with _lock:
        _state["strikes"] = 0


def _ddg_link(href: str) -> str | None:
    if not href:
        return None
    if href.startswith("//"):
        href = "https:" + href
    u = urlparse(href)
    if u.netloc.endswith("duckduckgo.com") and u.path.startswith("/l/"):
        target = parse_qs(u.query).get("uddg", [None])[0]
        return unquote(target) if target else None
    if u.netloc.endswith("duckduckgo.com"):
        return None  # ads and internal links
    return href if u.scheme in ("http", "https") else None


def parse_ddg(html: str) -> list[Result]:
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for block in soup.select(".result"):
        if "result--ad" in (block.get("class") or []):
            continue
        a = block.select_one("a.result__a")
        url = _ddg_link(a.get("href")) if a else None
        if not url:
            continue
        snip = block.select_one(".result__snippet")
        out.append(Result(url, a.get_text(" ", strip=True), snip.get_text(" ", strip=True) if snip else ""))
    return out


def _ddg(query: str, client: httpx.Client) -> list[Result] | None:
    r = client.post(DDG_URL, data={"q": query, "kl": "za-en"}, timeout=20,
                    headers={"User-Agent": config.WEB_SEARCH_USER_AGENT})
    if r.status_code in (202, 403, 429) or "anomaly-modal" in r.text:
        _pause(f"DuckDuckGo answered {r.status_code}")
        return None
    r.raise_for_status()
    return parse_ddg(r.text)


def _brave(query: str, client: httpx.Client) -> list[Result] | None:
    r = client.get(BRAVE_URL, params={"q": query, "country": "ZA", "count": 10}, timeout=20,
                   headers={"X-Subscription-Token": config.BRAVE_SEARCH_KEY, "Accept": "application/json"})
    if r.status_code in (402, 403, 429):
        _pause(f"Brave Search answered {r.status_code}")
        return None
    r.raise_for_status()
    return [Result(x.get("url", ""), x.get("title", ""), BeautifulSoup(x.get("description", ""), "html.parser").get_text(" "))
            for x in r.json().get("web", {}).get("results", []) if x.get("url")]


def search(query: str, client: httpx.Client) -> list[Result] | None:
    """Results for the query, or None if no search ran (limit reached, paused, or an error)."""
    if not _wait_turn():
        return None
    try:
        results = _brave(query, client) if config.BRAVE_SEARCH_KEY else _ddg(query, client)
    except (httpx.HTTPError, ValueError) as e:
        log.warning("web search failed for %r: %s", query, e)
        return None
    if results is not None:
        _worked()
    return results
