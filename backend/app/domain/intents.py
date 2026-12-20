"""Deterministic goal parser for the offline demo.

This is *not* AI. It is a small set of regular expressions that understands
the documented example goals (and similar wording). The UI labels its output
"Deterministic example parser" and asks for anything it could not find.
With a configured model this step can be replaced by structured output.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta

from ..clock import IST

EXAMPLES = [
    "Organise a Gajanur riverbank cleanup next Saturday 7-11 am with 50 volunteers including 5 leads, "
    "budget ₹10,000.",
    "Run an online career workshop for 100 students with 5 volunteer speakers next week, 90 minutes.",
    "Plant trees near Sahyadri College.",
]
EXAMPLES_KN = [
    "ಮುಂದಿನ ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 7-11 ಗಜನೂರು ನದಿತೀರ ಸ್ವಚ್ಛತೆ, 50 ಸ್ವಯಂಸೇವಕರು, 5 ಮುಖ್ಯಸ್ಥರು, ಬಜೆಟ್ ₹10,000.",
]

KN_DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")


def _next_weekday(base: datetime, weekday: int) -> datetime:
    days = (weekday - base.weekday()) % 7 or 7
    return base + timedelta(days=days)


def parse_goal(text: str, now_utc: datetime) -> dict:
    t = text.translate(KN_DIGITS)
    low = t.lower()
    local_now = now_utc.astimezone(IST)
    out: dict = {"title": "", "kind": "onsite", "roles": {}, "required_skills": {}, "audience": ["members"],
                 "location": "", "budget_limit_inr": 0, "participants_expected": 0,
                 "parse_method": "deterministic_example", "missing": [], "notes": []}

    online = "online" in low or "workshop" in low or "ಆನ್‌ಲೈನ್" in t
    out["kind"] = "online" if online else "onsite"

    # title
    if "cleanup" in low or "clean-up" in low or "ಸ್ವಚ್ಛತೆ" in t:
        place = "Gajanur" if ("gajanur" in low or "ಗಜನೂರು" in t) else ""
        out["title"] = f"{place} riverbank cleanup".strip().capitalize() if place else "Cleanup drive"
        out["location"] = "Gajanur riverbank, Shivamogga" if place else ""
    elif "workshop" in low:
        out["title"] = "Online career workshop" if "career" in low else "Online workshop"
        out["location"] = "Online"
    elif "plant" in low and "tree" in low:
        out["title"] = "Tree planting"
        m = re.search(r"near ([A-Z][\w ]+?)(?:[.,]|$)", t)
        out["location"] = m.group(1).strip() if m else ""
    else:
        out["title"] = t.strip().rstrip(".")[:80]

    # people
    total = re.search(r"(\d+)\s*(?:volunteers|ಸ್ವಯಂಸೇವಕರು)", low if "volunteer" in low else t)
    leads = re.search(r"(\d+)\s*(?:leads|team leads|ಮುಖ್ಯಸ್ಥರು)", low if "lead" in low else t)
    speakers = re.search(r"(\d+)\s*(?:volunteer\s+)?speakers", low)
    participants = re.search(r"for\s+(\d+)\s*(?:students|participants|people)", low)
    if speakers:
        out["roles"] = {"speaker": int(speakers.group(1))}
        out["required_skills"] = {"speaker": ["career-mentor"]}
    elif total:
        n = int(total.group(1))
        nl = int(leads.group(1)) if leads else 0
        out["roles"] = {"lead": nl, "general": n - nl} if nl else {"general": n}
        if nl:
            out["required_skills"] = {"lead": ["team-lead"]}
    else:
        out["missing"].append("volunteers_needed")
    if participants:
        out["participants_expected"] = int(participants.group(1))

    # budget
    b = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+)", low)
    if b:
        out["budget_limit_inr"] = int(b.group(1).replace(",", ""))

    # date
    day = None
    if "next saturday" in low or "ಶನಿವಾರ" in t:
        day = _next_weekday(local_now, 5)
    elif "next sunday" in low:
        day = _next_weekday(local_now, 6)
    elif "next week" in low:
        day = None  # scheduling lane finds a slot next week
        out["schedule_window"] = {
            "start": (_next_weekday(local_now, 0)).replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
            "end": (_next_weekday(local_now, 0) + timedelta(days=5)).replace(hour=0, minute=0, second=0,
                                                                              microsecond=0).isoformat(),
        }
        out["notes"].append("Exact time will be found by the Scheduling lane from free calendar slots.")
    else:
        m = re.search(r"(\d{4}-\d{2}-\d{2})", t)
        if m:
            day = datetime.fromisoformat(m.group(1)).replace(tzinfo=IST)
    # time range like 7-11 am / 7–11 am
    tr = re.search(r"(\d{1,2})\s*[-–]\s*(\d{1,2})\s*(am|pm)?", low)
    dur = re.search(r"(\d+)\s*minutes", low)
    if day is not None:
        if tr:
            h1, h2 = int(tr.group(1)), int(tr.group(2))
            if tr.group(3) == "pm" and h2 < 12:
                h1, h2 = h1 + 12, h2 + 12
            start = day.replace(hour=h1, minute=0, second=0, microsecond=0)
            end = day.replace(hour=h2, minute=0, second=0, microsecond=0)
            out["starts_at"], out["ends_at"] = start.isoformat(), end.isoformat()
        else:
            out["missing"].append("time")
            out["date"] = day.date().isoformat()
    elif "schedule_window" in out:
        out["duration_minutes"] = int(dur.group(1)) if dur else 60
    else:
        out["missing"].append("date")
    if out["kind"] == "onsite" and not out["location"]:
        out["missing"].append("location")
    return out
