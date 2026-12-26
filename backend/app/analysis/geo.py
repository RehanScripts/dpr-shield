"""Where is the project, does that match what it says, and is a national park nearby?"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache

from ..config import DATA

NE_STATES = ["Assam", "Arunachal Pradesh", "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Sikkim", "Tripura"]


@lru_cache
def _places() -> list:
    return json.loads((DATA / "gazetteer.json").read_text(encoding="utf-8"))["places"]


@lru_cache
def _states() -> list[str]:
    return sorted({p[1] for p in _places()}, key=len, reverse=True)


@lru_cache
def _parks() -> dict:
    return json.loads((DATA / "protected_areas.json").read_text())


def distance_km(lat1, lon1, lat2, lon2) -> float:
    a, b, c, d = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


_DEC = re.compile(r"(\d{1,2}\.\d{2,8})\s*°?\s*N?\b[^\d]{1,40}?(\d{2,3}\.\d{2,8})\s*°?\s*E?\b")
_DMS = re.compile(r"(\d{1,2})\s*°\s*(\d{1,2})\s*['’′]\s*(?:(\d{1,2}(?:\.\d+)?)\s*[\"”″]?)?\s*N[^\d]{1,30}?(\d{2,3})\s*°\s*(\d{1,2})\s*['’′]\s*(?:(\d{1,2}(?:\.\d+)?)\s*[\"”″]?)?\s*E")


def coordinates(sents) -> list[dict]:
    out = []
    for page, s in sents:
        found = [(int(m[1]) + int(m[2]) / 60 + float(m[3] or 0) / 3600, int(m[4]) + int(m[5]) / 60 + float(m[6] or 0) / 3600)
                 for m in _DMS.finditer(s)]
        if re.search(r"latitude|longitude|co-?ordinates?|°|\bGPS\b|\blat\b", s, re.I):
            found += [(float(m[1]), float(m[2])) for m in _DEC.finditer(s)]
        for lat, lon in found:
            if 6 <= lat <= 38 and 68 <= lon <= 98 and not any(abs(o["lat"] - lat) + abs(o["lon"] - lon) < 0.002 for o in out):
                out.append({"lat": round(lat, 5), "lon": round(lon, 5), "evidence": {"page": page, "quote": s[:400]}})
    return out


def locate(sents, text: str) -> dict:
    coords = coordinates(sents)
    # The state named most often, with extra weight for the opening pages.
    counts = {st: len(re.findall(rf"\b{st}\b", text)) + 2 * len(re.findall(rf"\b{st}\b", text[:3000])) for st in _states()}
    state = max(counts, key=counts.get) if max(counts.values()) else None
    place = _named_place(text, state) if state else None
    evidence = None
    needle = place[0] if place else state
    if needle:
        evidence = next(({"page": p, "quote": s[:400]} for p, s in sents if re.search(rf"\b{re.escape(needle)}\b", s)), None)

    out = {"state": state, "place": place[0] if place else None, "coordinates": coords, "evidence": evidence,
           "in_north_east": state in NE_STATES if state else None, "point": None, "precision": None,
           "mismatch": None, "nearest_place": None, "parks": []}
    if coords:
        out["point"], out["precision"] = [coords[0]["lat"], coords[0]["lon"]], "coordinates"
        near = sorted(_places(), key=lambda p: distance_km(*out["point"], p[2], p[3]))[:5]
        out["nearest_place"] = {"name": near[0][0], "state": near[0][1], "km": round(distance_km(*out["point"], near[0][2], near[0][3]), 1)}
        votes = [p[1] for p in near]
        likely = max(set(votes), key=votes.count)
        if state and state not in votes and likely != state:
            out["mismatch"] = {"stated": state, "found": likely, "evidence": coords[0]["evidence"]}
    elif place:
        out["point"], out["precision"] = [place[2], place[3]], "place name"
    if out["point"] and (out["in_north_east"] or out["mismatch"]):
        out["parks"] = parks_near(*out["point"])
    return out


_COMMON = {"Along", "Bank", "Border", "Central", "Mission", "Station", "Bara", "Basar", "Nagar", "Pala", "North", "South"}


def _named_place(text: str, state: str):
    """The settlement in that state which the document names most, preferring '<Name> district'."""
    best, score = None, 0
    for p in _places():
        if p[1] != state or p[0] == state or p[0] in _COMMON or len(p[0]) < 4:
            continue
        n = len(re.findall(rf"\b{re.escape(p[0])}\b", text))
        if n:
            n += 4 * len(re.findall(rf"\b{re.escape(p[0])}\s+(?:District|district|town|Town|city|City)\b", text))
            if (n, p[4]) > (score, best[4] if best else 0):
                best, score = p, n
    return best


def parks_near(lat: float, lon: float, within: float = 60) -> list[dict]:
    out = []
    for name, state, plat, plon, area in _parks()["parks"]:
        radius = math.sqrt(area / math.pi)
        edge = max(0.0, distance_km(lat, lon, plat, plon) - radius)
        if edge <= within:
            out.append({"name": f"{name} National Park", "state": state, "lat": plat, "lon": plon,
                        "radius_km": round(radius, 1), "edge_km": round(edge, 1)})
    out.sort(key=lambda p: p["edge_km"])
    return [p for i, p in enumerate(out) if p["name"] not in {q["name"] for q in out[:i]}]
