"""Operational lanes.

Each lane handler is called by the worker when its task is due. A handler
walks the common lifecycle — observe, plan, authorize, execute, validate,
reconcile, report — but may stop early and *wait* (for a volunteer, a
provider, a person, or the clock). It never sleeps: it records when it wants
to be woken (`next_wake_at`) and returns. That is what lets a coordinator
close the browser, and lets us restart the worker at any moment.

Facts (who confirmed, whether a booking exists, verified hours) always come
from database records or provider evidence, never from a model.
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..config import get_settings
from ..connectors import registry as connectors
from ..connectors.base import ConnectorContext, ConnectorError
from ..connectors.mcp import McpClient, transport_for
from ..domain import staffing
from ..models import Agency, Attendance, Decision, Event, Invitation, Run, Task, Volunteer
from ..security import decrypt_secret
from . import ai_gateway, steward
from .actions import account_for, get_outbox, propose, request_decision
from .timeline import log


@dataclass
class Ctx:
    s: Session
    task: Task
    run: Run
    event: Event
    agency: Agency
    now: datetime

    def step(self, name: str) -> None:
        self.task.step = name

    def say(self, kind: str, message: str, **data) -> None:
        log(self.s, self.event.agency_id, kind, message, task=self.task, data=data)

    def wait(self, status: str, until: datetime | None, message: str = "") -> None:
        self.task.status = status
        self.task.next_wake_at = until
        if message:
            self.say("waiting", message)

    def done(self, message: str, **evidence) -> None:
        self.task.status = "completed"
        self.task.step = "report"
        self.task.next_wake_at = None
        if evidence:
            self.task.evidence = [*self.task.evidence, {"at": self.now.isoformat(), **evidence}]
        self.say("completed", message, **evidence)

    def evidence(self, **ev) -> None:
        self.task.evidence = [*self.task.evidence, {"at": self.now.isoformat(), **ev}]


def wake(s: Session, run_id, key: str, at: datetime | None = None) -> None:
    t = s.execute(select(Task).where(Task.run_id == run_id, Task.key == key)).scalar_one_or_none()
    if t and t.status not in ("completed", "cancelled", "failed", "paused"):
        if t.status != "running":
            t.status = "pending"
        t.next_wake_at = at or now(s)


def connector_ctx(acc) -> ConnectorContext:
    return ConnectorContext(acc.agency_id, acc.id, acc.label, list(acc.scopes or []),
                            decrypt_secret(acc.secret_encrypted), dict(acc.config or {}))


def fmt_ist(dt: datetime) -> str:
    return dt.astimezone(IST).strftime("%a %d %b, %I:%M %p IST")


# ------------------------------------------------------------------ shared: wait for an outbox action


def follow_outbox(c: Ctx, key: str, what: str, validate: Callable[[dict], tuple[bool, str]] | None = None
                  ) -> dict | None:
    """Check the outbox row for `key`. Returns provider data when sent and validated, else sets a wait."""
    ob = get_outbox(c.s, key)
    if ob is None:
        return None
    if ob.status in ("pending", "sending", "uncertain"):
        c.step("execute")
        c.wait("waiting_provider", c.now + timedelta(seconds=30), "")
        return {}
    if ob.status in ("blocked", "dead", "failed"):
        c.step("execute")
        c.wait("waiting_provider", None, f"{what} is blocked: {ob.last_error}")
        return {}
    if ob.status == "sent":
        c.step("validate")
        acc_ok = account_for(c.s, c.event.agency_id, connectors.manifest(ob.connector_id)["category"])
        adapter = connectors.adapter(ob.connector_id)
        evidence = adapter.read(connector_ctx(acc_ok), ob.provider_ref) if (adapter and acc_ok) else None
        if not evidence:
            c.wait("waiting_provider", c.now + timedelta(minutes=5),
                   f"Could not independently verify {what} ({ob.provider_ref}); will re-check.")
            return {}
        ok, why = validate(evidence) if validate else (True, "")
        if not ok:
            c.wait("waiting_human", None, f"{what} failed validation: {why}")
            return {}
        return {**evidence, "provider_ref": ob.provider_ref}
    return {}


# ------------------------------------------------------------------ scheduling


def lane_find_slot(c: Ctx) -> None:
    c.step("observe")
    acc = account_for(c.s, c.event.agency_id, "calendar")
    if not acc or acc.status != "connected":
        c.wait("waiting_provider", None, "Needs a connected calendar to find a slot. Other work continues.")
        return
    window = c.run.plan.get("schedule_window") or {}
    if not window:
        c.done("Event already has a fixed time; no slot search needed.")
        return
    c.step("plan")
    adapter = connectors.adapter(acc.connector_id)
    try:
        res = adapter.execute(connector_ctx(acc), "find_slots", {
            "window_start": window["start"], "window_end": window["end"],
            "duration_minutes": c.run.plan.get("duration_minutes", 90), "limit": 3}, f"find:{c.event.id}")
    except ConnectorError as e:
        c.task.attempt += 1
        c.wait("retry_scheduled", c.now + timedelta(seconds=10 * 2 ** c.task.attempt), f"Slot search failed: {e}")
        return
    slots = res.data.get("slots", [])
    if not slots:
        request_decision(c.s, task=c.task, event=c.event, agency_id=c.event.agency_id, kind="no_slot",
                         title="No free calendar slot next week",
                         explanation="The calendar has no free 90-minute weekday slot in the requested window.",
                         tried=["Searched weekday afternoons in the window"], affected="All speakers",
                         options=[{"id": "extend", "label": "Search the following week"},
                                  {"id": "refuse", "label": "Stop scheduling"}],
                         scope={"kind": "no_slot", "event_id": str(c.event.id), "v": c.event.version})
        c.wait("waiting_human", None, "Waiting for a person: no slot found.")
        return
    # Speakers' stated availability is compared in M3 (availability requests). For M1 we pick the first free slot.
    chosen = slots[0]
    c.event.starts_at = datetime.fromisoformat(chosen["start"])
    c.event.ends_at = datetime.fromisoformat(chosen["end"])
    c.event.deadline = c.event.starts_at - timedelta(days=1)
    c.event.version += 1
    c.done(f"Proposed slot {fmt_ist(c.event.starts_at)} (first free slot; a proposal is not a booking).",
           slots_considered=len(slots), chosen=chosen)


def lane_book_calendar(c: Ctx) -> None:
    key = f"ev:{c.event.id}:calendar:v{c.task.state.get('booked_version', c.event.version)}"
    c.task.state = {**c.task.state, "booked_version": c.task.state.get("booked_version", c.event.version)}
    c.step("observe")
    got = follow_outbox(c, key, "Calendar booking",
                        lambda ev: (ev.get("status") == "active" and ev.get("start") == c.event.starts_at.isoformat(),
                                    "booking missing or time differs"))
    if got:
        c.task.state = {**c.task.state, "booking_ref": got["provider_ref"]}
        c.done(f"Booking verified on the calendar ({got['provider_ref']}).", provider_ref=got["provider_ref"],
               verified_by="calendar read-back")
        return
    if got == {}:
        return
    c.step("authorize")
    p = propose(c.s, task=c.task, event=c.event, category="calendar", action="create_event",
                payload={"title": c.event.title, "start": c.event.starts_at.isoformat(),
                         "end": c.event.ends_at.isoformat(), "location": c.event.location}, key=key)
    _after_proposal(c, p, "calendar booking")


def _after_proposal(c: Ctx, p, what: str) -> None:
    if p.outcome in ("queued", "exists"):
        c.step("execute")
        c.wait("waiting_provider", c.now + timedelta(seconds=30), f"Queued {what} ({p.reason}).")
    elif p.outcome == "no_connector":
        c.wait("waiting_provider", None, f"{what.capitalize()} waits: {p.reason} Only this lane is affected.")
    elif p.outcome == "defer":
        c.wait("waiting_provider", p.defer_until, p.reason)
    elif p.outcome == "draft":
        c.done(f"Prepared {what} as a draft only (agency policy).", policy=c.task.policy_basis)
    elif p.outcome == "ask":
        c.wait("waiting_human", None, f"{what.capitalize()} needs approval: {p.reason}")
    else:
        c.task.status = "failed"
        c.task.last_error = p.reason
        c.say("denied", f"Steward denied {what}: {p.reason}")


# ------------------------------------------------------------------ online activities


def lane_create_meeting(c: Ctx) -> None:
    key = f"ev:{c.event.id}:meeting:v{c.task.state.get('v', c.event.version)}"
    c.task.state = {**c.task.state, "v": c.task.state.get("v", c.event.version)}
    got = follow_outbox(c, key, "Online meeting",
                        lambda ev: (str(ev.get("join_url", "")).startswith("https://"), "join link missing"))
    if got:
        c.task.state = {**c.task.state, "meeting_ref": got["provider_ref"], "join_url": got["join_url"]}
        c.done("Meeting created and join link verified (link kept private).", provider_ref=got["provider_ref"],
               verified_by="meeting read-back")
        return
    if got == {}:
        return
    p = propose(c.s, task=c.task, event=c.event, category="meetings", action="create_meeting",
                payload={"title": c.event.title, "start": c.event.starts_at.isoformat(),
                         "end": c.event.ends_at.isoformat()}, key=key)
    _after_proposal(c, p, "meeting creation")


def lane_announce(c: Ctx) -> None:
    """Send the workshop announcement (with join link) to the participant list."""
    meeting = c.s.execute(select(Task).where(Task.run_id == c.run.id, Task.key == "create_meeting")).scalar_one()
    key = f"ev:{c.event.id}:announce:v{c.event.version}"
    ob = get_outbox(c.s, key)
    if ob and ob.status == "sent":
        c.done(f"Announcement delivered to the participant list ({ob.provider_ref}).", provider_ref=ob.provider_ref)
        return
    if ob:
        follow_outbox(c, key, "Announcement")
        return
    n = c.event.participants_expected
    body = (f"Join \"{c.event.title}\" on {fmt_ist(c.event.starts_at)}. Join link: {meeting.state.get('join_url')}"
            "\n(Private link: please do not share publicly.)")
    p = propose(c.s, task=c.task, event=c.event, category="email", action="send_message",
                payload={"to": "participants-list@college.sim", "subject": f"Invitation: {c.event.title}",
                         "body": body, "list_size": n},
                key=key, audience=list(c.event.audience), recipients=n, is_message=True,
                approved_scope={"kind": "send_announcement", "event_id": str(c.event.id), "v": c.event.version,
                                "recipients": n})
    if p.outcome == "ask":
        request_decision(
            c.s, task=c.task, event=c.event, agency_id=c.event.agency_id, kind="send_announcement",
            title=f"Send the workshop announcement to {n} participants?",
            explanation=p.reason, tried=["Checked agency messaging limits"], affected=f"{n} participants",
            options=[{"id": "approve", "label": "Send once", "consequence": "Announcement goes out now."},
                     {"id": "refuse", "label": "Don't send", "consequence": "Participants are not invited."}],
            scope={"kind": "send_announcement", "event_id": str(c.event.id), "v": c.event.version, "recipients": n})
    _after_proposal(c, p, "announcement")


# ------------------------------------------------------------------ recruitment


def _audience_scope(event: Event, group: str, shortfall: int) -> dict:
    return {"kind": "extend_audience", "event_id": str(event.id), "event_version": event.version,
            "add_audience": group, "max_new_invites": shortfall}


def lane_recruit(c: Ctx) -> None:
    s, ev = c.s, c.event
    c.step("observe")
    if c.now >= ev.starts_at:
        short = {r: int(n) - staffing.confirmed(s, ev.id, r) for r, n in ev.roles.items()}
        msg = "Fully staffed at start." if not any(v > 0 for v in short.values()) else \
            f"Activity started short: {', '.join(f'{v} {r}' for r, v in short.items() if v > 0)}."
        c.done(msg, confirmed=staffing.confirmed(s, ev.id))
        return
    # lock the event row: no concurrent seat changes while we reason about counts
    s.execute(select(Event).where(Event.id == ev.id).with_for_update())
    for role in ev.roles:
        w = staffing.promote_waitlist(s, ev, role, c.now)
        if w:
            c.say("promoted", f"Promoted a waitlisted {role} to confirmed after a cancellation.",
                  invitation_id=str(w.id))

    c.step("plan")
    planned_any, shortfalls, outside_groups = 0, {}, {}
    slot = staffing.slot_for(ev.starts_at.astimezone(IST)) if ev.kind == "onsite" else None
    for role in ev.roles:
        seats = staffing.open_seats(s, ev, role)
        if seats <= 0:
            continue
        eligible, excluded = staffing.candidates(s, ev, role, slot)
        for v, why in eligible[:seats]:
            s.add(Invitation(agency_id=ev.agency_id, event_id=ev.id, volunteer_id=v.id, role=role,
                             status="planned", match_reason=why))
            v.last_invited_at = c.now
            planned_any += 1
        left = seats - min(seats, len(eligible))
        if left > 0:
            shortfalls[role] = left
            # people we could reach only by widening the audience
            skills = (ev.required_skills or {}).get(role, [])
            for v, why in excluded:
                if why.startswith("outside allowed audience") and (not skills or set(skills) <= set(v.skills)) \
                        and (not slot or slot in v.availability):
                    outside_groups.setdefault(v.audience, 0)
                    outside_groups[v.audience] += 1
    if planned_any:
        s.flush()
        c.say("matched", f"Matched {planned_any} eligible volunteers; handing invitations to Communications.",
              count=planned_any)
        c.evidence(matched=planned_any)
        wake(s, c.run.id, "invite")

    total_short = sum(shortfalls.values())
    outstanding = s.execute(select(Invitation).where(Invitation.event_id == ev.id,
                                                     Invitation.status.in_(["planned", "invited"]))).scalars().all()
    if total_short and not outstanding:
        # Pool exhausted. Can we widen the audience? Only a person may authorize that.
        c.step("authorize")
        if outside_groups:
            group = max(outside_groups, key=outside_groups.get)
            scope = _audience_scope(ev, group, total_short)
            approval = steward.find_approval(s, ev.agency_id, scope)
            if approval:
                approval.used_at = c.now
                ev.audience = [*ev.audience, group]
                ev.version += 1
                c.say("authorized", f"Audience extended to '{group}' for this activity only (one-time approval by "
                                    f"{approval.decided_by}).", decision_id=str(approval.id))
                c.wait("pending", c.now, "")
                return
            h = steward.scope_hash(scope)
            prior = s.execute(select(Decision).where(Decision.scope_hash == h)).scalar_one_or_none()
            if prior and prior.status == "resolved" and prior.choice == "refuse":
                c.wait("waiting_participant", ev.starts_at,
                       f"Audience extension was refused; continuing with {staffing.confirmed(s, ev.id)} confirmed "
                       f"(short by {total_short}). Watching for cancellations.")
                return
            request_decision(
                s, task=c.task, event=ev, agency_id=ev.agency_id, kind="extend_audience",
                title=f"Invite volunteers from '{group}' to fill {total_short} remaining place(s)?",
                explanation=(f"{staffing.confirmed(s, ev.id)} of {ev.capacity} places are confirmed and every eligible "
                             f"volunteer in the allowed audience ({', '.join(ev.audience)}) has been asked. "
                             f"'{group}' is outside this activity's current authority."),
                tried=["Invited every eligible volunteer in the allowed audience",
                       "Promoted waitlisted volunteers", "Checked for cancellations"],
                affected=f"{outside_groups[group]} volunteers in '{group}' would be eligible; up to {total_short} "
                         "would be invited.",
                options=[
                    {"id": "approve", "label": f"Extend audience to '{group}' for this activity",
                     "consequence": f"Up to {total_short} more invitations. Does not change future activities."},
                    {"id": "refuse", "label": "Keep the current audience",
                     "consequence": f"Proceed with {staffing.confirmed(s, ev.id)} people."},
                ],
                scope=scope)
            c.wait("waiting_human", None, "Waiting for one decision; other lanes keep working.")
            return
        c.wait("waiting_participant", ev.starts_at,
               f"No more eligible volunteers; short by {total_short}. Watching for cancellations.")
        return

    c.step("report")
    if not total_short and all(staffing.confirmed(s, ev.id, r) >= int(n) for r, n in ev.roles.items()):
        c.wait("waiting_participant", ev.starts_at,
               f"Fully staffed ({staffing.confirmed(s, ev.id)}/{ev.capacity}). Watching for cancellations.")
        return
    # still waiting for answers; re-check at the deadline (stall detection) or every 6 hours
    nxt = min(ev.deadline, c.now + timedelta(hours=6)) if ev.deadline > c.now else c.now + timedelta(hours=6)
    c.wait("waiting_participant", nxt,
           f"Waiting for {len(outstanding)} volunteer response(s); "
           f"{staffing.confirmed(s, ev.id)}/{ev.capacity} confirmed.")


# ------------------------------------------------------------------ communications


def _volunteer_ok(v: Volunteer) -> bool:
    return bool(v.opted_in and v.email_consent)


def lane_invite(c: Ctx) -> None:
    s, ev = c.s, c.event
    if c.now >= ev.starts_at:
        c.done("Invitation window closed at activity start.")
        return
    c.step("observe")
    planned = s.execute(select(Invitation, Volunteer).join(Volunteer, Volunteer.id == Invitation.volunteer_id)
                        .where(Invitation.event_id == ev.id, Invitation.status == "planned")
                        .order_by(Invitation.created_at)).all()
    if not planned:
        c.wait("waiting_participant", None, "")
        return
    c.step("plan")
    if "draft" not in c.task.state:
        vars = {"agency": c.agency.name, "title": ev.title, "when": fmt_ist(ev.starts_at), "where": ev.location}
        fallback = ("Namaskara {name},\n" f"{c.agency.name} invites you to \"{ev.title}\" on {vars['when']} at "
                    f"{ev.location} as {{role}}.\nReply YES or NO. You can opt out any time.")
        text, trace = ai_gateway.generate(
            s, agency_id=ev.agency_id, run=c.run, task=c.task, lane="communications", purpose="draft_invitation",
            messages=[{"role": "system", "content": "Draft a short, respectful volunteer invitation. Use {name} and "
                       "{role} placeholders. Never include contact details."},
                      {"role": "user", "content": f"Activity: {ev.title}; when: {vars['when']}; where: {ev.location}"}],
            vars=vars, fallback_text=fallback)
        c.task.state = {**c.task.state, "draft": text}
        c.task.ai_used = trace
        c.say("drafted", f"Drafted invitation with {trace.get('provider')}/{trace.get('model')} "
                         f"(effort: {trace.get('applied_effort', trace.get('effort'))}).", **trace)
    draft = c.task.state["draft"]

    c.step("authorize")
    queued = waiting = 0
    for inv, v in planned:
        key = f"ev:{ev.id}:invite:{inv.id}"
        p = propose(s, task=c.task, event=ev, category="email", action="send_message",
                    payload={"to": v.email, "subject": f"Invitation: {ev.title}",
                             "body": draft.replace("{name}", v.name.split()[0]).replace("{role}", inv.role),
                             "invitation_id": str(inv.id), "volunteer_id": str(v.id)},
                    key=key, audience=[v.audience], recipients=1, recipient_ids=[str(v.id)],
                    consent_ok=_volunteer_ok(v), is_message=True)
        if p.outcome in ("queued", "exists"):
            inv.status, inv.message_status, inv.invited_at = "invited", "queued", c.now
            queued += 1
        elif p.outcome == "draft":
            inv.message_status = "draft"
        elif p.outcome == "denied":
            inv.status = "cancelled"
            c.say("denied", f"Skipped one volunteer: {p.reason}")
        elif p.outcome in ("no_connector", "defer", "ask"):
            waiting += 1
            reason, until = p.reason, p.defer_until
            if p.outcome == "ask":
                request_decision(
                    s, task=c.task, event=ev, agency_id=ev.agency_id, kind="send_invitations",
                    title=f"Send invitations for '{ev.title}'?", explanation=p.reason,
                    tried=["Matched eligible volunteers", "Drafted the invitation"],
                    affected=f"{len(planned)} volunteers",
                    options=[{"id": "approve", "label": "Send these invitations once"},
                             {"id": "refuse", "label": "Don't send"}],
                    scope={"kind": "send_invitations", "event_id": str(ev.id), "v": ev.version})
            break
    c.step("execute")
    if queued:
        c.say("queued", f"Queued {queued} invitation email(s) through the outbox.", count=queued)
        c.evidence(invitations_queued=queued)
    if waiting:
        status = {"no_connector": "waiting_provider", "defer": "waiting_provider", "ask": "waiting_human"}
        c.wait(status.get(p.outcome, "waiting_provider"), until if p.outcome == "defer" else None,
               f"Invitations paused: {reason}")
        return
    c.wait("waiting_participant", None, "")


def lane_reminders(c: Ctx) -> None:
    s, ev = c.s, c.event
    send_at = ev.starts_at - timedelta(hours=24)
    if c.now < send_at:
        c.wait("pending", send_at, f"Reminders scheduled for {fmt_ist(send_at)}.")
        return
    if c.now >= ev.starts_at:
        c.done("Activity started; remaining reminders skipped.")
        return
    join = ""
    if ev.kind == "online":
        m = s.execute(select(Task).where(Task.run_id == c.run.id, Task.key == "create_meeting")).scalar_one_or_none()
        join = (m.state or {}).get("join_url", "") if m else ""
    rows = s.execute(select(Invitation, Volunteer).join(Volunteer, Volunteer.id == Invitation.volunteer_id)
                     .where(Invitation.event_id == ev.id, Invitation.status == "confirmed")).all()
    n = blocked = 0
    for inv, v in rows:
        body = f"Reminder: \"{ev.title}\" {fmt_ist(ev.starts_at)} at {ev.location}." + \
            (f" Join: {join}" if join else "")
        p = propose(s, task=c.task, event=ev, category="email", action="send_message",
                    payload={"to": v.email, "subject": f"Reminder: {ev.title}", "body": body,
                             "invitation_id": str(inv.id), "volunteer_id": str(v.id), "type": "reminder"},
                    key=f"ev:{ev.id}:remind:{inv.id}:v{ev.version}", audience=[v.audience], recipients=1,
                    recipient_ids=[str(v.id)], consent_ok=_volunteer_ok(v), is_message=True)
        if p.outcome in ("queued", "exists"):
            n += 1
        elif p.outcome in ("defer", "no_connector"):
            blocked += 1
            c.wait("waiting_provider", p.defer_until or None, f"Reminders paused: {p.reason}")
            return
    c.done(f"Queued reminders for {n} confirmed volunteer(s).", reminders=n)


# ------------------------------------------------------------------ attendance


def qr_token(event_id, window_end: datetime) -> str:
    msg = f"{event_id}:{int(window_end.timestamp())}".encode()
    return hmac.new(get_settings().secret_key.encode(), msg, hashlib.sha256).hexdigest()[:10].upper()


def lane_attendance(c: Ctx) -> None:
    s, ev = c.s, c.event
    open_at = ev.starts_at - timedelta(minutes=30)
    close_at = ev.ends_at + timedelta(minutes=30)
    if c.now < open_at:
        c.wait("pending", open_at, f"Check-in opens {fmt_ist(open_at)}.")
        return
    if "qr" not in c.task.state:
        c.task.state = {**c.task.state, "qr": qr_token(ev.id, close_at), "qr_expires": close_at.isoformat()}
        c.say("checkin_open", "Check-in opened with an expiring event code (manual fallback available).")
    if c.now < close_at:
        c.wait("waiting_participant", close_at, "Collecting check-ins until the activity ends.")
        return
    c.step("validate")
    hours = round((ev.ends_at - ev.starts_at).total_seconds() / 3600, 2)
    confirmed_ids = set(s.execute(select(Invitation.volunteer_id).where(
        Invitation.event_id == ev.id, Invitation.status == "confirmed")).scalars())
    verified = disputed = 0
    for a in s.execute(select(Attendance).where(Attendance.event_id == ev.id)).scalars():
        if a.status == "verified":
            verified += 1
            continue
        if a.volunteer_id in confirmed_ids and a.checked_in_at and a.status == "checked_in":
            a.status = "verified"
            end = a.checked_out_at or ev.ends_at
            a.verified_hours = max(0, min(hours, round((end - max(a.checked_in_at, ev.starts_at)).total_seconds()
                                                       / 3600, 2)))
            a.verified_by = "rule: confirmed + checked in during activity window (v1)"
            verified += 1
        elif a.status != "verified":
            a.status = "disputed"
            disputed += 1
    no_show = len(confirmed_ids) - verified
    c.done(f"Attendance verified: {verified} verified, {no_show} no-show, {disputed} for review.",
           verified=verified, no_show=no_show, disputed=disputed, rule="confirmed + checked in (v1)")


# ------------------------------------------------------------------ feedback (uses MCP when configured)


def lane_feedback(c: Ctx) -> None:
    s, ev = c.s, c.event
    acc = account_for(s, ev.agency_id, "forms")
    if not acc or acc.status != "connected" or not connectors.manifest(acc.connector_id).get("mcp"):
        c.done("Built-in feedback opened in the volunteer portal (no forms connector configured).",
               channel="built-in")
        return
    if c.task.state.get("form"):
        c.done("Feedback form ready.", **c.task.state["form"])
        return
    v = steward.evaluate(s, steward.ActionRequest(agency_id=ev.agency_id, connector_id=acc.connector_id,
                                                  action="create_feedback_form", lane="feedback"))
    c.task.policy_basis = f"v{v.policy_version} {v.rule}: {v.reason}"
    if not v.allowed:
        c.done(f"Used built-in feedback: MCP tool not permitted ({v.reason}).", channel="built-in")
        return
    try:
        client = McpClient(transport_for(acc.config.get("endpoint", "")))
        res = client.call(acc.mcp_tools or {}, "create_feedback_form",
                          {"title": f"Feedback: {ev.title}", "questions": ["How was it?", "Would you return?"]})
    except ConnectorError as e:
        c.done(f"Used built-in feedback: {e}", channel="built-in")
        return
    import json as _json

    try:
        data = _json.loads(res["text_untrusted"])  # untrusted: only parse expected fields
        form = {"form_id": str(data.get("form_id", ""))[:40], "url": str(data.get("url", ""))[:200], "channel": "mcp"}
    except ValueError:
        form = {"channel": "mcp", "note": "unparseable tool result ignored"}
    c.task.state = {**c.task.state, "form": form}
    c.done("Feedback form created through the approved MCP tool.", **form)


# ------------------------------------------------------------------ report


def build_report(s: Session, ev: Event) -> dict:
    counts = staffing.counts(s, ev.id)
    att = s.execute(select(Attendance).where(Attendance.event_id == ev.id)).scalars().all()
    verified = [a for a in att if a.status == "verified"]
    return {
        "title": ev.title, "starts_at": ev.starts_at.isoformat(), "location": ev.location if ev.kind == "onsite"
        else "Online (link withheld from reports)",
        "required": ev.capacity, "invited": sum(v.get("invited", 0) + v.get("confirmed", 0) + v.get("declined", 0)
                                                 + v.get("waitlisted", 0) + v.get("cancelled", 0)
                                                 for v in counts.values()),
        "confirmed": sum(v.get("confirmed", 0) for v in counts.values()),
        "declined": sum(v.get("declined", 0) for v in counts.values()),
        "cancelled": sum(v.get("cancelled", 0) for v in counts.values()),
        "checked_in": sum(1 for a in att if a.checked_in_at),
        "verified_people": len(verified),
        "verified_hours": float(sum(float(a.verified_hours) for a in verified)),
        "disputed": sum(1 for a in att if a.status == "disputed"),
        "by_role": counts,
        "budget_limit_inr": float(ev.budget_limit_inr), "budget_committed_inr": float(ev.budget_committed_inr),
        "sources": "invitations, attendance and validation records",
    }


def lane_report(c: Ctx) -> None:
    s, ev = c.s, c.event
    c.step("report")
    rep = build_report(s, ev)
    fallback = (f"{ev.title}: {rep['verified_people']} volunteers verified, {rep['verified_hours']} verified hours. "
                "Figures come from check-in and validation records only.")
    text, trace = ai_gateway.generate(
        s, agency_id=ev.agency_id, run=c.run, task=c.task, lane="reporting", purpose="report_narrative",
        messages=[{"role": "system", "content": "Write a two-sentence factual summary using only the given numbers."},
                  {"role": "user", "content": str({k: rep[k] for k in ('title', 'verified_people',
                                                                       'verified_hours')})}],
        vars=rep, fallback_text=fallback)
    # Grounding check: the narrative must not contain numbers that aren't in the report.
    import re

    allowed = {str(v) for v in (rep["verified_people"], rep["verified_hours"], int(rep["verified_hours"]))}
    nums = set(re.findall(r"\d+(?:\.\d+)?", text))
    if not nums <= allowed | set(re.findall(r"\d+(?:\.\d+)?", ev.title)):
        c.say("validation", "Model narrative contained unsupported figures; used the deterministic summary.")
        text = fallback
    rep["narrative"] = text
    c.task.state = {**c.task.state, "report": rep}
    c.task.ai_used = trace
    ev.status = "completed"
    c.done("Activity report generated from stored evidence.", verified_people=rep["verified_people"],
           verified_hours=rep["verified_hours"])


# ------------------------------------------------------------------ manager oversight


def lane_oversee(c: Ctx) -> None:
    """Manager: compare desired state with recorded results; detect stalls; finish the run."""
    s = c.s
    tasks = s.execute(select(Task).where(Task.run_id == c.run.id, Task.key != "oversee")).scalars().all()
    report = next((t for t in tasks if t.key == "report"), None)
    if report and report.status == "completed":
        c.run.status = "completed"
        c.done("Objective met: activity completed and report generated.")
        return
    if c.run.steps_used > int(c.run.limits.get("max_steps", 2000)):
        c.run.status = "paused"
        request_decision(s, task=c.task, event=c.event, agency_id=c.event.agency_id, kind="run_limit",
                         title="This activity used its step limit", explanation="The run was paused as a safety limit.",
                         tried=["Paused all lanes"], affected="This activity only",
                         options=[{"id": "approve", "label": "Resume once"}, {"id": "refuse", "label": "Stop"}],
                         scope={"kind": "run_limit", "run": str(c.run.id), "steps": c.run.steps_used})
        c.wait("waiting_human", None, "Paused: step limit reached.")
        return
    stalled = [t for t in tasks if t.status == "failed"]
    for t in stalled:
        request_decision(s, task=t, event=c.event, agency_id=c.event.agency_id, kind="lane_failed",
                         title=f"The {t.lane} lane could not finish '{t.objective}'",
                         explanation=t.last_error or "Retries exhausted.", tried=[f"{t.attempt} attempts"],
                         affected="Only this part of the activity; other lanes continue.",
                         options=[{"id": "approve", "label": "Retry once"}, {"id": "refuse", "label": "Skip it"}],
                         scope={"kind": "lane_failed", "task": str(t.id), "attempt": t.attempt})
    c.wait("waiting_participant", c.now + timedelta(hours=6), "")


HANDLERS: dict[str, Callable[[Ctx], None]] = {
    "find_slot": lane_find_slot,
    "book_calendar": lane_book_calendar,
    "create_meeting": lane_create_meeting,
    "announce": lane_announce,
    "recruit": lane_recruit,
    "invite": lane_invite,
    "reminders": lane_reminders,
    "attendance": lane_attendance,
    "feedback": lane_feedback,
    "report": lane_report,
    "oversee": lane_oversee,
}
