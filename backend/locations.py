"""Live place suggestions for the Location box (Company Discovery), from Photon (photon.komoot.io).

Photon is a free OpenStreetMap search made for type-ahead. Answers are kept in memory for a day,
so the same text is only looked up once. Indian places are moved to the top (the search leans
towards India, but places elsewhere still show).
"""
import time
import requests

PHOTON_URL = "https://photon.komoot.io/api/"
LAYERS = ["city", "district", "locality", "county", "state", "country"]
CACHE_SECONDS = 24 * 60 * 60
MAX_RESULTS = 8

_cache = {}  # text -> (time, suggestions)


def _label(p):
    """'Baner, Pune, Maharashtra, India': the place, then the bigger places it is in."""
    parts = []
    for key in ("name", "city", "state", "country"):
        value = (p.get(key) or "").strip()
        if value and value not in parts:
            parts.append(value)
    return ", ".join(parts)


def suggest(text):
    text = (text or "").strip()
    if len(text) < 2:
        return []
    key = text.lower()
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]

    params = [("q", text), ("limit", 15), ("lang", "en"), ("lat", 20.59), ("lon", 78.96), ("zoom", 4)]
    params += [("layer", layer) for layer in LAYERS]
    resp = requests.get(PHOTON_URL, params=params, timeout=5,
                        headers={"User-Agent": "competitor-intelligence-dashboard/1.0"})
    resp.raise_for_status()
    places = [f.get("properties") or {} for f in resp.json().get("features", [])]
    places.sort(key=lambda p: p.get("country") != "India")  # stable: keeps Photon's order otherwise

    suggestions, seen = [], set()
    for p in places:
        label = _label(p)
        if label and label.lower() not in seen:
            seen.add(label.lower())
            suggestions.append({"label": label, "name": p.get("name") or label, "type": p.get("type") or ""})
        if len(suggestions) >= MAX_RESULTS:
            break

    _cache[key] = (time.time(), suggestions)
    return suggestions
