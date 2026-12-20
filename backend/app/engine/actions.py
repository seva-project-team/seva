"""Turning a lane's intention into a guarded side effect.

    lane → propose(action) → before-hooks (Steward first) → outbox row → after-hooks (same DB transaction)
                                                              → dispatcher delivers it later

Because the outbox row is written in the same transaction as the lane's own
state change, we never get "decided to send but forgot" or "sent but forgot
we decided". The idempotency key is derived from *what* is being done
(shift + purpose + person), so re-running a lane after a crash proposes the
same key and the unique constraint stops a duplicate.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..connectors import registry as connectors
from ..models import ConnectorAccount, Decision, LaneTask, Outbox
from . import hooks, outcomes, routing, steward
from .timeline import log


@dataclass
class Proposal:
    outcome: str  # queued | exists | deny | ask | defer | draft | review | no_connector
    reason: str
    outbox: Outbox | None = None
    defer_until: datetime | None = None
    policy_version: int = 0
    hooks: list[dict] | None = None


def account_for(s: Session, agency_id: uuid.UUID, category: str, lane: str | None = None,
                action: str | None = None) -> ConnectorAccount | None:
    """The account for one action in a category (email, calendar, meetings, forms): the account routed for
    ``lane.action`` if any, else the category default (REQ-CON-002)."""
    accs = s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == agency_id)
                     .order_by(ConnectorAccount.is_default.desc(), ConnectorAccount.created_at)).scalars().all()
    mine = []
    for i, a in enumerate(accs):
        m = connectors.manifest(a.connector_id)
        if m and m["category"] == category and m.get("implemented"):
            routes = list((a.config or {}).get("routes", []))
            mine.append((a, routing.Candidate(a.id, a.status, a.is_default, routes, i)))
    chosen = routing.pick([c for _, c in mine], lane, action)
    return next((a for a, c in mine if chosen is not None and c.id == chosen.id), None)


def get_outbox(s: Session, key: str) -> Outbox | None:
    return s.execute(select(Outbox).where(Outbox.idempotency_key == key)).scalar_one_or_none()


def request_decision(s: Session, *, task: LaneTask | None, agency_id: uuid.UUID, kind: str, title: str,
                     explanation: str, tried: list[str], affected: str, options: list[dict], scope: dict,
                     hours: int = 48) -> Decision:
    """Create (once) a human decision bound to `scope`. Asking twice returns the same decision."""
    h = steward.scope_hash(scope)
    existing = s.execute(select(Decision).where(Decision.agency_id == agency_id, Decision.scope_hash == h)
                         .order_by(Decision.created_at.desc()).limit(1)).scalar_one_or_none()
    if existing and existing.status in ("pending", "resolved"):
        return existing
    d = Decision(agency_id=agency_id, run_id=task.run_id if task else None, task_id=task.id if task else None,
                 kind=kind, title=title, explanation=explanation, tried=tried, affected=affected, options=options,
                 scope=scope, scope_hash=h, expires_at=now(s) + timedelta(hours=hours))
    s.add(d)
    s.flush()
    log(s, "decision_requested", f"Asked a person: {title}", task=task, agency_id=agency_id,
        data={"decision_id": str(d.id)})
    return d


def propose(s: Session, *, task: LaneTask, category: str, action: str, payload: dict, key: str,
            subject_user_id: uuid.UUID | None = None, recipients: int = 1, consent_ok: bool = True,
            is_message: bool = False, skill: dict | None = None, facts: dict | None = None,
            audience_public: bool = False) -> Proposal:
    """Guard one side effect: before-hooks (Steward first) → outbox row → after-hooks (ADR-029).

    `skill` is the Draft.ref() of the skill that wrote a message, so the after-hooks can check the text
    against that skill. The hook order is fixed in `hooks`; callers cannot skip or reorder it."""
    existing = get_outbox(s, key)
    if existing:
        return Proposal("exists", "Already proposed earlier (same idempotency key).", existing)
    agency_id = task.agency_id
    acc = account_for(s, agency_id, category, task.lane, action)
    if acc is None:
        return Proposal("no_connector", f"No {category} connector is set up for this agency.")
    if acc.status != "connected":
        return Proposal("no_connector", f"{acc.label} is {acc.status.replace('_', ' ')}.")
    payload = dict(payload)
    ctx = hooks.HookContext(s=s, agency_id=agency_id, lane=task.lane, connector_id=acc.connector_id, action=action,
                            recipients=recipients, recipient_ids=[str(subject_user_id)] if subject_user_id else [],
                            consent_ok=consent_ok, is_message=is_message, payload=payload, skill=skill,
                            facts=facts or {}, audience_public=audience_public, params={"key": key})
    before = hooks.run_before(ctx)
    task.policy_basis = f"v{before.policy_version} {before.rule}: {before.reason}"
    if before.outcome == "deny":
        outcomes.record(s, agency_id=agency_id, signal="steward_denial", dedupe_key=f"denial:{key}",
                        run_id=task.run_id, task_id=task.id, lane=task.lane,
                        data={"rule": before.rule, "action": f"{acc.connector_id}.{action}"})
    if before.outcome not in ("allow", "draft"):
        return Proposal(before.outcome, before.reason, defer_until=before.defer_until,
                        policy_version=before.policy_version, hooks=before.briefs())
    ob = Outbox(agency_id=agency_id, task_id=task.id, connector_id=acc.connector_id, account_id=acc.id,
                action=action, idempotency_key=key, payload=ctx.payload, subject_user_id=subject_user_id,
                status="pending" if before.outcome == "allow" else "draft", policy_version=before.policy_version)
    s.add(ob)
    s.flush()
    after = hooks.run_after(s, task=task, outbox=ob, hook_ctx=ctx, before=before)
    if is_message and ob.status in ("pending", "draft"):
        sk = skill or {}
        subject = f"offer:{payload['offer_id']}" if payload.get("offer_id") else f"outbox:{ob.id}"
        outcomes.record(s, agency_id=agency_id, signal="message_queued", dedupe_key=f"msg:{key}", subject=subject,
                        run_id=task.run_id, task_id=task.id, lane=task.lane, skill_id=sk.get("skill", ""),
                        skill_version=sk.get("version", 0),
                        data={k: sk[k] for k in ("audience", "language", "channel", "origin", "source") if k in sk})
    briefs = before.briefs() + [r.brief() for r in after]
    if any(r.outcome != "pass" for r in after):
        return Proposal("review", ob.last_error, ob, policy_version=before.policy_version, hooks=briefs)
    return Proposal("queued" if before.outcome == "allow" else "draft", before.reason, ob,
                    policy_version=before.policy_version, hooks=briefs)
