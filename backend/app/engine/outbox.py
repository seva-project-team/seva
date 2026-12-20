"""Outbox dispatcher: delivers queued side effects with idempotency keys, leases and bounded backoff.

States: pending → sending → sent
                         ↘ uncertain (timed out after submit) → reconcile by key → sent | retry | blocked
                         ↘ retry later (provider down) … → dead (needs review after N attempts)
                         ↘ blocked (account disconnected, scope missing, policy changed)

Before *every* send we re-check: agency still active, connector account still
connected, policy still allows it, consent still valid. A model timeout never
causes a re-send; only the outbox decides, using the same idempotency key.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import or_, select

from ..clock import now
from ..connectors import registry as connectors
from ..connectors.base import ConnectorContext, ConnectorError
from ..db import session_scope
from ..models import ActionReceipt, Agency, ConnectorAccount, ConsentGrant, LaneTask, Outbox, User
from ..security import decrypt_secret
from . import steward
from .timeline import log

MAX_ATTEMPTS = 5


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(300, 5 * 2 ** attempts))


def claim(lease_seconds: int = 30) -> tuple[uuid.UUID, uuid.UUID] | None:
    with session_scope(bypass_rls=True) as s:
        t = now(s)
        row = s.execute(
            select(Outbox).join(Agency, Agency.id == Outbox.agency_id)
            .where(Agency.state == "active",
                   or_(Outbox.status.in_(["pending", "uncertain"]),
                       (Outbox.status == "sending") & (Outbox.lease_expires_at < t)),
                   or_(Outbox.next_attempt_at.is_(None), Outbox.next_attempt_at <= t))
            .order_by(Outbox.created_at).limit(1).with_for_update(skip_locked=True, of=Outbox)
        ).scalar_one_or_none()
        if not row:
            return None
        # remember whether the previous attempt was cut off mid-flight (crash or timeout)
        if row.status == "sending":
            row.status = "uncertain"
        row.result = {**(row.result or {}), "_prev_status": row.status}
        row.status, row.lease_expires_at = "sending", t + timedelta(seconds=lease_seconds)
        return row.id, row.agency_id


def _address(user_id: uuid.UUID) -> str:
    """Resolved by the platform at send time: the NGO never stores or sees the address."""
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, user_id)
        return (u.email or u.phone or "") if u else ""


def dispatch_one(lease_seconds: int = 30) -> bool:
    got = claim(lease_seconds)
    if not got:
        return False
    ob_id, agency_id = got
    with session_scope(agency_id=agency_id) as s:
        ob = s.get(Outbox, ob_id)
        prev = (ob.result or {}).get("_prev_status", "pending")
        task = s.get(LaneTask, ob.task_id) if ob.task_id else None

        def finish(status: str, msg: str, kind: str = "outbox", retry: bool = False, **data):
            ob.status = status
            ob.lease_expires_at = None
            ob.last_error = "" if status == "sent" else msg
            if retry:
                ob.next_attempt_at = now(s) + _backoff(ob.attempts)
            log(s, kind, msg, agency_id=agency_id, task=task, data={"outbox_id": str(ob.id), **data})
            if task and task.status not in ("completed", "cancelled", "failed"):
                task.status, task.next_wake_at = "pending", now(s)

        acc = s.get(ConnectorAccount, ob.account_id) if ob.account_id else None
        if not acc or acc.status != "connected":
            finish("blocked", f"Not sent: {acc.label if acc else 'connector'} is not connected. "
                              "It will resume when the account is reconnected.")
            return True
        # policy & consent re-check immediately before the side effect
        consent_ok = True
        if ob.subject_user_id and ob.connector_id.endswith("mail"):
            consent_ok = s.execute(select(ConsentGrant.id).where(
                ConsentGrant.user_id == ob.subject_user_id, ConsentGrant.purpose == "contact",
                ConsentGrant.channel == "email", ConsentGrant.revoked_at.is_(None),
                ConsentGrant.agency_id == agency_id)).first() is not None
        v = steward.evaluate(s, steward.ActionRequest(
            agency_id=agency_id, connector_id=ob.connector_id, action=ob.action, lane="dispatcher",
            consent_ok=consent_ok, is_message=False))
        if not v.allowed:
            finish("blocked", f"Not sent: {v.reason}", policy=v.rule)
            return True
        adapter = connectors.adapter(ob.connector_id)
        ctx = ConnectorContext(agency_id, acc.id, acc.label, list(acc.scopes or []),
                               decrypt_secret(acc.secret_encrypted), dict(acc.config or {}))
        # an earlier attempt may have reached the provider: reconcile by key before any retry
        if prev in ("uncertain",):
            found = adapter.lookup(ctx, ob.idempotency_key)
            if found:
                ob.provider_ref, ob.result, ob.sent_at = found.provider_ref, found.data, now(s)
                s.add(ActionReceipt(agency_id=agency_id, outbox_id=ob.id, provider_ref=found.provider_ref,
                                    verified_by="reconciliation", data={"key": ob.idempotency_key}))
                finish("sent", f"Reconciled: provider already had this action ({found.provider_ref}); "
                               "not sent again.", kind="reconciled")
                return True
        payload = dict(ob.payload)
        if payload.get("to_user"):
            payload["to"] = _address(uuid.UUID(payload.pop("to_user")))
        ob.attempts += 1
        try:
            res = adapter.execute(ctx, ob.action, payload, ob.idempotency_key)
        except ConnectorError as e:
            if e.kind == "timeout":
                found = adapter.lookup(ctx, ob.idempotency_key)
                if found:
                    ob.provider_ref, ob.result, ob.sent_at = found.provider_ref, found.data, now(s)
                    s.add(ActionReceipt(agency_id=agency_id, outbox_id=ob.id, provider_ref=found.provider_ref,
                                        verified_by="reconciliation", data={}))
                    finish("sent", f"Provider timed out but reconciliation found {found.provider_ref}; "
                                   "no duplicate.", kind="reconciled")
                elif ob.attempts >= MAX_ATTEMPTS:
                    finish("dead", "Delivery uncertain and could not be reconciled; stopped for review.")
                else:
                    finish("uncertain", f"Timed out; will reconcile before retrying ({e}).", retry=True)
            elif e.kind in ("auth", "scope"):
                acc.status, acc.last_error = "needs_attention", str(e)
                finish("blocked", f"Not sent: {e}. Connector marked Needs attention.")
            elif ob.attempts >= MAX_ATTEMPTS:
                finish("dead", f"Gave up after {ob.attempts} attempts: {e}. In the review queue.")
            else:
                finish("pending", f"Provider unavailable; retry {ob.attempts}/{MAX_ATTEMPTS} scheduled.",
                       retry=True)
            return True
        ob.provider_ref, ob.result, ob.sent_at = res.provider_ref, res.data, now(s)
        acc.last_ok_at = now(s)
        s.add(ActionReceipt(agency_id=agency_id, outbox_id=ob.id, provider_ref=res.provider_ref,
                            verified_by="response", data={"delivery": res.data.get("delivery", "")}))
        # REQ-OPS-003: simulated deliveries say so wherever they are shown
        label = "Simulated: sent" if (connectors.manifest(ob.connector_id) or {}).get("simulated") else "Sent"
        finish("sent", f"{label} {ob.connector_id}.{ob.action} ({res.provider_ref}).", kind="sent")
        return True
