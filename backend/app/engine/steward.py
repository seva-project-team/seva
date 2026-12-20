"""Steward: the deterministic policy engine that guards every side effect.

Every proposed action gets exactly one verdict:
    allow | deny | ask (needs a human decision) | defer (e.g. quiet hours) | draft (prepare, don't send)
with a plain-language reason and the policy version that produced it.

Why code and not a model? Permissions, consent and money must behave the
same way every time and be explainable in an audit. A model may *suggest*,
but it can never override a hard denial and it cannot grant itself authority.

A human decision is bound to an exact scope (action, audience, parameters,
event version, policy version) via a hash. If any of those change, the old
approval no longer matches and cannot be reused. Approvals are one-time.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..models import Agency, Decision, Outbox, PolicyVersion

DEFAULT_ACTIONS = {
    "sim-mail.send_message": {"mode": "execute", "max_recipients": 60},
    "sim-calendar.create_event": {"mode": "execute"},
    "sim-calendar.cancel_event": {"mode": "execute"},
    "sim-meet.create_meeting": {"mode": "execute"},
    "sim-mcp-forms.create_feedback_form": {"mode": "execute"},
    # internal (non-connector) agent actions
    "seva.invite_members": {"mode": "execute"},
    "seva.invite_marketplace": {"mode": "ask"},  # reaching non-members needs a person's OK by default
    "seva.make_offer": {"mode": "execute"},
}
DEFAULT_RULES = {
    "quiet_hours_ist": [21, 8],
    "max_messages_per_volunteer_per_day": 3,
    "spend_authority_inr": 0,  # pilot: no purchases
    "payments_enabled": False,
}
MODES = ("disabled", "draft", "execute", "ask")


@dataclass
class ActionRequest:
    agency_id: uuid.UUID
    connector_id: str
    action: str
    lane: str
    event_id: uuid.UUID | None = None
    event_version: int = 0
    audience: list[str] = field(default_factory=list)  # audience groups the recipients belong to
    allowed_audience: list[str] = field(default_factory=list)
    recipients: int = 0
    recipient_ids: list[str] = field(default_factory=list)
    consent_ok: bool = True
    cost_inr: float = 0.0
    budget_remaining_inr: float | None = None
    is_message: bool = False
    is_payment: bool = False
    params: dict = field(default_factory=dict)


@dataclass
class Verdict:
    outcome: str
    reason: str
    rule: str
    policy_version: int
    defer_until: datetime | None = None
    decision_id: uuid.UUID | None = None

    @property
    def allowed(self) -> bool:
        return self.outcome == "allow"


def current_policy(s: Session, agency_id: uuid.UUID) -> PolicyVersion:
    p = s.execute(select(PolicyVersion).where(PolicyVersion.agency_id == agency_id)
                  .order_by(PolicyVersion.version.desc()).limit(1)).scalar_one_or_none()
    if p is None:
        p = PolicyVersion(agency_id=agency_id, version=1, actions=dict(DEFAULT_ACTIONS), rules=dict(DEFAULT_RULES),
                          created_by="system default")
        s.add(p)
        s.flush()
    return p


def scope_hash(scope: dict) -> str:
    return hashlib.sha256(json.dumps(scope, sort_keys=True, default=str).encode()).hexdigest()


def find_approval(s: Session, agency_id: uuid.UUID, scope: dict) -> Decision | None:
    h = scope_hash(scope)
    return s.execute(select(Decision).where(
        Decision.agency_id == agency_id, Decision.scope_hash == h, Decision.status == "resolved",
        Decision.choice == "approve", Decision.used_at.is_(None), Decision.expires_at > now(s),
    )).scalar_one_or_none()


def quiet_hours_resume(s: Session, pol: PolicyVersion) -> datetime | None:
    """When messaging may resume if we are inside the agency's quiet hours, else None."""
    quiet = pol.rules.get("quiet_hours_ist")
    if not quiet:
        return None
    local = now(s).astimezone(IST)
    start, end = int(quiet[0]), int(quiet[1])
    if not (local.hour >= start or local.hour < end):
        return None
    resume = local.replace(hour=end, minute=0, second=0, microsecond=0)
    if local.hour >= start:
        resume += timedelta(days=1)
    return resume


def frequency_exceeded(s: Session, req: ActionRequest, pol: PolicyVersion) -> bool:
    limit = int(pol.rules.get("max_messages_per_volunteer_per_day", 0) or 0)
    if not limit or not req.recipient_ids:
        return False
    since = now(s) - timedelta(days=1)
    sent = s.execute(select(func.count()).select_from(Outbox).where(
        Outbox.agency_id == req.agency_id, Outbox.connector_id == req.connector_id,
        Outbox.created_at >= since, Outbox.status.in_(["sent", "pending", "sending"]),
        Outbox.subject_user_id.in_([uuid.UUID(x) for x in req.recipient_ids]))).scalar()
    return sent >= limit * len(req.recipient_ids)


def evaluate(s: Session, req: ActionRequest) -> Verdict:
    agency = s.get(Agency, req.agency_id)
    pol = current_policy(s, req.agency_id)
    v = pol.version

    # ---- hard rules: nothing (no model, no human one-time approval) overrides these
    if agency is None or agency.state != "active":
        return Verdict("deny", f"Agency is {agency.state if agency else 'missing'}; new side effects are stopped.",
                       "agency_must_be_active", v)
    if req.is_payment and not pol.rules.get("payments_enabled", False):
        return Verdict("deny", "Payments are disabled in the pilot.", "payments_disabled", v)
    if not req.consent_ok:
        return Verdict("deny", "Recipient has not consented or has opted out.", "consent_required", v)

    key = f"{req.connector_id}.{req.action}"
    rule = (pol.actions or {}).get(key, {"mode": "disabled"})
    mode = rule.get("mode", "disabled")
    if mode == "disabled":
        return Verdict("deny", f"Agents are not permitted to use '{key}'.", f"action_mode:{key}=disabled", v)

    if req.cost_inr and req.budget_remaining_inr is not None and req.cost_inr > req.budget_remaining_inr:
        return Verdict("ask", f"Cost ₹{req.cost_inr:.0f} exceeds remaining event budget "
                              f"₹{req.budget_remaining_inr:.0f}.", "event_budget", v)
    if req.cost_inr > float(pol.rules.get("spend_authority_inr", 0)):
        return Verdict("deny", "No delegated spending authority for purchases.", "spend_authority", v)

    max_r = rule.get("max_recipients")
    if max_r and req.recipients > int(max_r):
        return Verdict("ask", f"{req.recipients} recipients exceeds the limit of {max_r} per action.",
                       "max_recipients", v)

    outside = sorted(set(req.audience) - set(req.allowed_audience)) if req.allowed_audience else []
    if outside:
        return Verdict("ask", f"Recipients from {', '.join(outside)} are outside this activity's allowed audience.",
                       "audience_scope", v)

    if req.is_message:
        resume = quiet_hours_resume(s, pol)
        if resume:
            q = pol.rules["quiet_hours_ist"]
            return Verdict("defer", f"Quiet hours ({int(q[0])}:00–{int(q[1])}:00 IST); "
                                    f"will send at {int(q[1])}:00 IST.", "quiet_hours", v, defer_until=resume)
        if frequency_exceeded(s, req, pol):
            return Verdict("defer", "Daily message limit reached for this volunteer.", "frequency_limit", v,
                           defer_until=now(s) + timedelta(hours=12))

    if mode == "draft":
        return Verdict("draft", f"'{key}' is set to Draft only: prepared but not sent.", f"action_mode:{key}=draft", v)
    if mode == "ask":
        return Verdict("ask", f"'{key}' requires a person's approval each time.", f"action_mode:{key}=ask", v)
    return Verdict("allow", f"Within delegated authority ('{key}' = execute within rules).",
                   f"action_mode:{key}=execute", v)
