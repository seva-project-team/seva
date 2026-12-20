"""Activity and impact numbers for coordinators and admins (REQ-INS-001, REQ-INS-002, ADR-024).

Every figure is computed here from stored records, never by a model, and every figure has a drill-down that
lists exactly the records it counted (``records``), so the count on screen always matches the list.

Runs inside the agency's row-level-security scope: one NGO only.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..models import Application, Attendance, Commitment, Decision, Opportunity, ServiceRecord, Shift

KINDS = ("fill", "show_up", "hours", "decisions")


def rate(num: int, den: int) -> float | None:
    return round(num / den, 4) if den else None


def month_key(dt: datetime) -> str:
    return dt.astimezone(IST).strftime("%Y-%m")


def last_months(today: datetime, n: int) -> list[str]:
    y, m = today.astimezone(IST).year, today.astimezone(IST).month
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def _shifts(s: Session, since: datetime, until: datetime):
    return s.execute(select(Shift, Opportunity).join(Opportunity, Opportunity.id == Shift.opportunity_id)
                     .where(Shift.starts_at >= since, Shift.starts_at < until, Shift.status != "cancelled")
                     .order_by(Shift.starts_at)).all()


def _confirmed(s: Session, shift_id) -> int:
    return s.execute(select(func.count()).select_from(Commitment).where(
        Commitment.shift_id == shift_id, Commitment.status.in_(("confirmed", "completed")))).scalar()


def summary(s: Session, days_back: int = 30, days_ahead: int = 30, months: int = 6) -> dict:
    t = now(s)
    since, until = t - timedelta(days=days_back), t + timedelta(days=days_ahead)
    activities = []
    seats = filled = 0
    for sh, o in _shifts(s, since, until):
        c = _confirmed(s, sh.id)
        seats += sh.capacity
        filled += min(c, sh.capacity)
        activities.append({"shift_id": str(sh.id), "title": o.title, "starts_at": sh.starts_at.isoformat(),
                           "capacity": sh.capacity, "confirmed": c,
                           "fill_rate": rate(min(c, sh.capacity), sh.capacity)})
    att = s.execute(select(Attendance.status, func.count()).join(Shift, Shift.id == Attendance.shift_id)
                    .where(Shift.starts_at >= since, Shift.starts_at < t).group_by(Attendance.status)).all()
    by = dict(att)
    present, absent = by.get("present", 0), by.get("absent", 0)
    window = last_months(t, months)
    first = datetime.strptime(window[0] + "-01", "%Y-%m-%d").replace(tzinfo=IST)
    rows = s.execute(select(ServiceRecord.service_date, ServiceRecord.verified_minutes).where(
        ServiceRecord.status == "verified", ServiceRecord.service_date >= first)).all()
    minutes = dict.fromkeys(window, 0)
    for d, m in rows:
        k = month_key(d)
        if k in minutes:
            minutes[k] += m
    pending = s.execute(select(func.count()).select_from(Decision).where(Decision.status == "pending")).scalar()
    return {
        "window": {"from": since.isoformat(), "to": until.isoformat()},
        "fill": {"filled": filled, "seats": seats, "rate": rate(filled, seats), "activities": activities},
        "show_up": {"present": present, "absent": absent, "rate": rate(present, present + absent)},
        "hours_by_month": [{"month": k, "minutes": v} for k, v in minutes.items()],
        "pending_decisions": pending,
        "source": "records",
    }


def records(s: Session, kind: str, *, shift_id=None, month: str | None = None, days_back: int = 30,
            days_ahead: int = 30) -> list[dict]:
    """The exact records behind one number (REQ-INS-002). Names are what each person shared with this NGO."""
    t = now(s)
    if kind == "fill":
        q = (select(Commitment, Application).join(Application, Application.id == Commitment.application_id)
             .join(Shift, Shift.id == Commitment.shift_id)
             .where(Commitment.status.in_(("confirmed", "completed")), Shift.status != "cancelled",
                    Shift.starts_at >= t - timedelta(days=days_back),
                    Shift.starts_at < t + timedelta(days=days_ahead)))
        if shift_id:
            q = q.where(Commitment.shift_id == shift_id)
        return [{"id": str(c.id), "name": a.shared_profile.get("display_name", "Volunteer"), "status": c.status,
                 "shift_id": str(c.shift_id)} for c, a in s.execute(q.order_by(Commitment.created_at)).all()]
    if kind == "show_up":
        q = (select(Attendance, Application).join(Commitment, Commitment.id == Attendance.commitment_id)
             .join(Application, Application.id == Commitment.application_id)
             .join(Shift, Shift.id == Attendance.shift_id)
             .where(Shift.starts_at >= t - timedelta(days=days_back), Shift.starts_at < t,
                    Attendance.status.in_(("present", "absent"))))
        return [{"id": str(x.id), "name": a.shared_profile.get("display_name", "Volunteer"), "status": x.status,
                 "minutes": x.minutes, "shift_id": str(x.shift_id)} for x, a in s.execute(q).all()]
    if kind == "hours":
        if not month:
            raise ValueError("month is required")
        start = datetime.strptime(month + "-01", "%Y-%m-%d").replace(tzinfo=IST)
        end = (start + timedelta(days=32)).replace(day=1)
        q = select(ServiceRecord).where(ServiceRecord.status == "verified", ServiceRecord.service_date >= start,
                                        ServiceRecord.service_date < end).order_by(ServiceRecord.service_date)
        return [{"id": str(r.id), "title": r.title, "date": r.service_date.isoformat(), "minutes": r.verified_minutes,
                 "verified_by": r.verified_by} for r in s.execute(q).scalars()]
    if kind == "decisions":
        q = select(Decision).where(Decision.status == "pending").order_by(Decision.created_at)
        return [{"id": str(d.id), "title": d.title, "kind": d.kind, "expires_at": d.expires_at.isoformat()
                 if d.expires_at else None} for d in s.execute(q).scalars()]
    raise ValueError(f"Unknown kind '{kind}'.")
