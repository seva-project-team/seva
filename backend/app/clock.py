"""Single source of 'now'.

The demo can advance time (e.g. "jump to the morning of the event") so the API
and the worker read the same offset from the sim_clock table. Production never
has an offset: the demo endpoint that changes it is disabled there.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.orm import Session

IST = ZoneInfo("Asia/Kolkata")


def real_now() -> datetime:
    return datetime.now(UTC)


def now(session: Session) -> datetime:
    off = session.execute(text("select offset_seconds from sim_clock where id = 1")).scalar()
    return real_now() + timedelta(seconds=int(off or 0))


def advance(session: Session, seconds: int) -> datetime:
    session.execute(text("update sim_clock set offset_seconds = offset_seconds + :s where id = 1"), {"s": seconds})
    return now(session)


def to_ist(dt: datetime) -> datetime:
    return dt.astimezone(IST)
