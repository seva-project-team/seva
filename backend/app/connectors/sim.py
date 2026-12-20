"""Simulated email, calendar, meeting and SMS providers.

They behave like remote services: each writes to `sim_records` in its *own*
database transaction, separate from the caller's. That matters for the
"timeout after commit" fault: the booking exists even though the caller
never heard back, exactly like a real provider whose response got lost.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from sqlalchemy import select

from ..db import session_scope
from ..models import SimFault, SimRecord
from .base import ActionResult, ConnectorAdapter, ConnectorContext, ConnectorError


def _ref(prefix: str, key: str) -> str:
    return f"{prefix}_{hashlib.sha1(key.encode()).hexdigest()[:10]}"


def take_fault(agency_id, target: str) -> str | None:
    """Consume one injected fault for this target, if any."""
    with session_scope(agency_id) as s:
        f = s.execute(
            select(SimFault).where(SimFault.target == target, SimFault.remaining > 0)
            .order_by(SimFault.created_at).with_for_update(skip_locked=True).limit(1)
        ).scalar_one_or_none()
        if not f:
            return None
        f.remaining -= 1
        return f.fault


class SimBase(ConnectorAdapter):
    id = "sim"
    prefix = "ref"
    kinds: dict[str, str] = {}
    required_scopes: dict[str, str] = {}

    def _auth(self, ctx: ConnectorContext, action: str) -> None:
        if not ctx.secret.startswith("sim-"):
            raise ConnectorError("auth", "Simulated provider rejected the credential.")
        need = self.required_scopes.get(action)
        if need and need not in ctx.scopes:
            raise ConnectorError("scope", f"Account lacks scope '{need}' required for {action}.")

    def build(self, action: str, payload: dict, ref: str) -> dict:
        return dict(payload)

    def execute(self, ctx: ConnectorContext, action: str, payload: dict, idempotency_key: str) -> ActionResult:
        self._auth(ctx, action)
        if action not in self.kinds:
            return self.query(ctx, action, payload)
        fault = take_fault(ctx.agency_id, self.id)
        if fault == "outage":
            raise ConnectorError("unavailable", f"{self.id} is unavailable (simulated outage).")
        with session_scope(ctx.agency_id) as s:
            existing = s.execute(
                select(SimRecord).where(SimRecord.connector_id == self.id,
                                        SimRecord.idempotency_key == idempotency_key)
            ).scalar_one_or_none()
            if existing:  # provider-side idempotency: same key -> same object, no duplicate
                result = ActionResult(existing.provider_ref, {**existing.data, "deduplicated": True})
            else:
                ref = _ref(self.prefix, idempotency_key)
                data = self.build(action, payload, ref)
                s.add(SimRecord(agency_id=ctx.agency_id, connector_id=self.id, kind=self.kinds[action],
                                idempotency_key=idempotency_key, provider_ref=ref, data=data))
                result = ActionResult(ref, data)
        if fault == "timeout_after_commit":
            raise ConnectorError("timeout", f"{self.id} did not answer in time (simulated; the request "
                                            "may have succeeded).")
        return result

    def query(self, ctx: ConnectorContext, action: str, payload: dict) -> ActionResult:
        raise ConnectorError("bad_request", f"Unknown action {action}")

    def lookup(self, ctx: ConnectorContext, idempotency_key: str) -> ActionResult | None:
        with session_scope(ctx.agency_id) as s:
            r = s.execute(select(SimRecord).where(SimRecord.connector_id == self.id,
                                                  SimRecord.idempotency_key == idempotency_key)
                          ).scalar_one_or_none()
            return ActionResult(r.provider_ref, r.data) if r else None

    def read(self, ctx: ConnectorContext, provider_ref: str) -> dict | None:
        with session_scope(ctx.agency_id) as s:
            r = s.execute(select(SimRecord).where(SimRecord.connector_id == self.id,
                                                  SimRecord.provider_ref == provider_ref)).scalar_one_or_none()
            return {**r.data, "status": r.status, "provider_ref": r.provider_ref} if r else None


class SimMail(SimBase):
    id = "sim-mail"
    prefix = "msg"
    kinds = {"send_message": "message"}
    required_scopes = {"send_message": "mail.send"}

    def build(self, action, payload, ref):
        to = payload.get("to", "")
        return {**payload, "delivery": "bounced" if to.endswith("@bounce.example") else "delivered"}

    def query(self, ctx, action, payload):
        if action == "get_message":
            return ActionResult(payload["provider_ref"], self.read(ctx, payload["provider_ref"]) or {})
        return super().query(ctx, action, payload)


class SimCalendar(SimBase):
    id = "sim-calendar"
    prefix = "cal"
    kinds = {"create_event": "calendar_event"}
    required_scopes = {"create_event": "calendar.write", "cancel_event": "calendar.write"}

    def query(self, ctx, action, payload):
        if action == "find_slots":
            # Deterministic: offer weekday 16:00-17:30 IST (10:30-12:00 UTC) slots in the window,
            # skipping slots that already have a booking.
            start = datetime.fromisoformat(payload["window_start"])
            end = datetime.fromisoformat(payload["window_end"])
            minutes = int(payload.get("duration_minutes", 90))
            with session_scope(ctx.agency_id) as s:
                taken = {r.data.get("start") for r in s.execute(
                    select(SimRecord).where(SimRecord.connector_id == self.id, SimRecord.status == "active")
                ).scalars()}
            slots, day = [], start.replace(hour=10, minute=30, second=0, microsecond=0)
            while day < end and len(slots) < int(payload.get("limit", 3)):
                if day >= start and day.weekday() < 5 and day.isoformat() not in taken:
                    slots.append({"start": day.isoformat(), "end": (day + timedelta(minutes=minutes)).isoformat()})
                day += timedelta(days=1)
            return ActionResult("", {"slots": slots})
        if action == "cancel_event":
            with session_scope(ctx.agency_id) as s:
                r = s.execute(select(SimRecord).where(SimRecord.provider_ref == payload["provider_ref"],
                                                      SimRecord.connector_id == self.id)).scalar_one_or_none()
                if r:
                    r.status = "cancelled"
            return ActionResult(payload["provider_ref"], {"status": "cancelled"})
        if action == "get_event":
            return ActionResult(payload["provider_ref"], self.read(ctx, payload["provider_ref"]) or {})
        return super().query(ctx, action, payload)


class SimMeet(SimBase):
    id = "sim-meet"
    prefix = "meet"
    kinds = {"create_meeting": "meeting"}
    required_scopes = {"create_meeting": "meetings.write"}

    def build(self, action, payload, ref):
        code = ref.split("_")[1]
        return {**payload, "join_url": f"https://meet.sim.seva.local/{code[:3]}-{code[3:7]}-{code[7:]}",
                "access": "invited_only"}

    def query(self, ctx, action, payload):
        if action == "get_meeting":
            return ActionResult(payload["provider_ref"], self.read(ctx, payload["provider_ref"]) or {})
        return super().query(ctx, action, payload)


class SampleSms(SimBase):
    """The developer-guide example (docs/integration-guide.md). ~10 lines + a manifest."""

    id = "sample-sms"
    prefix = "sms"
    kinds = {"send_sms": "message"}
    required_scopes = {"send_sms": "sms.send"}
