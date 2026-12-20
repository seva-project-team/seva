"""Offline check-in sync (REQ-UIX-001, ADR-020).

A coordinator at a venue with no signal taps Present or No-show; the phone keeps the tap and sends it when the
connection returns, marked ``offline`` with the time it was tapped. The rule for a late sync:

* nothing recorded yet → record it normally;
* the same answer already recorded → no-op (a retried sync never duplicates anything);
* a different answer already recorded → refuse and keep what is there; the screen shows the conflict.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..models import Attendance

FUTURE_SLACK = timedelta(minutes=5)  # phone clocks drift a little


class AlreadyRecorded(Exception):
    def __init__(self, status: str, minutes: int):
        super().__init__("Someone already recorded this attendance; their record was kept.")
        self.status, self.minutes = status, minutes


def same(existing: Attendance, present: bool, minutes: int | None) -> bool:
    want = "present" if present else "absent"
    return existing.status == want and (not present or minutes is None or existing.minutes == minutes)


def check(s: Session, commitment_id: uuid.UUID, present: bool, minutes: int | None,
          recorded_at: datetime | None) -> Attendance | None:
    """Return the existing record when the sync is a no-op, None when it should be recorded, or raise."""
    if recorded_at and recorded_at > now(s) + FUTURE_SLACK:
        raise ValueError("The check-in time is in the future.")
    existing = s.execute(select(Attendance).where(Attendance.commitment_id == commitment_id)).scalar_one_or_none()
    if existing is None:
        return None
    if same(existing, present, minutes):
        return existing
    raise AlreadyRecorded(existing.status, existing.minutes)
