"""QR check-in rules (REQ-PAS-004, issue #46): pure functions, no database.

A code is shown by the coordinator at the venue and lasts a few minutes; the screen shows a fresh one before the
old one runs out. Codes can be made from shortly before the shift starts until it ends. A check-in says "I'm
here"; it never certifies hours. The optional proximity check compares one reading from the volunteer's phone
with where the coordinator's phone was when the code was made, and keeps only near / not near.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta

CODE_TTL = timedelta(minutes=10)
REFRESH_EVERY = timedelta(minutes=5)  # the coordinator's screen swaps in a new code this often
OPENS_BEFORE = timedelta(minutes=30)
NEAR_METRES = 300.0


class CheckinError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def window_check(starts_at: datetime, ends_at: datetime, at: datetime) -> None:
    if at < starts_at - OPENS_BEFORE:
        raise CheckinError("Check-in opens 30 minutes before the activity starts.", 409)
    if at >= ends_at:
        raise CheckinError("This activity has ended, so check-in is closed. The coordinator can still record "
                           "attendance.", 409)


def code_status(expires_at: datetime, at: datetime) -> str:
    return "expired" if at >= expires_at else "valid"


def valid_point(lat: float | None, lng: float | None) -> bool:
    return lat is not None and lng is not None and -90 <= lat <= 90 and -180 <= lng <= 180


def distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in metres (haversine; plenty for a few hundred metres)."""
    r = 6_371_000.0
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def near_venue(anchor: tuple[float | None, float | None], reading: tuple[float | None, float | None]) -> bool | None:
    """True / False when both points exist, None when either is missing (no reading is not a failure)."""
    if not (valid_point(*anchor) and valid_point(*reading)):
        return None
    return distance_m(anchor, reading) <= NEAR_METRES  # type: ignore[arg-type]
