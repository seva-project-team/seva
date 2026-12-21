"""NGO discovery agent rules (REQ-NGO-006, ADR-025, ADR-031). Pure functions, no database.

The agent reads a public registry (in the demo a FICTIONAL one, app/data/fictional_ngo_registry.json), ranks
organizations whose cause volunteers on Seva are asking for and that Seva does not cover yet, and drafts a
personal invitation. It decides nothing that reaches outside Seva: a platform reviewer reads, edits and approves
every first message, and even then the send is simulated.

Ranking is plain arithmetic so a reviewer can check it: for each cause the organization works on,
    gap = volunteers interested in the cause / (1 + active NGOs on Seva offering it)
and the best cause counts, plus a bonus when it works where Seva already has volunteers. Counts below
MIN_PEOPLE are only ever written as "fewer than 10" (the same rule as Insights and maps, REQ-INS-003).

An organization is never proposed if it is on the do-not-contact list, already on Seva, already proposed,
marked in the registry as not wanting contact, or its registry entry is more than a year old.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .social import MIN_PEOPLE

REGISTRY_FILE = Path(__file__).resolve().parent.parent / "data" / "fictional_ngo_registry.json"
REGISTRY_SOURCE = "Fictional registry (demo data)"
MAX_PER_RUN = 5  # proposals per run: a reviewer must be able to read each one properly
DAILY_SEND_LIMIT = 5  # approved first messages per day, platform-wide (anti-spam)
INVITE_DAYS = 30
STALE_DAYS = 365
DISTRICT_BONUS = 0.5


class DiscoveryError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Entry:
    registry_id: str
    name: str
    agency_type: str
    district: str
    causes: tuple[str, ...]
    language: str
    contact: str
    contact_ok: bool
    updated: date


def load_registry(path: Path = REGISTRY_FILE) -> list[Entry]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Entry(e["registry_id"], e["name"], e.get("agency_type", "ngo"), e.get("district", ""),
                  tuple(c.lower() for c in e.get("causes", [])), e.get("language", "kn"), e.get("contact", ""),
                  bool(e.get("contact_ok", True)), date.fromisoformat(e["updated"])) for e in raw["entries"]]


def normalise(name: str) -> str:
    """Name without the "(fictional)" tag, punctuation or case, to spot an organization already on Seva."""
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"\(fictional\)", "", name.lower())).strip()


def contact_hash(contact: str) -> str:
    return hashlib.sha256(contact.strip().lower().encode()).hexdigest() if contact.strip() else ""


def count_words(n: int) -> str:
    return str(n) if n >= MIN_PEOPLE else f"fewer than {MIN_PEOPLE}"


def exclusion(e: Entry, *, today: date, on_seva: set[str], dnc_ids: set[str], dnc_hashes: set[str],
              proposed: set[str]) -> str:
    """Why this organization must not be proposed, or "" if it may be."""
    if e.registry_id in dnc_ids or (e.contact and contact_hash(e.contact) in dnc_hashes):
        return "Asked not to be contacted (do-not-contact list)."
    if normalise(e.name) in on_seva:
        return "Already on Seva."
    if e.registry_id in proposed:
        return "Already proposed in an earlier run."
    if not e.contact_ok:
        return "Its registry entry says it does not want to be contacted."
    if not e.contact:
        return "No public contact in the registry."
    if (today - e.updated).days > STALE_DAYS:
        return "Registry entry is more than a year old."
    return ""


def score(e: Entry, demand: dict[str, int], supply: dict[str, int],
          volunteer_districts: set[str]) -> tuple[float, list[str]]:
    """The entry's score and the reasons behind it, in plain words."""
    best, best_cause = 0.0, ""
    for c in e.causes:
        gap = demand.get(c, 0) / (1 + supply.get(c, 0))
        if gap > best:
            best, best_cause = gap, c
    if best == 0:
        return 0.0, [f"No volunteer on Seva has asked for {', '.join(e.causes) or 'its causes'} yet."]
    reasons = [f"{count_words(demand[best_cause]).capitalize()} volunteers on Seva are interested in {best_cause}."]
    n = supply.get(best_cause, 0)
    reasons.append(f"No NGO on Seva offers {best_cause} yet." if n == 0 else
                   f"Only {n} NGO{'s' if n != 1 else ''} on Seva offer{'' if n != 1 else 's'} {best_cause}.")
    total = best
    if e.district.lower() in volunteer_districts:
        total += DISTRICT_BONUS
        reasons.append(f"Seva already has volunteers in {e.district}.")
    return round(total, 3), reasons


def rank(entries: list[Entry], *, today: date, demand: dict[str, int], supply: dict[str, int],
         volunteer_districts: set[str], on_seva: set[str], dnc_ids: set[str], dnc_hashes: set[str],
         proposed: set[str], limit: int = MAX_PER_RUN) -> tuple[list[dict], list[dict]]:
    """(proposals, skipped): the best `limit` organizations with their reasons, and every other entry with why."""
    picks, skipped = [], []
    for e in entries:
        why = exclusion(e, today=today, on_seva=on_seva, dnc_ids=dnc_ids, dnc_hashes=dnc_hashes, proposed=proposed)
        if why:
            skipped.append({"registry_id": e.registry_id, "name": e.name, "reason": why})
            continue
        s, reasons = score(e, demand, supply, volunteer_districts)
        if s <= 0:
            skipped.append({"registry_id": e.registry_id, "name": e.name, "reason": reasons[0]})
            continue
        picks.append({"entry": e, "score": s, "reasons": reasons})
    picks.sort(key=lambda p: (-p["score"], p["entry"].registry_id))
    for p in picks[limit:]:
        skipped.append({"registry_id": p["entry"].registry_id, "name": p["entry"].name,
                        "reason": "Lower score than this run's proposals; it can come up next time."})
    return picks[:limit], skipped


TEMPLATE = {
    "en": ("Dear {name} team,\n"
           "We found {name} in a public list of organizations working on {cause} in {district}. Volunteers on "
           "Seva near you are looking for {cause} activities.\n"
           "Seva is a free platform where NGOs publish volunteer activities and volunteers keep one verified "
           "record of their hours. Registering takes about ten minutes, and a person at Seva checks every "
           "organization before it goes live.\n"
           "The link below shows what joining involves. If you would rather not hear from us, the same link lets "
           "you say so, and we will not write again.\n"
           "Seva platform team"),
    "kn": ("ಆತ್ಮೀಯ {name} ತಂಡಕ್ಕೆ,\n"
           "{district} ನಲ್ಲಿ {cause} ಕುರಿತು ಕೆಲಸ ಮಾಡುವ ಸಂಸ್ಥೆಗಳ ಸಾರ್ವಜನಿಕ ಪಟ್ಟಿಯಲ್ಲಿ {name} ಅನ್ನು ನೋಡಿದೆವು. "
           "ನಿಮ್ಮ ಸಮೀಪದ Seva ಸ್ವಯಂಸೇವಕರು {cause} ಚಟುವಟಿಕೆಗಳನ್ನು ಹುಡುಕುತ್ತಿದ್ದಾರೆ.\n"
           "Seva ಉಚಿತ ವೇದಿಕೆ: ಸಂಸ್ಥೆಗಳು ಸ್ವಯಂಸೇವಾ ಚಟುವಟಿಕೆಗಳನ್ನು ಪ್ರಕಟಿಸುತ್ತವೆ, ಸ್ವಯಂಸೇವಕರು ತಮ್ಮ ಗಂಟೆಗಳ "
           "ಒಂದೇ ಪರಿಶೀಲಿತ ದಾಖಲೆ ಇಟ್ಟುಕೊಳ್ಳುತ್ತಾರೆ. ನೋಂದಣಿಗೆ ಸುಮಾರು ಹತ್ತು ನಿಮಿಷ ಸಾಕು; ಪ್ರತಿಯೊಂದು ಸಂಸ್ಥೆಯನ್ನು "
           "Seva ಯ ಒಬ್ಬ ವ್ಯಕ್ತಿ ಪರಿಶೀಲಿಸುತ್ತಾರೆ.\n"
           "ಕೆಳಗಿನ ಲಿಂಕ್ ಸೇರುವ ಬಗ್ಗೆ ತಿಳಿಸುತ್ತದೆ. ನಮ್ಮಿಂದ ಸಂದೇಶ ಬೇಡವಾದರೆ ಅದೇ ಲಿಂಕ್‌ನಲ್ಲಿ ತಿಳಿಸಿ; ಮತ್ತೆ ಬರೆಯುವುದಿಲ್ಲ.\n"
           "Seva ವೇದಿಕೆ ತಂಡ"),
}


def draft(e: Entry, cause: str) -> str:
    """The reviewed template for a first message: Kannada first for a Kannada-speaking NGO, with an English copy."""
    facts = {"name": e.name, "cause": cause, "district": e.district or "Karnataka"}
    en = TEMPLATE["en"].format(**facts)
    return TEMPLATE["kn"].format(**facts) + "\n\n— English —\n" + en if e.language == "kn" else en


def with_link(text: str, link: str) -> str:
    """The message as sent: the reviewed text, then the invitation link on its own line."""
    return f"{text.rstrip()}\n\n{link}"
