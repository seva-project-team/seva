"""Turning a lane's intention into a guarded side effect.

    lane → propose(action) → Steward verdict → outbox row (same DB transaction)
                                               → dispatcher delivers later

Because the outbox row is written in the same transaction as the lane's own
state change, we never get "decided to send but forgot" or "sent but forgot
we decided". The idempotency key is derived from *what* is being done (event
+ purpose + target), so re-running a lane after a crash proposes the same key
and the unique constraint stops duplicates.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..connectors import registry as connectors
from ..models import ConnectorAccount, Decision, Event, Outbox, Task
from . import steward
from .timeline import log


@dataclass
class Proposal:
    outcome: str  # queued | exists | denied | ask | defer | draft | no_connector
    reason: str
    outbox: Outbox | None = None
    defer_until: datetime | None = None
    decision: Decision | None = None
    policy_version: int = 0


def account_for(s: Session, agency_id: uuid.UUID, category: str) -> ConnectorAccount | None:
    """The agency's default connected account for a category (email, calendar, meetings, forms)."""
    accs = s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == agency_id)
                     .order_by(ConnectorAccount.is_default.desc(), ConnectorAccount.created_at)).scalars().all()
    for a in accs:
        m = connectors.manifest(a.connector_id)
        if m and m["category"] == category and m.get("implemented") and a.status != "disabled":
            return a
    return None


def get_outbox(s: Session, key: str) -> Outbox | None:
    return s.execute(select(Outbox).where(Outbox.idempotency_key == key)).scalar_one_or_none()


def request_decision(s: Session, *, task: Task | None, event: Event | None, agency_id: uuid.UUID, kind: str,
                     title: str, explanation: str, tried: list[str], affected: str, options: list[dict],
                     scope: dict, hours: int = 48) -> Decision:
    h = steward.scope_hash(scope)
    existing = s.execute(select(Decision).where(Decision.agency_id == agency_id, Decision.scope_hash == h)
                         .order_by(Decision.created_at.desc()).limit(1)).scalar_one_or_none()
    if existing and existing.status in ("pending", "resolved"):
        return existing
    d = Decision(agency_id=agency_id, event_id=event.id if event else None, task_id=task.id if task else None,
                 kind=kind, title=title, explanation=explanation, tried=tried, affected=affected,
                 options=options, scope=scope, scope_hash=h, expires_at=now(s) + timedelta(hours=hours))
    s.add(d)
    s.flush()
    log(s, agency_id, "decision_requested", f"Asked a person: {title}", task=task,
        event_id=event.id if event else None, data={"decision_id": str(d.id)})
    return d


def propose(s: Session, *, task: Task, event: Event, category: str, action: str, payload: dict, key: str,
            audience: list[str] | None = None, recipients: int = 0, recipient_ids: list[str] | None = None,
            consent_ok: bool = True, is_message: bool = False, approved_scope: dict | None = None) -> Proposal:
    existing = get_outbox(s, key)
    if existing:
        return Proposal("exists", "Already proposed earlier (same idempotency key).", existing)
    acc = account_for(s, event.agency_id, category)
    if acc is None:
        return Proposal("no_connector", f"No {category} connector is set up for this agency.")
    if acc.status != "connected":
        return Proposal("no_connector", f"{acc.label} ({acc.connector_id}) is {acc.status.replace('_', ' ')}.")
    req = steward.ActionRequest(
        agency_id=event.agency_id, connector_id=acc.connector_id, action=action, lane=task.lane,
        event_id=event.id, event_version=event.version, audience=audience or [],
        allowed_audience=list(event.audience or []), recipients=recipients, recipient_ids=recipient_ids or [],
        consent_ok=consent_ok, is_message=is_message, params={"key": key},
    )
    v = steward.evaluate(s, req)
    if v.outcome == "ask" and approved_scope is not None:
        d = steward.find_approval(s, event.agency_id, approved_scope)
        if d:
            v = steward.Verdict("allow", f"Approved once by {d.decided_by} (decision bound to this exact scope).",
                                f"decision:{d.id}", v.policy_version)
            d.used_at = now(s)
    task.policy_basis = f"v{v.policy_version} {v.rule}: {v.reason}"
    if v.outcome in ("allow", "draft"):
        ob = Outbox(agency_id=event.agency_id, task_id=task.id, event_id=event.id, connector_id=acc.connector_id,
                    account_id=acc.id, action=action, idempotency_key=key, payload=payload,
                    status="pending" if v.outcome == "allow" else "draft", policy_version=v.policy_version)
        s.add(ob)
        s.flush()
        return Proposal("queued" if v.outcome == "allow" else "draft", v.reason, ob, policy_version=v.policy_version)
    return Proposal(v.outcome, v.reason, defer_until=v.defer_until, policy_version=v.policy_version)
