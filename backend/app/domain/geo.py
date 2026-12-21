"""Marketplace map rules (REQ-MKT-007, REQ-INS-003, ADR-031). Pure functions, no database.

Places are taluks: an activity's public area ("Shivamogga") is matched to a taluk and drawn at the taluk's centre,
never at its venue. Volunteers are only ever counted per taluk, and fewer than MIN_PEOPLE is shown as
"fewer than 10" (domain/social.people_band). Anything that matches no taluk (or is online) goes in a plain list,
so the list view always holds every result the map shows, and more.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .social import people_band

TALUK_FILE = Path(__file__).resolve().parent.parent / "data" / "taluks.json"


@dataclass(frozen=True)
class Taluk:
    taluk: str
    district: str
    lat: float
    lng: float
    aliases: tuple[str, ...]


def load_taluks(path: Path = TALUK_FILE) -> list[Taluk]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Taluk(t["taluk"], t["district"], float(t["lat"]), float(t["lng"]), tuple(t.get("aliases", [])))
            for t in raw["taluks"]]


def _key(text: str) -> str:
    return re.sub(r"[^a-z]+", " ", text.lower()).strip()


def index(taluks: list[Taluk]) -> dict[str, Taluk]:
    out: dict[str, Taluk] = {}
    for t in taluks:
        for name in (t.taluk, *t.aliases):
            out[_key(name)] = t
    return out


def match(area: str, idx: dict[str, Taluk]) -> Taluk | None:
    """The taluk for a public area such as "Shivamogga" or "Sagar, Shivamogga district"; None if unknown."""
    if not area:
        return None
    for part in [area, *area.split(",")]:
        t = idx.get(_key(part))
        if t:
            return t
    return None


def build(cards: list[dict], volunteer_localities: list[str], taluks: list[Taluk]) -> dict:
    """Group public activity cards (domain/social.opportunity_card) and volunteer localities by taluk."""
    idx = index(taluks)
    places: dict[str, dict] = {}

    def place(t: Taluk) -> dict:
        return places.setdefault(t.taluk, {"taluk": t.taluk, "district": t.district, "lat": t.lat, "lng": t.lng,
                                           "activities": [], "volunteer_count": 0})

    elsewhere = []
    for c in cards:
        t = None if c.get("mode") == "remote" else match(c.get("area", ""), idx)
        if t:
            place(t)["activities"].append(c)
        else:
            elsewhere.append(c)
    for loc in volunteer_localities:
        t = match(loc, idx)
        if t:
            place(t)["volunteer_count"] += 1
    out = []
    for p in sorted(places.values(), key=lambda p: (-len(p["activities"]), p["taluk"])):
        n = p.pop("volunteer_count")
        out.append({**p, "volunteers": people_band(n)})
    lats = [t.lat for t in taluks] or [0.0]
    lngs = [t.lng for t in taluks] or [0.0]
    return {"places": out, "elsewhere": elsewhere,
            "taluks": [{"taluk": t.taluk, "district": t.district, "lat": t.lat, "lng": t.lng} for t in taluks],
            "bounds": {"south": min(lats), "north": max(lats), "west": min(lngs), "east": max(lngs)}}
