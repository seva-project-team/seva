"""The matching broker: a platform service that connects NGO workspaces and personal workspaces
without pooling private rosters.

* NGOs ask "who could fill this shift?" and get back opaque candidate ids plus
  a reason that never reveals private constraints ("has maths; free Saturday
  morning"), not people's calendars, other memberships or contact details.
* Typed broker events (OpportunityPublished, InvitationOffered, …) are routed
  here to the right workspace: an NGO run, or a volunteer's assistant/inbox.

The broker runs inside the worker with `bypass_rls` because it is the one
component allowed to look across workspaces; everything it hands back is
minimal. Agents themselves never read another workspace's data.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..db import session_scope
from ..models import (
    Agency,
    Application,
    BrokerEvent,
    LaneTask,
    Membership,
    Notification,
    Offer,
    Opportunity,
    Shift,
    VolunteerProfile,
)

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MAX_OFFERS_PER_WEEK = 5  # contact-frequency limit across all agencies


@dataclass
class Candidate:
    user_id: uuid.UUID  # opaque to the NGO until the person accepts and shares their profile
    member: bool
    reason: str


def _free_window(profile: VolunteerProfile, start, end) -> bool:
    ls, le = start.astimezone(IST), end.astimezone(IST)
    day = DAYS[ls.weekday()]
    for w in profile.availability or []:
        if w.get("day") == day and w.get("from", "00:00") <= f"{ls:%H:%M}" and f"{le:%H:%M}" <= w.get("to", "23:59"):
            return True
    return False


def match(shift_id: uuid.UUID, include_marketplace: bool) -> list[Candidate]:
    with session_scope(bypass_rls=True) as s:
        shift = s.get(Shift, shift_id)
        opp = s.get(Opportunity, shift.opportunity_id)
        taken = set(s.execute(select(Application.user_id).where(Application.shift_id == shift_id)).scalars())
        members = {m.user_id: m for m in s.execute(select(Membership).where(
            Membership.agency_id == shift.agency_id, Membership.status == "active")).scalars()}
        week = now(s) - timedelta(days=7)
        out: list[Candidate] = []
        for p in s.execute(select(VolunteerProfile).order_by(VolunteerProfile.display_name)).scalars():
            m = members.get(p.user_id)
            is_member = bool(m and "volunteer" in m.roles)
            if p.user_id in taken or (m and not is_member):
                continue  # already involved, or staff-only in this NGO
            if not is_member and not (include_marketplace and p.discoverable):
                continue  # private by default: non-members are only matched if they opted in to discovery
            if opp.skills and not set(opp.skills) & set(p.skills):
                continue
            if opp.languages and not set(opp.languages) & set(p.languages):
                continue
            if opp.mode == "remote" and not p.remote_ok:
                continue
            if not _free_window(p, shift.starts_at, shift.ends_at):
                continue
            free = s.execute(text("select sched_is_free(:u, :a, :b)"),
                             {"u": p.user_id, "a": shift.starts_at, "b": shift.ends_at}).scalar()
            if not free:
                continue  # reason deliberately not recorded anywhere the NGO can see
            recent = s.execute(select(func.count()).select_from(Offer).where(
                Offer.user_id == p.user_id, Offer.created_at >= week)).scalar()
            if recent >= MAX_OFFERS_PER_WEEK:
                continue
            fit = sorted(set(opp.skills) & set(p.skills)) or ["general"]
            ls = shift.starts_at.astimezone(IST)
            part = "morning" if ls.hour < 12 else "afternoon"
            reason = f"has {', '.join(fit)}; available {DAYS[ls.weekday()].capitalize()} {part}"
            reason += "; member" if is_member else "; marketplace volunteer who opted in to discovery"
            out.append(Candidate(p.user_id, is_member, reason))
        # fairness: fewer recent offers first, members before marketplace
        def key(c: Candidate):
            n = s.execute(select(func.count()).select_from(Offer).where(Offer.user_id == c.user_id,
                                                                        Offer.created_at >= week)).scalar()
            return (not c.member, n)
        out.sort(key=key)
        return out


# ------------------------------------------------------------------ event routing


def _wake_run_task(s: Session, shift_id: str, key: str) -> None:
    t = s.execute(select(LaneTask).where(
        LaneTask.key == key, LaneTask.scope == "agency", LaneTask.input["shift_id"].astext == shift_id,
        LaneTask.status.notin_(["completed", "cancelled", "failed"]))).scalars().first()
    if t:
        if t.status != "running":
            t.status = "pending"
        t.next_wake_at = now(s)


def _notify(s: Session, user_id, kind: str, title: str, body: str, dedupe: str, data: dict | None = None) -> None:
    if not s.execute(select(Notification.id).where(Notification.dedupe_key == dedupe)).first():
        s.add(Notification(user_id=user_id, kind=kind, title=title, body=body, data=data or {}, dedupe_key=dedupe))


# Event hooks (ADR-029, REQ-SKL-008): each typed event runs its registered handlers, in order. Every handler
# is idempotent (wakes, dedupe keys), so an event delivered twice still produces one unit of work.


def _start_staffing(s: Session, ev: BrokerEvent) -> None:
    """Start the staffing run for a newly published shift."""
    from .manager import start_run_for_shift  # local import: manager depends on lanes which use the broker

    start_run_for_shift(uuid.UUID(ev.payload["shift_id"]), actor="agent:manager (on publish)")


def _wake_recruitment(s: Session, ev: BrokerEvent) -> None:
    """Wake the shift's recruitment lane to fill or replace a place."""
    sh = ev.payload.get("shift_id") or ev.correlation_id.split(":")[1]
    _wake_run_task(s, sh, "recruit")


def _notify_agency_cancellation(s: Session, ev: BrokerEvent) -> None:
    """Tell the volunteer when an organization cancelled their place."""
    p = ev.payload
    if ev.actor_scope.startswith("agency:") and p.get("user_id"):
        _notify(s, uuid.UUID(p["user_id"]), "cancelled", "An organization cancelled one of your places",
                "See My calendar.", f"cancel:{ev.subject}")


def _offer_to_volunteer(s: Session, ev: BrokerEvent) -> None:
    """Notify the volunteer of an offer and wake their personal assistant."""
    user_id = uuid.UUID(ev.to_scope.split(":")[1])
    offer = s.get(Offer, uuid.UUID(ev.payload["offer_id"]))
    agency = s.get(Agency, offer.agency_id)
    opp = s.get(Opportunity, s.get(Shift, offer.shift_id).opportunity_id)
    _notify(s, user_id, "offer", f"{agency.name} offered you a place: {opp.title}",
            "Open My applications to accept or decline.", f"offer:{offer.id}", {"offer_id": str(offer.id)})
    # the volunteer's personal assistant runs in its own scope, memory and budget
    if not s.execute(select(LaneTask.id).where(LaneTask.dedupe_key == f"assist:{offer.id}")).first():
        s.add(LaneTask(scope="personal", user_id=user_id, key="assist", dedupe_key=f"assist:{offer.id}",
                       lane="personal_assistant", objective="Help the volunteer decide on a new offer",
                       input={"offer_id": str(offer.id)}, status="pending", next_wake_at=now(s)))


def _confirm_to_volunteer(s: Session, ev: BrokerEvent) -> None:
    """Tell the volunteer their place is confirmed."""
    uid = uuid.UUID(ev.actor_scope.split(":")[1])
    _notify(s, uid, "confirmed", "Your place is confirmed", "See My calendar for venue details.",
            f"confirmed:{ev.payload['commitment_id']}")


def _credit_to_volunteer(s: Session, ev: BrokerEvent) -> None:
    """Tell the volunteer their hours were verified."""
    uid = uuid.UUID(ev.to_scope.split(":")[1])
    m = ev.payload["minutes"]
    _notify(s, uid, "credit", f"{m // 60}h {m % 60}m of service verified", "Added to your Passport.", ev.dedupe_key)


def _record_reply(s: Session, ev: BrokerEvent) -> None:
    """Record the volunteer's reply in the agency's outcome store, credited to the message that asked."""
    from ..models import Commitment
    from . import outcomes

    agency_id = uuid.UUID(ev.to_scope.split(":")[1]) if ev.to_scope.startswith("agency:") else None
    if ev.type == "CommitmentConfirmed":
        c = s.get(Commitment, uuid.UUID(ev.payload["commitment_id"]))
        offer = s.execute(select(Offer).where(Offer.application_id == c.application_id)
                          .order_by(Offer.created_at.desc()).limit(1)).scalar_one_or_none()
        agency_id, subject, signal = c.agency_id, f"offer:{offer.id}" if offer else ev.subject, "offer_accepted"
    else:
        offer = s.get(Offer, uuid.UUID(ev.payload["offer_id"]))
        agency_id = agency_id or offer.agency_id
        subject = f"offer:{offer.id}"
        signal = "offer_declined" if ev.type == "OfferDeclined" else "offer_expired"
    outcomes.record_reply(s, agency_id=agency_id, signal=signal, subject=subject, dedupe_key=f"event:{ev.dedupe_key}")


def _record_offer(s: Session, ev: BrokerEvent) -> None:
    """Record that an offer was made, the first step of the volunteer funnel."""
    from . import outcomes

    offer = s.get(Offer, uuid.UUID(ev.payload["offer_id"]))
    app = s.get(Application, offer.application_id)
    outcomes.record(s, agency_id=offer.agency_id, signal="offer_made", subject=f"offer:{offer.id}",
                    dedupe_key=f"event:{ev.dedupe_key}", data={"source": app.source if app else ""})


def _record_fill(s: Session, ev: BrokerEvent) -> None:
    """When a shift becomes full, record how long it took from publishing (time to fill)."""
    from . import outcomes

    shift = s.get(Shift, uuid.UUID(ev.payload["shift_id"]))
    opp = s.get(Opportunity, shift.opportunity_id)
    if shift.status == "full" and opp.published_at:
        hours = max(0.0, (now(s) - opp.published_at).total_seconds() / 3600)
        outcomes.record(s, agency_id=shift.agency_id, signal="shift_filled", value=round(hours, 3),
                        subject=f"shift:{shift.id}", dedupe_key=f"filled:{shift.id}")


def _record_cancellation(s: Session, ev: BrokerEvent) -> None:
    """Record a cancelled place in the agency's outcome store (who cancelled, never why)."""
    from ..models import Commitment
    from . import outcomes

    c = s.get(Commitment, uuid.UUID(ev.payload["commitment_id"]))
    outcomes.record(s, agency_id=c.agency_id, signal="cancellation", subject=f"commitment:{c.id}",
                    dedupe_key=f"event:{ev.dedupe_key}",
                    data={"by": "agency" if ev.actor_scope.startswith("agency:") else "volunteer"})


EVENT_HOOKS: dict[str, tuple] = {
    "OpportunityPublished": (_start_staffing,),
    "ApplicationSubmitted": (_wake_recruitment,),
    "OfferDeclined": (_wake_recruitment, _record_reply),
    "OfferExpired": (_wake_recruitment, _record_reply),
    "CommitmentCancelled": (_wake_recruitment, _notify_agency_cancellation, _record_cancellation),
    "InvitationOffered": (_offer_to_volunteer, _record_offer),
    "CommitmentConfirmed": (_wake_recruitment, _confirm_to_volunteer, _record_reply, _record_fill),
    "CreditVerified": (_credit_to_volunteer,),
}


def route_pending(limit: int = 50) -> int:
    """Deliver pending broker events through their event hooks. Each event is handled once (status flip in
    the same transaction); the hooks themselves are idempotent, so a redelivery adds no work."""
    handled = 0
    with session_scope(bypass_rls=True) as s:
        events = s.execute(select(BrokerEvent).where(BrokerEvent.status == "pending")
                           .order_by(BrokerEvent.created_at).limit(limit).with_for_update(skip_locked=True)
                           ).scalars().all()
        for ev in events:
            for hook in EVENT_HOOKS.get(ev.type, ()):
                hook(s, ev)
            ev.status, ev.delivered_at = "delivered", now(s)
            handled += 1
    return handled
