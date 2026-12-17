"""Birthplace geocoding + time-zone lookup.

Online: OpenStreetMap Nominatim (configurable URL), throttled to 1 req/s and
cached in memory. Offline fallback: the built-in gazetteer. The IANA time zone
for any coordinate is resolved offline with timezonefinder; historical offsets
then come from the IANA database at calculation time.
"""

from __future__ import annotations

import threading
import time
from functools import lru_cache

import httpx
from timezonefinder import TimezoneFinder

from ..config import Settings
from . import gazetteer

_tf = TimezoneFinder()
_throttle_lock = threading.Lock()
_last_call = [0.0]
_cache: dict[str, list[dict]] = {}


@lru_cache(maxsize=4096)
def timezone_at(lat: float, lon: float) -> str | None:
    return _tf.timezone_at(lat=lat, lng=lon) or _tf.certain_timezone_at(lat=lat, lng=lon)


def _nominatim(query: str, settings: Settings) -> list[dict]:
    key = query.strip().lower()
    if key in _cache:
        return _cache[key]
    with _throttle_lock:
        wait = 1.0 - (time.monotonic() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.monotonic()
        resp = httpx.get(
            settings.geocoder_url,
            params={"q": query, "format": "jsonv2", "addressdetails": 1, "limit": 8},
            headers={"User-Agent": settings.geocoder_user_agent or "AstroVedaAI/0.1"},
            timeout=6,
        )
    resp.raise_for_status()
    results = []
    for r in resp.json():
        lat, lon = float(r["lat"]), float(r["lon"])
        addr = r.get("address", {})
        name = r.get("name") or addr.get("city") or addr.get("town") or addr.get("village") or query
        results.append({
            "name": name,
            "state": addr.get("state", ""),
            "country": addr.get("country", ""),
            "latitude": round(lat, 5),
            "longitude": round(lon, 5),
            "timezone": timezone_at(lat, lon),
            "display_name": r.get("display_name", name),
            "source": "nominatim",
        })
    _cache[key] = results
    return results


def geocode(query: str, settings: Settings) -> dict:
    query = query.strip()[:200]
    if len(query) < 2:
        return {"results": [], "source": "none"}
    if settings.geocoder_enabled and settings.geocoder_user_agent:
        try:
            res = _nominatim(query, settings)
            if res:
                return {"results": res, "source": "nominatim"}
        except (httpx.HTTPError, ValueError):
            pass
    return {"results": gazetteer.search(query), "source": "offline_gazetteer"}
