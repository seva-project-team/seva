"""Deterministic hooks around every agent side effect (ADR-029, REQ-SKL-006 to 009).

Three stages, each a fixed, ordered tuple of plain functions registered here
in code:

* before an action: Steward verdict → consent and quiet hours → frequency
  limit → privacy redaction → both languages present. The first hook that
  does not pass stops the pipeline (fail closed).
* after an action: output matches its skill → evidence recorded → activity
  log updated. A failed check stops further sends from the lane and raises a
  review item.
* on events: typed broker events start the registered lane work (see
  `broker.EVENT_HOOKS`).

Nothing a model, skill or prompt produces is passed into the pipeline as an
instruction: the tuples are immutable, there is no "skip" parameter, and a
draft that asks to skip a check is discarded and logged (skills.draft).
The Steward stays the authority on permission; these hooks wrap it.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from ..clock import now
from . import skills, steward
from .timeline import log


@dataclass
class HookContext:
    s: Session
    agency_id: uuid.UUID
    lane: str
    connector_id: str
    action: str
    recipients: int = 1
    recipient_ids: list[str] = field(default_factory=list)
    consent_ok: bool = True
    is_message: bool = False
    payload: dict = field(default_factory=dict)  # redaction may change the message body in place
    text_field: str = "body"
    skill: dict | None = None  # Draft.ref(): skill, version, audience, language, channel, source
    facts: dict = field(default_factory=dict)
    audience_public: bool = False
    params: dict = field(default_factory=dict)
    # filled while the pipeline runs
    policy: object | None = None
    steward_outcome: str = "allow"


@dataclass
class HookResult:
    name: str
    version: int
    outcome: str  # pass | block | defer | ask
    reason: str = ""
    rule: str = ""
    defer_until: datetime | None = None

    def brief(self) -> dict:
        return {"hook": self.name, "version": self.version, "outcome": self.outcome, "reason": self.reason}


@dataclass(frozen=True)
class Hook:
    name: str
    version: int
    stage: str
    description: str
    fn: Callable[[HookContext], HookResult]


@dataclass
class PipelineResult:
    outcome: str  # allow | draft | deny | ask | defer | review
    reason: str
    results: list[HookResult]
    policy_version: int = 0
    rule: str = ""
    defer_until: datetime | None = None

    def briefs(self) -> list[dict]:
        return [r.brief() for r in self.results]


def _text(ctx: HookContext) -> str:
    return str(ctx.payload.get(ctx.text_field, "") or "")


# ------------------------------------------------------------------ before an action


def _steward(ctx: HookContext) -> HookResult:
    """Permission only: agency active, action mode, budget, recipients, audience. Consent and timing follow."""
    v = steward.evaluate(ctx.s, steward.ActionRequest(
        agency_id=ctx.agency_id, connector_id=ctx.connector_id, action=ctx.action, lane=ctx.lane,
        recipients=ctx.recipients, recipient_ids=ctx.recipient_ids, consent_ok=True, is_message=False,
        params=ctx.params))
    ctx.policy = steward.current_policy(ctx.s, ctx.agency_id)
    ctx.steward_outcome = v.outcome
    outcome = {"allow": "pass", "draft": "pass", "deny": "block"}.get(v.outcome, v.outcome)
    return HookResult("steward_verdict", 1, outcome, v.reason, v.rule, v.defer_until)


def _consent_quiet_hours(ctx: HookContext) -> HookResult:
    if not ctx.consent_ok:
        return HookResult("consent_quiet_hours", 1, "block", "Recipient has not consented or has opted out.",
                          "consent_required")
    if ctx.is_message:
        resume = steward.quiet_hours_resume(ctx.s, ctx.policy)
        if resume:
            q = ctx.policy.rules["quiet_hours_ist"]
            return HookResult("consent_quiet_hours", 1, "defer",
                              f"Quiet hours ({int(q[0])}:00–{int(q[1])}:00 IST); will send at {int(q[1])}:00 IST.",
                              "quiet_hours", resume)
    return HookResult("consent_quiet_hours", 1, "pass")


def _frequency(ctx: HookContext) -> HookResult:
    if ctx.is_message and steward.frequency_exceeded(ctx.s, steward.ActionRequest(
            agency_id=ctx.agency_id, connector_id=ctx.connector_id, action=ctx.action, lane=ctx.lane,
            recipient_ids=ctx.recipient_ids), ctx.policy):
        return HookResult("frequency_limit", 1, "defer", "Daily message limit reached for this volunteer.",
                          "frequency_limit", now(ctx.s) + timedelta(hours=12))
    return HookResult("frequency_limit", 1, "pass")


def _redaction(ctx: HookContext) -> HookResult:
    if not ctx.is_message:
        return HookResult("privacy_redaction", 1, "pass")
    text, n = skills.redact(_text(ctx))
    if n:
        ctx.payload[ctx.text_field] = text
        return HookResult("privacy_redaction", 1, "pass", f"Removed {n} phone number(s) or email address(es).")
    return HookResult("privacy_redaction", 1, "pass")


def _bilingual(ctx: HookContext) -> HookResult:
    sk = ctx.skill or {}
    if ctx.is_message and skills.needs_bilingual(sk.get("language", ""), sk.get("channel", "")):
        text = _text(ctx)
        if not skills.has_both_languages(text, ctx.facts):
            return HookResult("both_languages", 1, "block",
                              "This audience needs Kannada and English; the message has only one.", "bilingual")
    return HookResult("both_languages", 1, "pass")


BEFORE: tuple[Hook, ...] = (
    Hook("steward_verdict", 1, "before", "The Steward's permission verdict for this action.", _steward),
    Hook("consent_quiet_hours", 1, "before", "Recipient consent, then the agency's quiet hours.",
         _consent_quiet_hours),
    Hook("frequency_limit", 1, "before", "At most N messages per volunteer per day.", _frequency),
    Hook("privacy_redaction", 1, "before", "Removes phone numbers and email addresses from message text.",
         _redaction),
    Hook("both_languages", 1, "before", "Kannada and English are both present when the audience needs them.",
         _bilingual),
)


def run_before(ctx: HookContext) -> PipelineResult:
    results: list[HookResult] = []
    for hook in BEFORE:
        r = hook.fn(ctx)
        results.append(r)
        if r.outcome != "pass":
            mapped = {"block": "deny"}.get(r.outcome, r.outcome)
            return PipelineResult(mapped, r.reason, results, getattr(ctx.policy, "version", 0), r.rule,
                                  r.defer_until)
    pv = getattr(ctx.policy, "version", 0)
    if ctx.steward_outcome == "draft":
        return PipelineResult("draft", results[0].reason, results, pv, results[0].rule)
    return PipelineResult("allow", results[0].reason, results, pv, results[0].rule)


# ------------------------------------------------------------------ after an action


@dataclass
class AfterContext:
    s: Session
    task: object
    outbox: object
    hook_ctx: HookContext
    before: PipelineResult
    problems: list[str] = field(default_factory=list)
    results: list[HookResult] = field(default_factory=list)


def _skill_output(a: AfterContext) -> HookResult:
    ctx = a.hook_ctx
    if not ctx.is_message:
        return HookResult("skill_output", 1, "pass")
    sk = ctx.skill or {}
    skill = skills.SKILLS.get(sk.get("skill", ""))
    a.problems = skills.check_output(skill, _text(ctx), channel=sk.get("channel", "email"),
                                     language=sk.get("language", "en"), facts=ctx.facts,
                                     audience_public=ctx.audience_public)
    if a.problems:
        return HookResult("skill_output", 1, "block", "; ".join(a.problems), "skill_output")
    return HookResult("skill_output", 1, "pass")


def _evidence(a: AfterContext) -> HookResult:
    ev = {"outbox_id": str(a.outbox.id), "key": a.outbox.idempotency_key, "status": a.outbox.status,
          "policy_version": a.before.policy_version}
    if a.hook_ctx.skill:
        ev["skill"] = a.hook_ctx.skill
    a.task.evidence = [*(a.task.evidence or []), ev]
    return HookResult("record_evidence", 1, "pass")


def _activity(a: AfterContext) -> HookResult:
    ctx = a.hook_ctx
    sk = ctx.skill or {}
    label = f"{sk['skill']} v{sk['version']}" if sk else f"{ctx.connector_id}.{ctx.action}"
    failed = [r for r in a.results if r.outcome != "pass"]
    mine = HookResult("activity_log", 1, "pass")
    data = {"outbox_id": str(a.outbox.id), "skill": sk.get("skill"), "skill_version": sk.get("version"),
            "skill_source": sk.get("source"), "hooks": a.before.briefs() + [r.brief() for r in a.results]
            + [mine.brief()]}
    if failed:
        log(a.s, "hooks", f"Stopped {label}: {failed[0].reason} The lane is paused for review.", task=a.task,
            data=data)
    else:
        log(a.s, "hooks", f"Checked {label}: {len(data['hooks'])} hooks passed.", task=a.task, data=data)
    return mine


AFTER: tuple[Hook, ...] = (
    Hook("skill_output", 1, "after", "Length, no unauthorised promises, no private links, required facts.",
         _skill_output),
    Hook("record_evidence", 1, "after", "Adds the outbox key, policy version and skill to the task's evidence.",
         _evidence),
    Hook("activity_log", 1, "after", "Lists the skill, its version and every hook run in the activity log.",
         _activity),
)


def run_after(s: Session, *, task, outbox, hook_ctx: HookContext, before: PipelineResult) -> list[HookResult]:
    """Every after-hook runs, even when an earlier one fails, so evidence and the log are always written.
    A failure blocks this outbox row before delivery, pauses the lane and raises one review item."""
    a = AfterContext(s, task, outbox, hook_ctx, before)
    for h in AFTER:
        a.results.append(h.fn(a))
    failed = [r for r in a.results if r.outcome != "pass"]
    if failed:
        from .actions import request_decision  # local import: actions imports this module

        outbox.status, outbox.last_error = "blocked", f"Stopped by after-action check: {failed[0].reason}"
        task.status, task.next_wake_at = "paused", None
        request_decision(
            s, task=task, agency_id=hook_ctx.agency_id, kind="hook_review",
            title=f"Review a message the {task.lane} lane prepared",
            explanation=f"An automatic check stopped it before delivery: {failed[0].reason}",
            tried=["Checked the message against its skill"], affected="This message; the lane is paused",
            options=[{"id": "approve", "label": "Resume the lane",
                      "consequence": "This message stays blocked; the lane continues with others."},
                     {"id": "refuse", "label": "Keep paused", "consequence": "Nothing more is sent by this lane."}],
            scope={"kind": "hook_review", "outbox": str(outbox.id)})
    return a.results


def registry() -> list[dict]:
    """What runs, in order, for the settings page and the docs."""
    from .broker import EVENT_HOOKS

    rows = [{"stage": h.stage, "order": i + 1, "name": h.name, "version": h.version, "description": h.description}
            for i, h in enumerate(BEFORE)]
    rows += [{"stage": h.stage, "order": i + 1, "name": h.name, "version": h.version, "description": h.description}
             for i, h in enumerate(AFTER)]
    rows += [{"stage": "event", "order": i + 1, "name": ev, "version": 1,
              "description": "; ".join((f.__doc__ or f.__name__).strip().split("\n")[0].rstrip(".") for f in fns) + "."}
             for i, (ev, fns) in enumerate(EVENT_HOOKS.items())]
    return rows
