"""Turning a lane's intention into a guarded side effect.

    lane → propose(action) → Steward verdict → outbox row (same DB transaction)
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
from . import steward
from .timeline import log


@dataclass
class Proposal:
    outcome: str  # queued | exists | denied | ask | defer | draft | no_connector
    reason: str
    outbox: Outbox | None = None
    defer_until: datetime | None = None
    policy_version: int = 0


def account_for(s: Session, agency_id: uuid.UUID, category: str) -> ConnectorAccount | None:
    """The agency's default usable account for a category (email, calendar, meetings, forms)."""
    accs = s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == agency_id)
                     .order_by(ConnectorAccount.is_default.desc(), ConnectorAccount.created_at)).scalars().all()
    for a in accs:
        m = connectors.manifest(a.connector_id)
        if m and m["category"] == category and m.get("implemented") and a.status != "disabled":
            return a
    return None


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
            is_message: bool = False) -> Proposal:
    existing = get_outbox(s, key)
    if existing:
        return Proposal("exists", "Already proposed earlier (same idempotency key).", existing)
    agency_id = task.agency_id
    acc = account_for(s, agency_id, category)
    if acc is None:
        return Proposal("no_connector", f"No {category} connector is set up for this agency.")
    if acc.status != "connected":
        return Proposal("no_connector", f"{acc.label} is {acc.status.replace('_', ' ')}.")
    v = steward.evaluate(s, steward.ActionRequest(
        agency_id=agency_id, connector_id=acc.connector_id, action=action, lane=task.lane, recipients=recipients,
        recipient_ids=[str(subject_user_id)] if subject_user_id else [], consent_ok=consent_ok,
        is_message=is_message, params={"key": key}))
    task.policy_basis = f"v{v.policy_version} {v.rule}: {v.reason}"
    if v.outcome in ("allow", "draft"):
        ob = Outbox(agency_id=agency_id, task_id=task.id, connector_id=acc.connector_id, account_id=acc.id,
                    action=action, idempotency_key=key, payload=payload, subject_user_id=subject_user_id,
                    status="pending" if v.outcome == "allow" else "draft", policy_version=v.policy_version)
        s.add(ob)
        s.flush()
        return Proposal("queued" if v.outcome == "allow" else "draft", v.reason, ob, policy_version=v.policy_version)
    return Proposal(v.outcome, v.reason, defer_until=v.defer_until, policy_version=v.policy_version)
