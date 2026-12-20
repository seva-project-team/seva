"""Volunteer matching and seat management. Pure business rules: no models, no vendors.

Matching explains itself ("has team-lead; free Saturday mornings") and rotates
equally eligible people fairly: whoever was invited least recently goes first.

Seats are protected against races: before confirming anyone we lock the
event row (`SELECT … FOR UPDATE`). Two volunteers accepting the last seat at
the same instant are processed one after the other; the second is waitlisted.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Event, Invitation, Volunteer

SLOT_NAMES = {0: "mon", 1: "tue", 2: "wed", 3: "thu", 4: "fri", 5: "sat", 6: "sun"}


def slot_for(dt_local: datetime) -> str:
    return f"{SLOT_NAMES[dt_local.weekday()]}_{'am' if dt_local.hour < 12 else 'pm'}"


def counts(s: Session, event_id: uuid.UUID) -> dict[str, dict[str, int]]:
    rows = s.execute(select(Invitation.role, Invitation.status, func.count()).where(
        Invitation.event_id == event_id).group_by(Invitation.role, Invitation.status)).all()
    out: dict[str, dict[str, int]] = {}
    for role, status, n in rows:
        out.setdefault(role, {})[status] = n
    return out


def confirmed(s: Session, event_id: uuid.UUID, role: str | None = None) -> int:
    q = select(func.count()).select_from(Invitation).where(Invitation.event_id == event_id,
                                                          Invitation.status == "confirmed")
    if role:
        q = q.where(Invitation.role == role)
    return int(s.execute(q).scalar() or 0)


def open_seats(s: Session, event: Event, role: str) -> int:
    """Seats not yet covered by a confirmation or an outstanding invitation."""
    pending = s.execute(select(func.count()).select_from(Invitation).where(
        Invitation.event_id == event.id, Invitation.role == role,
        Invitation.status.in_(["planned", "invited", "confirmed"]))).scalar()
    return max(0, int(event.roles.get(role, 0)) - int(pending or 0))


def candidates(s: Session, event: Event, role: str, slot: str | None, audience: list[str] | None = None
               ) -> tuple[list[tuple[Volunteer, str]], list[tuple[Volunteer, str]]]:
    """Return (eligible with reasons, excluded with reasons) for one role."""
    already = set(s.execute(select(Invitation.volunteer_id).where(Invitation.event_id == event.id)).scalars())
    skills = (event.required_skills or {}).get(role, [])
    allowed = set(audience if audience is not None else event.audience)
    vols = s.execute(select(Volunteer).where(Volunteer.agency_id == event.agency_id)).scalars().all()
    eligible, excluded = [], []
    for v in vols:
        if v.id in already:
            continue
        if not v.opted_in or not v.email_consent:
            excluded.append((v, "opted out of invitations"))
            continue
        if v.audience not in allowed:
            excluded.append((v, f"outside allowed audience ({v.audience})"))
            continue
        if skills and not set(skills) <= set(v.skills):
            continue  # not a fit for this role; not worth listing
        if not skills and "team-lead" in v.skills and "lead" in event.roles:
            continue  # assumption: lead-capable people are reserved for lead seats and replacements
        if slot and slot not in v.availability:
            excluded.append((v, f"not available ({slot.replace('_', ' ')})"))
            continue
        why = []
        if skills:
            why.append("has " + ", ".join(skills))
        if slot:
            why.append(f"free {slot.replace('_', ' ')}")
        why.append("in " + v.audience)
        eligible.append((v, "; ".join(why)))
    # fairness: least recently invited first, then name for stability
    eligible.sort(key=lambda p: (p[0].last_invited_at or datetime.min.replace(tzinfo=p[0].created_at.tzinfo),
                                 p[0].name))
    return eligible, excluded


def respond(s: Session, invitation_id: uuid.UUID, answer: str, at: datetime) -> Invitation:
    """Apply a volunteer's answer. Locks the event row so seats can't be over-booked."""
    inv = s.get(Invitation, invitation_id)
    if inv is None:
        raise ValueError("invitation not found")
    event = s.execute(select(Event).where(Event.id == inv.event_id).with_for_update()).scalar_one()
    s.refresh(inv)
    if inv.responded_at and at <= inv.responded_at:
        return inv  # out-of-order or duplicate update: the newer answer already won
    if answer == "accept":
        if inv.status in ("confirmed",):
            return inv
        if inv.status not in ("invited", "waitlisted", "planned"):
            return inv
        if confirmed(s, event.id, inv.role) < int(event.roles.get(inv.role, 0)):
            inv.status = "confirmed"
        else:
            inv.status = "waitlisted"
    elif answer == "decline":
        inv.status = "declined"
    elif answer == "cancel":
        inv.status = "cancelled"
    inv.responded_at = at
    return inv


def promote_waitlist(s: Session, event: Event, role: str, at: datetime) -> Invitation | None:
    """Caller must hold the event row lock."""
    if confirmed(s, event.id, role) >= int(event.roles.get(role, 0)):
        return None
    w = s.execute(select(Invitation).where(Invitation.event_id == event.id, Invitation.role == role,
                                           Invitation.status == "waitlisted")
                  .order_by(Invitation.responded_at).limit(1)).scalar_one_or_none()
    if w:
        w.status = "confirmed"
        w.responded_at = at
    return w
