"""The outcome store: what actually happened after agents acted (ADR-030, REQ-LRN-001).

Every signal is one append-only row, scoped to one agency, attributed where possible to the run, lane and
skill version that caused it. The learning loop (later milestones) reads only this store; it never reads
people's profiles or another agency's data. Signals carry opaque subjects ("offer:<id>") and numbers, never
names, phone numbers or email addresses.

Recording never raises into the caller's work: a duplicate (same dedupe key) is silently ignored, so lanes,
event hooks and retries can call it freely.
"""

from __future__ import annotations

import uuid

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..clock import now
from ..models import OutcomeSignal

SIGNALS = frozenset({
    "offer_made",  # a volunteer was offered a place (in-app always; email if they opted in)
    "shift_filled",  # a shift reached capacity; value = hours from publishing to full
    "message_queued",  # an agent message entered the outbox (skill and version attached)
    "offer_accepted",  # a reply: the volunteer confirmed
    "offer_declined",  # a reply: the volunteer said no
    "offer_expired",  # no reply in time
    "cancellation",  # a confirmed place was cancelled (by the volunteer or the NGO)
    "no_show",  # confirmed, recorded absent
    "attended",  # confirmed, recorded present
    "hours_corrected",  # verified hours changed after first verification
    "steward_denial",  # an agent action was refused by policy
    "suggestion_accepted", "suggestion_edited", "suggestion_dismissed",  # owners' answers to suggestions
    "draft_edited",  # a coordinator rewrote agent wording (NGO skill version saved by hand)
    "latency_ms",  # model call latency
    "cost_inr",  # model call cost
})
PRIVATE_KEYS = frozenset({"name", "display_name", "phone", "email", "address", "to", "to_user", "body", "reason"})


class OutcomeError(ValueError):
    pass


def record(s: Session, *, agency_id: uuid.UUID, signal: str, dedupe_key: str, value: float = 1.0, run_id=None,
           task_id=None, lane: str = "", skill_id: str = "", skill_version: int = 0, subject: str = "",
           data: dict | None = None) -> None:
    if signal not in SIGNALS:
        raise OutcomeError(f"Unknown outcome signal '{signal}'.")
    data = dict(data or {})
    leaked = sorted(set(data) & PRIVATE_KEYS)
    if leaked:
        raise OutcomeError(f"Outcome data may not carry personal fields: {', '.join(leaked)}.")
    stmt = insert(OutcomeSignal).values(
        agency_id=agency_id, run_id=run_id, task_id=task_id, lane=lane, signal=signal, value=float(value),
        skill_id=skill_id or "", skill_version=int(skill_version or 0), subject=subject, dedupe_key=dedupe_key,
        data=data, at=now(s)).on_conflict_do_nothing(index_elements=["dedupe_key"])
    s.execute(stmt)


def message_for(s: Session, subject: str) -> OutcomeSignal | None:
    """The agent message that a reply answers, so the reply is credited to that run and skill version."""
    return s.execute(select(OutcomeSignal).where(OutcomeSignal.signal == "message_queued",
                                                 OutcomeSignal.subject == subject)
                     .order_by(OutcomeSignal.id).limit(1)).scalar_one_or_none()


def record_reply(s: Session, *, agency_id: uuid.UUID, signal: str, subject: str, dedupe_key: str) -> None:
    """A reply to an agent message (accepted, declined, expired), attributed to the message that caused it."""
    msg = message_for(s, subject)
    record(s, agency_id=agency_id, signal=signal, subject=subject, dedupe_key=dedupe_key,
           run_id=msg.run_id if msg else None, task_id=msg.task_id if msg else None,
           lane=msg.lane if msg else "", skill_id=msg.skill_id if msg else "",
           skill_version=msg.skill_version if msg else 0)


def skill_summary(s: Session) -> list[dict]:
    """Per skill version, in the caller's scope: messages sent, replies and rates. Rates need a reply sample;
    with fewer than 5 messages they are reported as None rather than as a misleading percentage."""
    msgs = select(OutcomeSignal.subject, OutcomeSignal.skill_id, OutcomeSignal.skill_version).where(
        OutcomeSignal.signal == "message_queued").subquery()
    reply = select(OutcomeSignal.subject, OutcomeSignal.signal).where(
        OutcomeSignal.signal.in_(["offer_accepted", "offer_declined"])).subquery()
    rows = s.execute(
        select(msgs.c.skill_id, msgs.c.skill_version, func.count(func.distinct(msgs.c.subject)),
               func.count(func.distinct(case((reply.c.signal.isnot(None), reply.c.subject)))),
               func.count(func.distinct(case((reply.c.signal == "offer_accepted", reply.c.subject)))))
        .select_from(msgs.outerjoin(reply, reply.c.subject == msgs.c.subject))
        .group_by(msgs.c.skill_id, msgs.c.skill_version).order_by(msgs.c.skill_id, msgs.c.skill_version)).all()
    out = []
    for skill_id, version, sent, replied, accepted in rows:
        enough = sent >= 5
        out.append({"skill": skill_id, "version": version, "messages": sent, "replies": replied,
                    "accepted": accepted, "reply_rate": round(replied / sent, 3) if enough else None,
                    "confirmation_rate": round(accepted / sent, 3) if enough else None})
    return out


def counts(s: Session, run_id: uuid.UUID | None = None) -> dict[str, float]:
    q = select(OutcomeSignal.signal, func.count(), func.sum(OutcomeSignal.value)).group_by(OutcomeSignal.signal)
    if run_id:
        q = q.where(OutcomeSignal.run_id == run_id)
    out: dict[str, float] = {}
    for signal, n, total in s.execute(q).all():
        out[signal] = round(float(total), 4) if signal in ("latency_ms", "cost_inr") else int(n)
    return out
