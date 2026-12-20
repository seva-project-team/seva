"""Calendar booking state for a shift (REQ-AGT-011, scheduling lane).

A time the scheduling lane proposes is only ever shown as *confirmed* when there is booking evidence: an
outbox row for this shift version that the provider accepted AND an ActionReceipt for it. A sent row with no
receipt is still "proposed": we have not seen proof yet.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActionReceipt, Outbox, Shift

FAILED = ("dead", "cancelled", "blocked")


def key(shift: Shift) -> str:
    """One booking per shift version: a moved shift needs a new booking."""
    return f"cal:{shift.id}:v{shift.version}"


def classify(outbox_status: str | None, has_receipt: bool) -> str:
    """not_booked | proposed | confirmed | failed. Pure, so the rule is unit-tested on its own."""
    if outbox_status is None:
        return "not_booked"
    if outbox_status in FAILED:
        return "failed"
    if outbox_status == "sent" and has_receipt:
        return "confirmed"
    return "proposed"


def status(s: Session, shift: Shift) -> dict:
    ob = s.execute(select(Outbox).where(Outbox.idempotency_key == key(shift))).scalar_one_or_none()
    rc = ob and s.execute(select(ActionReceipt).where(ActionReceipt.outbox_id == ob.id)).scalar_one_or_none()
    state = classify(ob.status if ob else None, rc is not None)
    out = {"state": state, "key": key(shift)}
    if state == "confirmed":
        out.update(provider_ref=rc.provider_ref, verified_by=rc.verified_by, at=rc.at.isoformat())
    return out
