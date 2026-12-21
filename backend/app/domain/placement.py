"""Placement: the life of a volunteer's participation, as explicit state machines.

    Membership   requested|invited → active → suspended | left | removed
    Opportunity  draft → published → full ⇄ published → closed | completed | cancelled
    Application  submitted → shortlisted → offered → accepted | declined | withdrawn | expired | waitlisted
    Offer        open → consumed | declined | expired | withdrawn    (consumed at most once)
    Commitment   confirmed → cancelled | completed

Joining an *organization* (Membership) and joining an *event* (Application →
Commitment) are different things: a guest can apply to a public shift without
becoming a member, and that never grants member access.

The hard part is accepting an offer safely:

1. Lock the *volunteer* (advisory lock) so two NGOs can't both confirm them at once.
2. Lock the *shift* row so two volunteers can't both take the last seat.
3. Claim the time in the private calendar. A database exclusion constraint
   refuses overlapping time, even under a race.
4. If any step fails, the whole transaction rolls back: nothing half-done.

The NGO is never told *why* a volunteer could not accept. The volunteer
alone sees "this overlaps your Saturday 9–11 commitment".
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..models import (
    Agency,
    Application,
    Attendance,
    BrokerEvent,
    Commitment,
    LearningState,
    Membership,
    Offer,
    Opportunity,
    ServiceRecord,
    Shift,
    Transition,
    VolunteerProfile,
)


class DomainError(Exception):
    def __init__(self, code: str, message: str, status: int = 400, private: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.private = private or {}  # shown only to the person who triggered it


@dataclass(frozen=True)
class Actor:
    label: str  # "user:<id>", "agent:recruitment", "assistant:<id>"
    user_id: uuid.UUID | None = None


DEFAULT_OFFER_HOURS = 48  # an offer stays open this long unless the NGO adopted a shorter time
SHAREABLE_FIELDS = ("display_name", "skills", "languages", "locality")


def share_preview(profile: VolunteerProfile, fields: list[str] | None = None) -> dict:
    """Exactly what an NGO would receive. Default: name, skills, languages (no locality, no contact)."""
    fields = fields or ["display_name", "skills", "languages"]
    out = {}
    for f in fields:
        if f in SHAREABLE_FIELDS:
            v = getattr(profile, f)
            out[f] = list(v) if isinstance(v, list) else v
    return out


def _transition(s: Session, *, agency_id, user_id, entity: str, entity_id, frm: str, to: str, actor: Actor) -> None:
    s.add(Transition(agency_id=agency_id, user_id=user_id, entity=entity, entity_id=entity_id, from_status=frm,
                     to_status=to, actor=actor.label, at=now(s)))


def emit(s: Session, *, type: str, actor_scope: str, to_scope: str, subject: str, correlation_id: str,
         payload: dict, dedupe_key: str, causation_id: str = "") -> None:
    """Write a typed broker event in the same transaction as the change that caused it."""
    s.add(BrokerEvent(type=type, actor_scope=actor_scope, to_scope=to_scope, subject=subject,
                      correlation_id=correlation_id, causation_id=causation_id, payload=payload,
                      dedupe_key=dedupe_key))


# ---------------------------------------------------------------- memberships


def request_membership(s: Session, user_id: uuid.UUID, agency_id: uuid.UUID, shared: dict) -> Membership:
    agency = s.get(Agency, agency_id)
    if not agency or agency.state != "active":
        raise DomainError("agency_unavailable", "This organization is not accepting members right now.", 409)
    m = s.execute(select(Membership).where(Membership.user_id == user_id, Membership.agency_id == agency_id)
                  ).scalar_one_or_none()
    actor = Actor(f"user:{user_id}", user_id)
    policy = (agency.wizard or {}).get("membership_policy", "approval")
    target = "active" if policy == "open" else "requested"
    if m and m.status in ("active", "requested"):
        return m
    if m:
        _transition(s, agency_id=agency_id, user_id=user_id, entity="membership", entity_id=m.id, frm=m.status,
                    to=target, actor=actor)
        m.status, m.shared_profile, m.updated_at = target, shared, now(s)
        if "volunteer" not in m.roles:
            m.roles = [*m.roles, "volunteer"]
        return m
    m = Membership(user_id=user_id, agency_id=agency_id, roles=["volunteer"], status=target, shared_profile=shared)
    s.add(m)
    s.flush()
    _transition(s, agency_id=agency_id, user_id=user_id, entity="membership", entity_id=m.id, frm="none",
                to=target, actor=actor)
    return m


def decide_membership(s: Session, membership_id: uuid.UUID, approve: bool, actor: Actor) -> Membership:
    m = s.get(Membership, membership_id)
    if not m or m.status != "requested":
        raise DomainError("bad_state", "Only pending requests can be approved or declined.", 409)
    to = "active" if approve else "removed"
    _transition(s, agency_id=m.agency_id, user_id=m.user_id, entity="membership", entity_id=m.id, frm=m.status,
                to=to, actor=actor)
    m.status, m.updated_at = to, now(s)
    return m


def leave(s: Session, user_id: uuid.UUID, agency_id: uuid.UUID) -> dict:
    """Leave one NGO. Other affiliations and verified history are untouched.
    Future commitments with this NGO are cancelled explicitly (and the NGO is told)."""
    m = s.execute(select(Membership).where(Membership.user_id == user_id, Membership.agency_id == agency_id)
                  ).scalar_one_or_none()
    if not m or m.status not in ("active", "requested", "suspended"):
        raise DomainError("not_member", "You are not a member of this organization.", 404)
    if "coordinator" in m.roles or "admin" in m.roles:
        admins = s.execute(select(func.count()).select_from(Membership).where(
            Membership.agency_id == agency_id, Membership.status == "active",
            Membership.roles.any("admin"), Membership.user_id != user_id)).scalar()
        if "admin" in m.roles and not admins:
            raise DomainError("last_admin", "You are the last administrator; transfer ownership first.", 409)
    actor = Actor(f"user:{user_id}", user_id)
    cancelled = 0
    future = s.execute(select(Commitment).join(Shift, Shift.id == Commitment.shift_id).where(
        Commitment.user_id == user_id, Commitment.agency_id == agency_id, Commitment.status == "confirmed",
        Shift.starts_at > now(s))).scalars().all()
    for c in future:
        cancel_commitment(s, c.id, actor, reason="left organization")
        cancelled += 1
    _transition(s, agency_id=agency_id, user_id=user_id, entity="membership", entity_id=m.id, frm=m.status,
                to="left", actor=actor)
    m.status, m.updated_at = "left", now(s)
    return {"cancelled_future_commitments": cancelled}


# ---------------------------------------------------------------- opportunities


def publish(s: Session, opportunity_id: uuid.UUID, actor: Actor) -> Opportunity:
    o = s.get(Opportunity, opportunity_id)
    if not o:
        raise DomainError("not_found", "Opportunity not found.", 404)
    agency = s.get(Agency, o.agency_id)
    if agency.state != "active":
        raise DomainError("agency_inactive", "Only active, verified organizations can publish.", 409)
    shifts = s.execute(select(Shift).where(Shift.opportunity_id == o.id)).scalars().all()
    if not shifts:
        raise DomainError("no_shifts", "Add at least one shift before publishing.", 400)
    if o.status not in ("draft", "closed"):
        return o
    o.status, o.published_at = "published", now(s)
    for sh in shifts:
        emit(s, type="OpportunityPublished", actor_scope=f"agency:{o.agency_id}", to_scope="broker",
             subject=f"shift:{sh.id}", correlation_id=f"shift:{sh.id}",
             payload={"shift_id": str(sh.id), "agency_id": str(o.agency_id), "visibility": o.visibility},
             dedupe_key=f"published:{sh.id}:v{sh.version}")
    return o


# ---------------------------------------------------------------- applications & offers


def visible_shift(s: Session, shift_id: uuid.UUID) -> dict | None:
    """What the *current user* may see about a shift (via the discover_shifts function)."""
    row = s.execute(text("select * from discover_shifts() where shift_id = :id"), {"id": shift_id}).mappings().first()
    return dict(row) if row else None


def apply(s: Session, user_id: uuid.UUID, shift_id: uuid.UUID, shared: dict, source: str = "self",
          match_reason: str = "") -> Application:
    info = visible_shift(s, shift_id)
    if not info or info["shift_status"] not in ("open", "full"):
        raise DomainError("not_available", "This shift isn't open to you.", 404)
    # REQ-MKT-006: a full shift still takes applications, but they join the waitlist in arrival order
    status = "waitlisted" if info["shift_status"] == "full" else "submitted"
    app = Application(agency_id=info["agency_id"], shift_id=shift_id, user_id=user_id, status=status,
                      source=source, shared_profile=shared, match_reason=match_reason)
    s.add(app)
    try:
        s.flush()
    except IntegrityError as e:
        s.rollback()
        raise DomainError("duplicate", "You already have an active application for this shift.", 409) from e
    actor = Actor(f"user:{user_id}" if source != "assistant" else f"assistant:{user_id}", user_id)
    _transition(s, agency_id=app.agency_id, user_id=user_id, entity="application", entity_id=app.id, frm="none",
                to=status, actor=actor)
    emit(s, type="ApplicationSubmitted", actor_scope=f"personal:{user_id}", to_scope=f"agency:{app.agency_id}",
         subject=f"application:{app.id}", correlation_id=f"shift:{shift_id}",
         payload={"application_id": str(app.id), "shift_id": str(shift_id)}, dedupe_key=f"applied:{app.id}")
    return app


def withdraw(s: Session, user_id: uuid.UUID, application_id: uuid.UUID) -> Application:
    app = s.get(Application, application_id)
    if not app or app.user_id != user_id:
        raise DomainError("not_found", "Application not found.", 404)
    if app.status not in ("submitted", "shortlisted", "offered", "waitlisted"):
        raise DomainError("bad_state", f"An application that is {app.status} cannot be withdrawn.", 409)
    offer = s.execute(select(Offer).where(Offer.application_id == app.id, Offer.status == "open")).scalar_one_or_none()
    if offer:
        offer.status = "withdrawn"
    _transition(s, agency_id=app.agency_id, user_id=user_id, entity="application", entity_id=app.id, frm=app.status,
                to="withdrawn", actor=Actor(f"user:{user_id}", user_id))
    app.status, app.updated_at = "withdrawn", now(s)
    return app


def offer_hours(s: Session, agency_id: uuid.UUID) -> int:
    """How long an offer stays open for this NGO: the default, or what its admin accepted from the learning loop
    (ADR-030, REQ-LRN-006). Read from the NGO's versioned learning state; never above the default's bounds."""
    st = s.get(LearningState, agency_id)
    hours = (st.config or {}).get("offer_expiry_hours") if st else None
    return int(hours) if isinstance(hours, int) and 1 <= hours <= DEFAULT_OFFER_HOURS else DEFAULT_OFFER_HOURS


def make_offer(s: Session, application_id: uuid.UUID, actor: Actor, hours: int | None = None) -> Offer:
    app = s.execute(select(Application).where(Application.id == application_id).with_for_update()).scalar_one_or_none()
    if not app:
        raise DomainError("not_found", "Application not found.", 404)
    if app.status not in ("submitted", "shortlisted", "waitlisted"):
        raise DomainError("bad_state", f"Cannot offer a seat on an application that is {app.status}.", 409)
    shift = s.get(Shift, app.shift_id)
    if shift.status not in ("open",):
        raise DomainError("shift_full", "This shift has no open seats.", 409)
    hours = hours or offer_hours(s, app.agency_id)
    offer = Offer(agency_id=app.agency_id, application_id=app.id, shift_id=app.shift_id, user_id=app.user_id,
                  status="open", expires_at=min(now(s) + timedelta(hours=hours), shift.starts_at))
    s.add(offer)
    s.flush()
    _transition(s, agency_id=app.agency_id, user_id=app.user_id, entity="application", entity_id=app.id,
                frm=app.status, to="offered", actor=actor)
    app.status, app.updated_at = "offered", now(s)
    emit(s, type="InvitationOffered", actor_scope=f"agency:{app.agency_id}", to_scope=f"personal:{app.user_id}",
         subject=f"offer:{offer.id}", correlation_id=f"shift:{app.shift_id}",
         payload={"offer_id": str(offer.id), "shift_id": str(app.shift_id)}, dedupe_key=f"offer:{offer.id}")
    return offer


def _overlaps(s: Session, start: datetime, end: datetime, exclude: uuid.UUID | None = None) -> list[dict]:
    rows = s.execute(text("select * from my_calendar() where status = 'confirmed' and starts_at < :e and ends_at > :s"),
                     {"s": start, "e": end}).mappings().all()
    return [dict(r) for r in rows if r["commitment_id"] != exclude]


def fmt_range(a: datetime, b: datetime) -> str:
    la, lb = a.astimezone(IST), b.astimezone(IST)
    return f"{la:%a %d %b} {la:%I:%M %p}–{lb:%I:%M %p} IST".replace(" 0", " ")


def accept_offer(s: Session, user_id: uuid.UUID, offer_id: uuid.UUID, replaces: uuid.UUID | None = None
                 ) -> Commitment:
    """Accept a seat. With `replaces`, atomically swap an existing commitment (reschedule):
    the old booking is kept unless the new one fully succeeds."""
    # 1. one acceptance at a time per volunteer, across all agencies
    s.execute(text("select pg_advisory_xact_lock(hashtext(:k))"), {"k": f"volunteer:{user_id}"})
    offer = s.execute(select(Offer).where(Offer.id == offer_id).with_for_update()).scalar_one_or_none()
    if not offer or offer.user_id != user_id:
        raise DomainError("not_found", "Offer not found.", 404)
    if offer.status != "open":
        raise DomainError("offer_used", f"This offer is {offer.status}.", 409)
    if offer.expires_at <= now(s):
        offer.status = "expired"
        raise DomainError("offer_expired", "This offer has expired.", 409)
    agency = s.get(Agency, offer.agency_id)
    if agency.state != "active":
        raise DomainError("agency_inactive", "This organization can't confirm placements right now.", 409)
    # 2. lock the shift for capacity
    shift = s.execute(select(Shift).where(Shift.id == offer.shift_id).with_for_update()).scalar_one()
    taken = s.execute(select(func.count()).select_from(Commitment).where(
        Commitment.shift_id == shift.id, Commitment.status == "confirmed")).scalar()
    if shift.status in ("cancelled", "closed", "completed") or taken >= shift.capacity:
        raise DomainError("shift_full", "Sorry, this shift just filled up.", 409)
    app = s.get(Application, offer.application_id)
    old = None
    if replaces:
        old = s.get(Commitment, replaces)
        if not old or old.user_id != user_id or old.status != "confirmed":
            raise DomainError("bad_state", "The commitment to replace is not active.", 409)
    commitment = Commitment(agency_id=offer.agency_id, shift_id=shift.id, user_id=user_id, application_id=app.id)
    s.add(commitment)
    s.flush()
    # 3. claim the time privately; the database refuses overlaps
    with s.begin_nested():  # savepoint so a refused claim doesn't poison the transaction
        if old:
            s.execute(text("select sched_release(:c)"), {"c": old.id})
        ok = s.execute(text("select sched_claim(:u, :a, :b, :c)"),
                       {"u": user_id, "a": shift.starts_at, "b": shift.ends_at, "c": commitment.id}).scalar()
        if not ok:
            clashes = _overlaps(s, shift.starts_at, shift.ends_at, exclude=replaces)
            raise DomainError(
                "time_conflict", "This overlaps another commitment in your calendar.", 409,
                private={"overlaps": [{"title": c["opportunity_title"], "organization": c["agency_name"],
                                       "when": fmt_range(c["starts_at"], c["ends_at"])} for c in clashes]})
    actor = Actor(f"user:{user_id}", user_id)
    offer.status, offer.consumed_at = "consumed", now(s)
    _transition(s, agency_id=app.agency_id, user_id=user_id, entity="application", entity_id=app.id, frm=app.status,
                to="accepted", actor=actor)
    app.status, app.updated_at = "accepted", now(s)
    _transition(s, agency_id=app.agency_id, user_id=user_id, entity="commitment", entity_id=commitment.id, frm="none",
                to="confirmed", actor=actor)
    if taken + 1 >= shift.capacity:
        shift.status = "full"
    if old:
        cancel_commitment(s, old.id, actor, reason="rescheduled", release=False)
    emit(s, type="CommitmentConfirmed", actor_scope=f"personal:{user_id}", to_scope=f"agency:{offer.agency_id}",
         subject=f"commitment:{commitment.id}", correlation_id=f"shift:{shift.id}",
         payload={"commitment_id": str(commitment.id), "shift_id": str(shift.id)},
         dedupe_key=f"confirmed:{commitment.id}")
    return commitment


def decline_offer(s: Session, user_id: uuid.UUID, offer_id: uuid.UUID) -> Offer:
    """The NGO learns only that the offer was declined, never why."""
    offer = s.execute(select(Offer).where(Offer.id == offer_id).with_for_update()).scalar_one_or_none()
    if not offer or offer.user_id != user_id:
        raise DomainError("not_found", "Offer not found.", 404)
    if offer.status != "open":
        raise DomainError("offer_used", f"This offer is {offer.status}.", 409)
    app = s.get(Application, offer.application_id)
    offer.status = "declined"
    _transition(s, agency_id=app.agency_id, user_id=user_id, entity="application", entity_id=app.id, frm=app.status,
                to="declined", actor=Actor(f"user:{user_id}", user_id))
    app.status, app.updated_at = "declined", now(s)
    emit(s, type="OfferDeclined", actor_scope=f"personal:{user_id}", to_scope=f"agency:{offer.agency_id}",
         subject=f"offer:{offer.id}", correlation_id=f"shift:{offer.shift_id}", payload={"offer_id": str(offer.id)},
         dedupe_key=f"declined:{offer.id}")
    return offer


def seats_to_offer(capacity: int, confirmed: int, open_offers: int) -> int:
    """How many new offers a shift can make without promising more seats than it has.

    Open offers count as promised: if 3 of 4 seats are confirmed and 1 offer is still open, the answer is 0.
    """
    return max(0, capacity - confirmed - open_offers)


def promote_from_waitlist(s: Session, shift_id: uuid.UUID) -> Offer | None:
    """REQ-SCH-007: after a seat frees up, offer it to the earliest eligible waitlisted applicant.

    Only an offer is made: the person still accepts it, and acceptance re-checks capacity and their calendar,
    so the confirmed count can never exceed capacity.
    """
    shift = s.execute(select(Shift).where(Shift.id == shift_id).with_for_update()).scalar_one()
    if shift.status != "open" or shift.starts_at <= now(s):
        return None
    confirmed = s.execute(select(func.count()).select_from(Commitment).where(
        Commitment.shift_id == shift_id, Commitment.status == "confirmed")).scalar()
    open_offers = s.execute(select(func.count()).select_from(Offer).where(
        Offer.shift_id == shift_id, Offer.status == "open")).scalar()
    if seats_to_offer(shift.capacity, confirmed, open_offers) == 0:
        return None
    nxt = s.execute(select(Application).where(Application.shift_id == shift_id, Application.status == "waitlisted")
                    .order_by(Application.created_at).limit(1)).scalar_one_or_none()
    if not nxt:
        return None
    return make_offer(s, nxt.id, Actor("system:waitlist", None))


def cancel_commitment(s: Session, commitment_id: uuid.UUID, actor: Actor, reason: str = "",
                      release: bool = True) -> Commitment:
    c = s.get(Commitment, commitment_id)
    if not c or c.status != "confirmed":
        raise DomainError("bad_state", "Commitment is not active.", 409)
    if actor.user_id and actor.user_id != c.user_id and actor.label.startswith("user:") and \
            s.info.get("agency_id") != c.agency_id:
        raise DomainError("forbidden", "Not your commitment.", 403)
    if release:
        s.execute(text("select sched_release(:c)"), {"c": c.id})
    c.status = "cancelled"
    _transition(s, agency_id=c.agency_id, user_id=c.user_id, entity="commitment", entity_id=c.id, frm="confirmed",
                to="cancelled", actor=actor)
    app = s.get(Application, c.application_id)
    if app and app.status == "accepted":
        app.status = "cancelled"
    shift = s.get(Shift, c.shift_id)
    if shift.status == "full":
        shift.status = "open"
    s.flush()
    promote_from_waitlist(s, c.shift_id)
    emit(s, type="CommitmentCancelled", actor_scope=(f"personal:{c.user_id}" if actor.label.startswith(("user:",
         "assistant:")) and actor.user_id == c.user_id else f"agency:{c.agency_id}"),
         to_scope=f"agency:{c.agency_id}", subject=f"commitment:{c.id}", correlation_id=f"shift:{c.shift_id}",
         payload={"commitment_id": str(c.id), "shift_id": str(c.shift_id), "user_id": str(c.user_id),
                  "reason_public": reason
                  if reason in ("left organization", "rescheduled") else ""},
         dedupe_key=f"cancelled:{c.id}")
    return c


# ---------------------------------------------------------------- attendance & verified service


def verify_attendance(s: Session, commitment_id: uuid.UUID, present: bool, actor: Actor,
                      minutes: int | None = None) -> Attendance:
    """Coordinator verification. Creates (or corrects) the NGO's service record."""
    c = s.get(Commitment, commitment_id)
    if not c or c.status not in ("confirmed", "completed"):
        raise DomainError("bad_state", "Only confirmed placements can be verified.", 409)
    shift = s.get(Shift, c.shift_id)
    if now(s) < shift.starts_at:
        raise DomainError("too_early", "Attendance can be verified once the shift has started.", 409)
    full = int((shift.ends_at - shift.starts_at).total_seconds() // 60)
    mins = max(0, min(full, minutes if minutes is not None else full)) if present else 0
    att = s.execute(select(Attendance).where(Attendance.commitment_id == c.id)).scalar_one_or_none()
    if att is None:
        att = Attendance(agency_id=c.agency_id, shift_id=shift.id, user_id=c.user_id, commitment_id=c.id,
                         status="present" if present else "absent", minutes=mins, recorded_by=actor.label)
        s.add(att)
        s.flush()
    else:
        att.status, att.minutes, att.recorded_by = ("present" if present else "absent"), mins, actor.label
    prev = s.execute(select(ServiceRecord).where(ServiceRecord.attendance_id == att.id,
                                                 ServiceRecord.status == "verified")).scalar_one_or_none()
    if prev:
        prev.status = "superseded"
    if present and mins > 0:
        opp = s.get(Opportunity, s.get(Shift, c.shift_id).opportunity_id)
        agency = s.get(Agency, c.agency_id)
        version = (prev.version + 1) if prev else 1
        if prev is None:
            existing = s.execute(select(func.max(ServiceRecord.version)).where(
                ServiceRecord.attendance_id == att.id)).scalar()
            version = int(existing or 0) + 1
        s.add(ServiceRecord(agency_id=c.agency_id, user_id=c.user_id, attendance_id=att.id, version=version,
                            corrects_id=prev.id if prev else None, issuer_name=agency.name, title=opp.title,
                            cause=opp.cause, skills=list(opp.skills), service_date=shift.starts_at,
                            verified_minutes=mins, status="verified", verified_by=actor.label))
        emit(s, type="CreditVerified", actor_scope=f"agency:{c.agency_id}", to_scope=f"personal:{c.user_id}",
             subject=f"attendance:{att.id}", correlation_id=f"shift:{shift.id}",
             payload={"attendance_id": str(att.id), "minutes": mins}, dedupe_key=f"credit:{att.id}:v{version}")
    from ..engine import outcomes  # local import: the engine depends on the domain, not the other way round

    mark = "present" if present else "absent"
    outcomes.record(s, agency_id=c.agency_id, signal="attended" if present else "no_show",
                    subject=f"commitment:{c.id}", dedupe_key=f"attendance:{att.id}:{mark}:{now(s).isoformat()}",
                    data={"shift_id": str(shift.id)})
    if prev and prev.verified_minutes != mins:
        n = s.execute(select(func.count()).select_from(ServiceRecord).where(ServiceRecord.attendance_id == att.id)
                      ).scalar()
        outcomes.record(s, agency_id=c.agency_id, signal="hours_corrected", value=mins - prev.verified_minutes,
                        subject=f"attendance:{att.id}", dedupe_key=f"hours:{att.id}:{n}")
    if now(s) >= shift.ends_at:
        c.status = "completed" if present else c.status
    return att


def verified_minutes_total(s: Session) -> int:
    """Visible-rows total: an NGO session gets its own records, a personal session gets the person's."""
    return int(s.execute(select(func.coalesce(func.sum(ServiceRecord.verified_minutes), 0)).where(
        ServiceRecord.status == "verified")).scalar() or 0)
