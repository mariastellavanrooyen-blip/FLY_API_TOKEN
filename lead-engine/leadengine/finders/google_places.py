"""Google Places API (New) text search: name, rating, review count, website, phone.

Each call returns up to 20 firms. Calls are counted in the database and stop at
GOOGLE_DAILY_CALL_LIMIT so usage stays inside Google's free monthly allowance."""
import httpx

from .. import config, db

URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.rating",
    "places.userRatingCount", "places.websiteUri", "places.nationalPhoneNumber",
    "places.businessStatus", "nextPageToken",
])
MAX_PAGES = 2


class DailyLimitReached(Exception):
    pass


def enabled() -> bool:
    return bool(config.GOOGLE_PLACES_API_KEY)


def search(conn, town: tuple, category_key: str, phrase: str, sector: str, client: httpx.Client) -> list[dict]:
    name, province, lat, lng, radius_km = town
    body = {
        "textQuery": f"{phrase} in {name}, South Africa",
        "regionCode": "ZA",
        "languageCode": "en",
        "pageSize": 20,
        "locationBias": {"circle": {"center": {"latitude": lat, "longitude": lng},
                                    "radius": min(radius_km * 1000, 50000)}},
    }
    headers = {"X-Goog-Api-Key": config.GOOGLE_PLACES_API_KEY, "X-Goog-FieldMask": FIELDS}
    results = []
    for _ in range(MAX_PAGES):
        if db.api_calls_today(conn, "google_places") >= config.GOOGLE_DAILY_CALL_LIMIT:
            raise DailyLimitReached()
        db.bump_api_usage(conn, "google_places")
        r = client.post(URL, json=body, headers=headers, timeout=30)
        r.raise_for_status()
        data = r.json()
        for p in data.get("places", []):
            if p.get("businessStatus") not in (None, "OPERATIONAL"):
                continue
            results.append({
                "source": "google_places",
                "source_id": p.get("id"),
                "company": (p.get("displayName") or {}).get("text", "").strip(),
                "sector": sector,
                "category": category_key,
                "town": name,
                "province": province,
                "address": p.get("formattedAddress"),
                "phone": p.get("nationalPhoneNumber"),
                "website": p.get("websiteUri"),
                "rating": p.get("rating"),
                "review_count": p.get("userRatingCount", 0),
            })
        token = data.get("nextPageToken")
        if not token:
            break
        body["pageToken"] = token
    return [r for r in results if r["company"]]
