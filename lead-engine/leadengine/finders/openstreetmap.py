"""OpenStreetMap via the free Overpass API. No key, no cost.

Coverage in South Africa is patchier than Google's and there are no ratings,
but it often lists firms Google misses, and its website/email tags are useful."""
import httpx

# Public Overpass servers, tried in order: the main one is often busy (502/504/429).
URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
BUSY = {429, 502, 503, 504}


def build_query(lat: float, lng: float, radius_km: int, tags: list[str]) -> str:
    radius = radius_km * 1000
    parts = "".join(f"nwr[{t}][\"name\"](around:{radius},{lat},{lng});" for t in tags)
    return f"[out:json][timeout:90];({parts});out center tags;"


def parse(data: dict, town: tuple, category_key: str, sector: str) -> list[dict]:
    name, province, *_ = town
    out = []
    for el in data.get("elements", []):
        t = el.get("tags", {})
        company = (t.get("name") or "").strip()
        if not company:
            continue
        address = " ".join(filter(None, [
            t.get("addr:housenumber"), t.get("addr:street"), t.get("addr:suburb"), t.get("addr:city"),
        ])) or None
        out.append({
            "source": "openstreetmap",
            "source_id": f"{el.get('type')}/{el.get('id')}",
            "company": company,
            "sector": sector,
            "category": category_key,
            "town": name,
            "province": province,
            "address": address,
            "phone": t.get("phone") or t.get("contact:phone"),
            "website": t.get("website") or t.get("contact:website") or t.get("url"),
            "email": t.get("email") or t.get("contact:email"),
            "rating": None,
            "review_count": None,
        })
    return out


def search(town: tuple, category_key: str, tags: list[str], sector: str, client: httpx.Client) -> list[dict]:
    _, _, lat, lng, radius_km = town
    query = {"data": build_query(lat, lng, radius_km, tags)}
    last_error = None
    for url in URLS:
        try:
            r = client.post(url, data=query, timeout=120)
        except (httpx.TimeoutException, httpx.TransportError) as e:
            last_error = e
            continue
        if r.status_code in BUSY:  # busy: try the next server
            last_error = httpx.HTTPStatusError(f"{r.status_code} from {url}", request=r.request, response=r)
            continue
        r.raise_for_status()
        return parse(r.json(), town, category_key, sector)
    raise last_error
