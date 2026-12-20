"""Goal composer (REQ-UIX-005): turn a typed goal, in English or Kannada, into editable requirements.

Deterministic rules only (AGENTS.md: deterministic tools before models). The result is a *draft* the
coordinator edits before anything is created; fields the rules could not find are listed in ``missing``
so the screen asks for them instead of guessing.

    "Need 5 volunteers for maths tutoring on Saturday 10am to 12pm in Shivamogga"
    "ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ 12 ಗಂಟೆಯವರೆಗೆ ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಗಣಿತ ಪಾಠಕ್ಕೆ 5 ಸ್ವಯಂಸೇವಕರು ಬೇಕು"
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

from ..clock import IST

KN_DIGITS = str.maketrans("೦೧೨೩೪೫೬೭೮೯", "0123456789")
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twelve": 12, "fifteen": 15, "twenty": 20,
    "ಒಬ್ಬ": 1, "ಒಂದು": 1, "ಇಬ್ಬರು": 2, "ಎರಡು": 2, "ಮೂವರು": 3, "ಮೂರು": 3, "ನಾಲ್ವರು": 4, "ನಾಲ್ಕು": 4,
    "ಐವರು": 5, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10, "ಇಪ್ಪತ್ತು": 20,
}
PEOPLE = r"(?:volunteers?|people|helpers?|tutors?|students?|ಸ್ವಯಂಸೇವಕ\w*|ಜನ\w*|ಮಂದಿ|ಸಹಾಯಕ\w*)"
WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    "ಸೋಮವಾರ": 0, "ಮಂಗಳವಾರ": 1, "ಬುಧವಾರ": 2, "ಗುರುವಾರ": 3, "ಶುಕ್ರವಾರ": 4, "ಶನಿವಾರ": 5, "ಭಾನುವಾರ": 6,
}
RELATIVE = {"today": 0, "tomorrow": 1, "ಇಂದು": 0, "ಇವತ್ತು": 0, "ನಾಳೆ": 1}
# Kannada part-of-day words: afternoon/evening/night move a 1-11 hour into the afternoon.
PM_WORDS = ("ಮಧ್ಯಾಹ್ನ", "ಸಂಜೆ", "ರಾತ್ರಿ", "afternoon", "evening")
AM_WORDS = ("ಬೆಳಿಗ್ಗೆ", "ಬೆಳಗ್ಗೆ", "morning")
# keyword → (skill, cause)
TOPICS = [
    (("maths", "math", "ಗಣಿತ"), "maths", "education"),
    (("teach", "tutor", "ಪಾಠ", "ಬೋಧನೆ", "ಕಲಿಸ"), "teaching", "education"),
    (("reading", "read", "ಓದು", "ಓದುವ"), "reading", "education"),
    (("computer", "digital", "ಕಂಪ್ಯೂಟರ್", "ಡಿಜಿಟಲ್"), "computers", "digital literacy"),
    (("tree", "plant", "ಗಿಡ", "ಮರ", "ಸಸಿ"), "planting", "environment"),
    (("clean", "ಸ್ವಚ್ಛ"), "cleaning", "cleanliness"),
    (("blood", "ರಕ್ತ"), "first aid", "health"),
    (("health", "medical", "ಆರೋಗ್ಯ"), "first aid", "health"),
]
PLACES = {
    "shivamogga": "Shivamogga", "shimoga": "Shivamogga", "ಶಿವಮೊಗ್ಗ": "Shivamogga",
    "bhadravathi": "Bhadravathi", "ಭದ್ರಾವತಿ": "Bhadravathi", "sagara": "Sagara", "ಸಾಗರ": "Sagara",
    "thirthahalli": "Thirthahalli", "ತೀರ್ಥಹಳ್ಳಿ": "Thirthahalli", "shikaripura": "Shikaripura",
    "ಶಿಕಾರಿಪುರ": "Shikaripura", "soraba": "Soraba", "ಸೊರಬ": "Soraba", "hosanagara": "Hosanagara",
    "ಹೊಸನಗರ": "Hosanagara",
}
REMOTE = ("online", "remote", "zoom", "ಆನ್‌ಲೈನ್", "ಆನ್ಲೈನ್")
DEFAULT_HOURS = 2


def is_kannada(text: str) -> bool:
    return bool(re.search(r"[\u0C80-\u0CFF]", text))


def _capacity(t: str) -> int | None:
    m = re.search(rf"(\d+)\s*{PEOPLE}", t)
    if m:
        return int(m.group(1))
    words = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
    m = re.search(rf"({words})\s*{PEOPLE}", t)
    return NUMBER_WORDS[m.group(1)] if m else None


def _day(t: str, today: date) -> date | None:
    for w, n in RELATIVE.items():
        if re.search(rf"(?<!\w){re.escape(w)}", t):
            return today + timedelta(days=n)
    for w, wd in WEEKDAYS.items():
        if w in t:
            ahead = (wd - today.weekday()) % 7 or 7  # the next one, never today
            return today + timedelta(days=ahead)
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)  # 26/12 or 26/12/2026 (day first; "10-12" is a time)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else today.year
        y += 2000 if y < 100 else 0
        try:
            out = date(y, mo, d)
        except ValueError:
            return None
        return out if m.group(3) or out >= today else date(y + 1, mo, d)
    return None


def _hour(h: int, minute: int, ampm: str | None, pm_hint: bool) -> time | None:
    if ampm == "pm" and h < 12:
        h += 12
    elif ampm == "am" and h == 12:
        h = 0
    elif ampm is None and pm_hint and 1 <= h < 12:
        h += 12
    return time(h, minute) if 0 <= h < 24 and 0 <= minute < 60 else None


def _times(t: str) -> tuple[time | None, time | None]:
    pm_hint = any(w in t for w in PM_WORDS) and not any(w in t for w in AM_WORDS)
    clock = r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?"
    # a range: "10am to 12pm", "10-12", "from 10 to 1pm", "10 ರಿಂದ 12"
    m = re.search(rf"{clock}\s*(?:-|–|to|till|until|ರಿಂದ|ಇಂದ)\s*{clock}", t)
    if m:
        a1 = (m.group(3) or "").replace(".", "") or None
        a2 = (m.group(6) or "").replace(".", "") or None
        end = _hour(int(m.group(4)), int(m.group(5) or 0), a2, pm_hint)
        h1, h2 = int(m.group(1)), int(m.group(4))
        start_ampm = a1
        if not start_ampm and a2:  # "2 to 4pm" → both pm; "10 to 1pm" → 10 am
            start_ampm = a2 if (a2 == "am" or h1 < h2 % 12 or h2 == 12 and h1 == 12) else "am"
        start = _hour(int(m.group(1)), int(m.group(2) or 0), start_ampm, pm_hint)
        if start and end and end <= start and not a2 and end.hour < 12:
            end = time(end.hour + 12, end.minute)  # "10 to 1" means 1 pm
        return start, end
    m = re.search(rf"(?:at|@|ಗಂಟೆಗೆ)?\s*{clock}\s*(?=am|pm|a\.m\.|p\.m\.|ಗಂಟೆ|o'?clock)", t) or \
        re.search(r"(?:at|@)\s*" + clock, t)
    if m:
        ampm = (m.group(3) or "").replace(".", "") or None
        if not ampm:
            after = t[m.end():m.end() + 8]
            ampm = "am" if after.startswith("am") else "pm" if after.startswith("pm") else None
        return _hour(int(m.group(1)), int(m.group(2) or 0), ampm, pm_hint), None
    return None, None


def parse(text: str, now: datetime) -> dict:
    """Pure: the same text and clock always give the same draft."""
    raw = " ".join(text.split())
    t = raw.translate(KN_DIGITS).lower()
    today = now.astimezone(IST).date()
    found: list[str] = []
    skills: list[str] = []
    cause = ""
    for words, skill, c in TOPICS:
        if any(w in t for w in words):
            if skill not in skills:
                skills.append(skill)
            cause = cause or c
    capacity = _capacity(t)
    day = _day(t, today)
    start, end = _times(t)
    area = next((v for k, v in PLACES.items() if k in t), "")
    mode = "remote" if any(w in t for w in REMOTE) else "onsite"
    if start and not end:
        end = (datetime.combine(today, start) + timedelta(hours=DEFAULT_HOURS)).time()
    starts_at = ends_at = None
    if day and start and end:
        starts_at = datetime.combine(day, start, IST)
        ends_at = datetime.combine(day, end, IST)
        if ends_at <= starts_at:
            ends_at += timedelta(days=1)
    for name, v in (("capacity", capacity), ("date", day), ("time", start), ("area", area or mode == "remote"),
                    ("skills", skills)):
        if v:
            found.append(name)
    missing = [f for f in ("date", "time", "capacity") if f not in found]
    title = raw if len(raw) <= 80 else raw[:77].rstrip() + "…"
    return {
        "draft": {
            "title": title, "description": raw, "cause": cause, "skills": skills,
            "languages": ["kn"] if is_kannada(raw) else ["en"], "mode": mode, "area": area,
            "capacity": capacity or 1,
            "starts_at": starts_at.isoformat() if starts_at else None,
            "ends_at": ends_at.isoformat() if ends_at else None,
        },
        "found": found, "missing": missing, "language": "kn" if is_kannada(raw) else "en", "source": "rules",
    }
