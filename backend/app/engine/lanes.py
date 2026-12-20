"""Lane handlers (Milestone 1 set).

A handler is called by the worker when its task is due. It walks the common
lifecycle (observe → plan → authorize → execute → validate → reconcile →
report) as far as it can, then records *when it wants to be woken* and
returns. It never sleeps or waits inside the process. That's what makes the
work durable: close the browser, restart the worker, and it carries on from
the database.

Facts (who is confirmed, whether an email was accepted by the provider) come
from database records or provider evidence, never from a model.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..domain import placement as P
from ..models import (
    Agency,
    Application,
    Commitment,
    ConsentGrant,
    LaneTask,
    Membership,
    Notification,
    Offer,
    Opportunity,
    Outbox,
    Shift,
    VolunteerProfile,
    WorkflowRun,
)
from . import ai_config, ai_gateway, booking, broker, lifecycle, skills, steward, suggestions
from .actions import propose, request_decision
from .timeline import log


@dataclass
class Ctx:
    s: Session
    task: LaneTask
    run: WorkflowRun | None
    now: datetime
    lap: lifecycle.Pass | None = field(default=None)

    def __post_init__(self) -> None:
        self.lap = lifecycle.begin(self.task, self.now)

    def step(self, name: str) -> None:
        lifecycle.advance(self.task, self.lap, name, self.now)

    def finish(self) -> None:
        lifecycle.finish(self.task, self.lap)

    def say(self, kind: str, message: str, **data) -> None:
        log(self.s, kind, message, task=self.task, data=data)

    def wait(self, status: str, until: datetime | None, message: str = "") -> None:
        lifecycle.check_wait(status)
        self.task.status, self.task.next_wake_at = status, until
        if message and self.task.state.get("_last_wait") != message:
            self.task.state = {**self.task.state, "_last_wait": message}
            self.say("waiting", message)

    def done(self, message: str, **evidence) -> None:
        self.step("report")
        self.task.status, self.task.next_wake_at = "completed", None
        if evidence:
            self.task.evidence = [*self.task.evidence, {"at": self.now.isoformat(), **evidence}]
        self.say("completed", message, **evidence)

    def evidence(self, **ev) -> None:
        self.task.evidence = [*self.task.evidence, {"at": self.now.isoformat(), **ev}]


def wake(s: Session, run_id, key: str) -> None:
    t = s.execute(select(LaneTask).where(LaneTask.run_id == run_id, LaneTask.key == key)).scalar_one_or_none()
    if t and t.status not in ("completed", "cancelled", "failed", "paused"):
        if t.status != "running":
            t.status = "pending"
        t.next_wake_at = now(s)


def fmt_ist(dt: datetime) -> str:
    return dt.astimezone(IST).strftime("%a %d %b, %I:%M %p IST")


# ------------------------------------------------------------------ NGO: recruitment


def _marketplace_scope(shift: Shift, n: int) -> dict:
    return {"kind": "invite_marketplace", "shift_id": str(shift.id), "shift_version": shift.version, "max_invites": n}


def lane_recruit(c: Ctx) -> None:
    """Fill the shift: offer seats to eligible applicants (if auto), invite eligible members, and ask a
    person before reaching marketplace volunteers who are not members (out of default authority)."""
    s = c.s
    shift = s.get(Shift, uuid.UUID(c.task.input["shift_id"]))
    opp = s.get(Opportunity, shift.opportunity_id)
    actor = P.Actor("agent:recruitment")
    c.step("observe")
    if c.now >= shift.starts_at or shift.status in ("cancelled", "closed", "completed"):
        c.done(f"Recruitment closed ({'shift started' if c.now >= shift.starts_at else shift.status}).",
               confirmed=_confirmed(s, shift.id))
        return
    confirmed = _confirmed(s, shift.id)
    open_offers = s.execute(select(func.count()).select_from(Offer).where(
        Offer.shift_id == shift.id, Offer.status == "open")).scalar()
    remaining = shift.capacity - confirmed - open_offers
    if remaining <= 0:
        msg = (f"Fully staffed ({confirmed}/{shift.capacity})." if confirmed >= shift.capacity else
               f"{confirmed}/{shift.capacity} confirmed; waiting for {open_offers} invitation response(s).")
        c.wait("waiting_participant", None, msg)
        return

    c.step("plan")
    offered = 0
    # 1. applicants first (they asked to join) when the opportunity lets the agent offer seats
    if opp.offer_policy == "auto":
        apps = s.execute(select(Application).where(Application.shift_id == shift.id,
                                                   Application.status == "submitted")
                         .order_by(Application.created_at)).scalars().all()
        for app in apps[:remaining]:
            c.step("authorize")
            v = steward.evaluate(s, steward.ActionRequest(agency_id=shift.agency_id, connector_id="seva",
                                                          action="make_offer", lane="recruitment"))
            if v.allowed:
                c.step("execute")
                P.make_offer(s, app.id, actor)
                offered += 1
        remaining -= offered

    # 2. invite eligible members (within default authority)
    if remaining > 0:
        c.step("plan")
        cands = broker.match(shift.id, include_marketplace=True)
        members = [x for x in cands if x.member]
        market = [x for x in cands if not x.member]
        c.step("authorize")
        v = steward.evaluate(s, steward.ActionRequest(agency_id=shift.agency_id, connector_id="seva",
                                                      action="invite_members", lane="recruitment"))
        if v.allowed and members[:remaining]:
            c.step("execute")
            for cand in members[:remaining]:
                _invite(s, shift, cand, actor)
                offered += 1
            remaining -= min(remaining, len(members))
        c.task.policy_basis = f"v{v.policy_version} {v.rule}: {v.reason}"

        # 3. still short and opted-in marketplace volunteers exist → out of scope by default → ask once
        if remaining > 0 and market:
            n = min(remaining, len(market))
            scope = _marketplace_scope(shift, n)
            c.step("authorize")
            v2 = steward.evaluate(s, steward.ActionRequest(agency_id=shift.agency_id, connector_id="seva",
                                                           action="invite_marketplace", lane="recruitment"))
            approval = steward.find_approval(s, shift.agency_id, scope) if not v2.allowed else None
            if v2.allowed or approval:
                if approval:
                    approval.used_at = c.now
                    c.say("authorized", f"Inviting {n} marketplace volunteer(s): one-time approval by "
                                        f"{approval.decided_by}.", decision_id=str(approval.id))
                c.step("execute")
                for cand in market[:n]:
                    _invite(s, shift, cand, actor)
                    offered += 1
            else:
                prior = s.execute(select(steward.Decision).where(
                    steward.Decision.scope_hash == steward.scope_hash(scope))).scalars().first()
                if prior and prior.status == "resolved" and prior.choice == "refuse":
                    _validate_offers(c, shift, open_offers, offered)
                    c.wait("waiting_participant", None,
                           "Reaching non-members was declined; continuing with members only.")
                    if offered:
                        wake(s, c.run.id, "invite")
                    return
                request_decision(
                    s, task=c.task, agency_id=shift.agency_id, kind="invite_marketplace",
                    title=f"Invite {n} marketplace volunteer(s) who are not members to '{opp.title}'?",
                    explanation=(f"{confirmed} of {shift.capacity} places are filled and every eligible member has "
                                 f"been invited. {len(market)} volunteer(s) outside your membership opted in to "
                                 "discovery and fit this shift. Contacting non-members is outside the agent's "
                                 "current authority."),
                    tried=["Invited every eligible member", "Offered seats to eligible applicants"],
                    affected=f"Up to {n} people (identities shared only if they accept)",
                    options=[{"id": "approve", "label": f"Invite {n} for this shift only",
                              "consequence": "One-time; does not change your standing policy."},
                             {"id": "refuse", "label": "Members only",
                              "consequence": f"Proceed with {confirmed + open_offers + offered} filled or invited."}],
                    scope=scope)
                _validate_offers(c, shift, open_offers, offered)
                c.wait("waiting_human", None, "Waiting for one decision; other work continues.")
                if offered:
                    wake(s, c.run.id, "invite")
                return

    _validate_offers(c, shift, open_offers, offered)
    c.step("report")
    if offered:
        c.say("invited", f"Offered {offered} seat(s); invitations handed to Communications.", count=offered)
        c.evidence(offers_made=offered)
        wake(s, c.run.id, "invite")
    c.wait("waiting_participant", None,
           f"{_confirmed(s, shift.id)}/{shift.capacity} confirmed; waiting for responses.")


def _validate_offers(c: Ctx, shift: Shift, before: int, offered: int) -> None:
    """Validate against the authoritative records: every seat we offered is an open Offer row."""
    if not c.lap.executed:
        return
    c.step("validate")
    now_open = c.s.execute(select(func.count()).select_from(Offer).where(
        Offer.shift_id == shift.id, Offer.status == "open")).scalar()
    if now_open < before + offered:
        raise lifecycle.LifecycleError(f"Expected {before + offered} open offers, found {now_open}.")
    c.evidence(validated="offers", open_offers=now_open)


def _validate_outbox(c: Ctx, keys: list[str]) -> None:
    """Validate against the outbox: every action we queued this pass has its row (by idempotency key)."""
    if not c.lap.executed:
        return
    c.step("validate")
    found = set(c.s.execute(select(Outbox.idempotency_key).where(Outbox.idempotency_key.in_(keys))).scalars())
    missing = [k for k in keys if k not in found]
    if missing:
        raise lifecycle.LifecycleError(f"Queued actions missing from the outbox: {', '.join(missing)}.")
    c.evidence(validated="outbox", keys=len(keys))


def _confirmed(s: Session, shift_id) -> int:
    return int(s.execute(select(func.count()).select_from(Commitment).where(
        Commitment.shift_id == shift_id, Commitment.status == "confirmed")).scalar() or 0)


def _invite(s: Session, shift: Shift, cand: broker.Candidate, actor: P.Actor) -> None:
    """An invitation = an application created on the volunteer's behalf + an open offer. The volunteer
    opts in by accepting. Non-members stay anonymous to the NGO until they accept."""
    m = s.execute(select(Membership).where(Membership.user_id == cand.user_id,
                                           Membership.agency_id == shift.agency_id)).scalar_one_or_none()
    shared = m.shared_profile if m else {"display_name": "Marketplace volunteer (shared on acceptance)"}
    app = Application(agency_id=shift.agency_id, shift_id=shift.id, user_id=cand.user_id, status="submitted",
                      source="invitation", shared_profile=shared, match_reason=cand.reason)
    s.add(app)
    s.flush()
    P._transition(s, agency_id=shift.agency_id, user_id=cand.user_id, entity="application", entity_id=app.id,
                  frm="none", to="submitted", actor=actor)
    P.make_offer(s, app.id, actor)


# ------------------------------------------------------------------ NGO: communications


def _audience(s: Session, agency_id, user_id, shared: dict, member: bool) -> tuple[str, str]:
    """(audience, language) from what the NGO may see: membership, past commitments, shared languages."""
    langs = [x for x in (shared or {}).get("languages", []) if x in skills.LANGUAGES]
    language = langs[0] if langs else "kn"  # Shivamogga default; Kannada email always carries English too
    served = s.execute(select(func.count()).select_from(Commitment).where(
        Commitment.agency_id == agency_id, Commitment.user_id == user_id,
        Commitment.status.in_(["confirmed", "completed"]))).scalar()
    return ("student_volunteer" if member and served else "first_time_helper"), language


def lane_invite(c: Ctx) -> None:
    """Email each new offer (opt-in only) using the volunteer-invitation skill, adapted to the person's
    audience and language. The in-app notification is always delivered by the broker."""
    s = c.s
    shift = s.get(Shift, uuid.UUID(c.task.input["shift_id"]))
    opp = s.get(Opportunity, shift.opportunity_id)
    agency = s.get(Agency, shift.agency_id)
    if c.now >= shift.starts_at:
        c.done("Invitation window closed at shift start.")
        return
    c.step("observe")
    offers = s.execute(select(Offer).where(Offer.shift_id == shift.id, Offer.status == "open")).scalars().all()
    pending = [o for o in offers if not s.execute(select(Outbox.id).where(
        Outbox.idempotency_key == f"offer:{o.id}:email")).first()]
    if not pending:
        c.wait("waiting_participant", None, "")
        return
    facts = {"agency": agency.name, "title": opp.title, "when": fmt_ist(shift.starts_at), "where": opp.area}
    queued = skipped = 0
    keys: list[str] = []
    for o in pending:
        c.step("authorize")
        consent = s.execute(select(ConsentGrant.id).where(
            ConsentGrant.user_id == o.user_id, ConsentGrant.purpose == "contact", ConsentGrant.channel == "email",
            ConsentGrant.revoked_at.is_(None), ConsentGrant.agency_id == shift.agency_id)).first()
        if not consent:
            # In-app only. Email goes from the NGO's own mailbox, which would reveal the address to the NGO,
            # so it requires the person's opt-in for *this* NGO.
            skipped += 1
            continue
        app = s.get(Application, o.application_id)
        member = s.execute(select(Membership.id).where(Membership.user_id == o.user_id,
                                                       Membership.agency_id == shift.agency_id)).first() is not None
        audience, language = _audience(s, shift.agency_id, o.user_id, app.shared_profile, member)
        c.step("plan")
        variant = f"{audience}|{language}|email"
        drafts = dict(c.task.state.get("drafts", {}))
        if variant not in drafts:
            d = skills.draft(s, skill_id="volunteer_invitation", audience=audience, language=language,
                             channel="email", facts=facts, lane="communications", agency_id=shift.agency_id,
                             run=c.run, task=c.task, audience_public=not member)
            drafts[variant] = {"text": d.text, "ref": d.ref()}
            c.task.state = {**c.task.state, "drafts": drafts}
            c.task.ai_used = d.trace
            c.say("drafted", f"Drafted invitation with skill {d.skill_id} v{d.version} for {audience.replace('_', ' ')}"
                             f" ({language}, email) using {d.trace.get('provider')} / {d.trace.get('model')}"
                             f"{' (template)' if d.source == 'template' else ''}.", **d.ref())
        draft = drafts[variant]
        name = (app.shared_profile or {}).get("display_name", "there").split(" (")[0]
        c.step("authorize")
        p = propose(s, task=c.task, category="email", action="send_message",
                    payload={"to_user": str(o.user_id), "subject": f"Invitation: {opp.title}",
                             "body": skills.fill(draft["text"], {"name": name, "role": "volunteer"}),
                             "offer_id": str(o.id)},
                    key=f"offer:{o.id}:email", subject_user_id=o.user_id, consent_ok=True, is_message=True,
                    skill=draft["ref"], facts=facts, audience_public=not member)
        if p.outcome in ("queued", "exists"):
            if p.outcome == "queued":
                c.step("execute")
            queued += 1
            keys.append(f"offer:{o.id}:email")
            lifecycle.record_action_key(c.task, f"offer:{o.id}:email")
        elif p.outcome == "review":
            _validate_outbox(c, keys)
            return  # the after-hooks paused this lane and raised a review item
        elif p.outcome in ("no_connector", "defer", "ask", "deny"):
            _validate_outbox(c, keys)
            c.wait("waiting_provider" if p.outcome not in ("ask", "deny") else "waiting_human", p.defer_until,
                   f"Invitation emails paused: {p.reason}")
            return
    _validate_outbox(c, keys)
    _reconcile_outbox(c)
    c.step("report")
    if queued:
        c.say("queued", f"Queued {queued} invitation email(s) in the outbox"
                        + (f"; {skipped} in-app only (no email opt-in)." if skipped else "."), count=queued)
        c.evidence(emails_queued=queued, in_app_only=skipped)
    c.wait("waiting_participant", None, "")


def _reconcile_outbox(c: Ctx) -> None:
    """Compare what this lane meant to send with what the outbox says happened; note drift as evidence."""
    keys = (c.task.state or {}).get("_action_keys", [])
    if not keys:
        return
    c.step("reconcile")
    rows = c.s.execute(select(Outbox.idempotency_key, Outbox.status).where(Outbox.idempotency_key.in_(keys))).all()
    stuck = sorted(k for k, st in rows if st in ("dead", "cancelled", "blocked"))
    if stuck and (c.task.state or {}).get("_stuck") != stuck:
        c.task.state = {**c.task.state, "_stuck": stuck}
        c.evidence(reconciled="outbox", not_delivered=len(stuck))
        c.say("reconciled", f"{len(stuck)} invitation(s) were not delivered; see Needs review or Outgoing messages.")


# ------------------------------------------------------------------ NGO: scheduling


def lane_schedule(c: Ctx) -> None:
    """Book the shift on the NGO's calendar. The time counts as confirmed only with booking evidence
    (an accepted outbox row plus its receipt); until then every screen shows it as proposed."""
    s = c.s
    shift = s.get(Shift, uuid.UUID(c.task.input["shift_id"]))
    opp = s.get(Opportunity, shift.opportunity_id)
    if c.now >= shift.starts_at or shift.status in ("cancelled", "completed"):
        c.done("Scheduling window closed.")
        return
    c.step("observe")
    st = booking.status(s, shift)
    if st["state"] == "confirmed":
        c.step("validate")
        c.done("Booked on the calendar; the provider's receipt is the evidence.", validated="booking",
               provider_ref=st["provider_ref"], verified_by=st["verified_by"])
        return
    if st["state"] == "failed":
        c.step("report")
        c.wait("waiting_human", None, "The calendar booking failed; see Needs review. The time stays proposed.")
        return
    if st["state"] == "proposed":
        c.wait("waiting_provider", None, "Waiting for the calendar to confirm the booking.")
        return
    c.step("plan")
    payload = {"title": opp.title, "starts_at": shift.starts_at.isoformat(), "ends_at": shift.ends_at.isoformat(),
               "where": opp.area, "shift_id": str(shift.id), "shift_version": shift.version}
    c.step("authorize")
    k = booking.key(shift)
    p = propose(s, task=c.task, category="calendar", action="create_event", payload=payload, key=k)
    if p.outcome not in ("queued", "exists"):
        c.wait("waiting_provider" if p.outcome in ("no_connector", "defer") else "waiting_human", p.defer_until,
               f"Calendar booking paused: {p.reason}")
        return
    if p.outcome == "queued":
        c.step("execute")
    lifecycle.record_action_key(c.task, k)
    _validate_outbox(c, [k])
    c.step("report")
    c.say("queued", f"Proposed {fmt_ist(shift.starts_at)} on the calendar; not confirmed until the provider's receipt.")
    c.wait("waiting_provider", None, "Waiting for the calendar to confirm the booking.")


# ------------------------------------------------------------------ NGO: manager oversight


def lane_oversee(c: Ctx) -> None:
    s = c.s
    shift = s.get(Shift, uuid.UUID(c.task.input["shift_id"]))
    c.step("observe")
    if c.now >= shift.starts_at or shift.status in ("cancelled", "completed"):
        others = s.execute(select(LaneTask).where(LaneTask.run_id == c.run.id, LaneTask.key != "oversee")).scalars()
        for t in others:
            if t.status not in ("completed", "failed", "cancelled"):
                t.status, t.next_wake_at = "completed", None
        c.run.status = "completed"
        # the Manager looks back at this NGO's evidence once per finished run (ADR-021)
        made = [r for r in suggestions.sweep(s, c.run.agency_id) if r.status == "pending"]
        if made:
            c.say("suggested", f"{len(made)} suggestion(s) for the lane owners to review.")
        c.done(f"Objective window closed: {_confirmed(s, shift.id)}/{shift.capacity} confirmed.")
        return
    c.step("reconcile")
    failed = s.execute(select(LaneTask).where(LaneTask.run_id == c.run.id, LaneTask.status == "failed")).scalars()
    for t in failed:
        request_decision(s, task=t, agency_id=shift.agency_id, kind="lane_failed",
                         title=f"The {t.lane} lane could not finish", explanation=t.last_error or "Retries exhausted.",
                         tried=[f"{t.attempt} attempts"], affected="Only this part of the work",
                         options=[{"id": "approve", "label": "Retry once"}, {"id": "refuse", "label": "Skip"}],
                         scope={"kind": "lane_failed", "task": str(t.id), "attempt": t.attempt})
    c.step("report")
    c.wait("waiting_participant", shift.starts_at, "")


# ------------------------------------------------------------------ personal assistant


def lane_assist(c: Ctx) -> None:
    """The volunteer's own assistant. Runs in the *personal* scope with a personal or platform model
    profile. It recommends; it never accepts on the person's behalf (project decision)."""
    s, user_id = c.s, c.task.user_id
    offer = s.get(Offer, uuid.UUID(c.task.input["offer_id"]))
    if not offer or offer.status != "open":
        c.done("Offer no longer open; nothing to do.")
        return
    info = s.execute(text("select * from discover_shifts() where shift_id = :i"), {"i": offer.shift_id}
                     ).mappings().first()
    if not info:
        c.done("Shift is no longer visible to you.")
        return
    c.step("observe")
    free = s.execute(text("select sched_is_free(:u, :a, :b)"),
                     {"u": user_id, "a": info["starts_at"], "b": info["ends_at"]}).scalar()
    profile = s.get(VolunteerProfile, user_id)
    clashes = [] if free else s.execute(text(
        "select agency_name, opportunity_title, starts_at, ends_at from my_calendar() "
        "where status='confirmed' and starts_at < :e and ends_at > :s"),
        {"s": info["starts_at"], "e": info["ends_at"]}).mappings().all()
    week_start = info["starts_at"] - timedelta(days=info["starts_at"].astimezone(IST).weekday())
    hours = s.execute(text("select coalesce(sum(extract(epoch from ends_at - starts_at))/3600, 0) from my_calendar() "
                           "where status='confirmed' and starts_at >= :a and starts_at < :b"),
                      {"a": week_start, "b": week_start + timedelta(days=7)}).scalar()
    new_hours = (info["ends_at"] - info["starts_at"]).total_seconds() / 3600
    over = profile.weekly_hour_limit and float(hours) + new_hours > profile.weekly_hour_limit
    c.step("plan")
    if clashes:
        cl = clashes[0]
        advice = (f"This overlaps your {P.fmt_range(cl['starts_at'], cl['ends_at'])} commitment "
                  f"({cl['opportunity_title']}, {cl['agency_name']}). Seva won't let both be confirmed. "
                  f"You could decline and look for a later slot. {info['agency_name']} won't be told why.")
        rec = "decline"
    elif over:
        advice = (f"Accepting would take you to {float(hours) + new_hours:.0f}h this week, above your "
                  f"{profile.weekly_hour_limit}h limit.")
        rec = "consider"
    else:
        advice = f"Fits your calendar and availability ({fmt_ist(info['starts_at'])})."
        rec = "accept"
    cfg = ai_config.personal_profile(s, user_id, profile.assistant_ai)
    text_, trace = ai_gateway.generate(
        s, agency_id=None, user_id=user_id, run=None, task=c.task, lane="personal_assistant",
        purpose="assistant_recommendation",
        messages=[{"role": "system", "content": "Summarise the recommendation in one friendly sentence."},
                  {"role": "user", "content": f"Recommendation: {rec}. Opportunity: {info['title']}."}],
        vars={"prompt": f"{rec}: {info['title']}"}, fallback_text=advice, config=cfg)
    c.task.ai_used = trace
    c.step("report")
    if not s.execute(select(Notification.id).where(Notification.dedupe_key == f"assist:{offer.id}")).first():
        s.add(Notification(user_id=user_id, kind="assistant", title=f"Assistant: {info['title']}", body=advice,
                           data={"offer_id": str(offer.id), "recommendation": rec, "model": trace.get("model"),
                                 "provider": trace.get("provider")},
                           dedupe_key=f"assist:{offer.id}"))
    c.done(f"Recommended '{rec}' for an offer (private to the volunteer).", recommendation=rec)


HANDLERS: dict[str, Callable[[Ctx], None]] = {
    "recruit": lane_recruit,
    "invite": lane_invite,
    "schedule": lane_schedule,
    "oversee": lane_oversee,
    "assist": lane_assist,
}
