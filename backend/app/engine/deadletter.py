"""Dead-letter review (ADR-003, ADR-012, REQ-REL-002).

Work that kept failing stops instead of retrying forever:
* outbox rows that reached `outbox.MAX_ATTEMPTS` become `dead`;
* lane tasks that reached their `max_attempts` become `failed`.

An NGO admin sees them in one queue and either replays or discards each one. Replaying an outbox row never
risks a duplicate: it goes back as `uncertain`, so the dispatcher first asks the provider whether the action
already happened (lookup by idempotency key) and only sends if it did not. Each item can be replayed at most
MAX_REPLAYS times; after that it can only be discarded.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..models import ActionReceipt, LaneTask, Outbox
from .timeline import audit, log

MAX_REPLAYS = 3


class DeadLetterError(ValueError):
    pass


def items(s: Session) -> list[dict]:
    """Everything waiting for review in the caller's agency, newest first."""
    out = []
    for o in s.execute(select(Outbox).where(Outbox.status == "dead").order_by(Outbox.created_at.desc())).scalars():
        out.append({"kind": "outbox", "id": str(o.id), "what": f"{o.connector_id}.{o.action}",
                    "error": o.last_error, "attempts": o.attempts, "replays": int((o.result or {}).get("replays", 0)),
                    "key": o.idempotency_key, "at": o.created_at.isoformat()})
    for t in s.execute(select(LaneTask).where(LaneTask.status == "failed", LaneTask.scope == "agency")
                       .order_by(LaneTask.updated_at.desc())).scalars():
        out.append({"kind": "task", "id": str(t.id), "what": f"{t.lane}: {t.objective}", "error": t.last_error,
                    "attempts": t.attempt, "replays": int((t.state or {}).get("_replays", 0)), "key": t.key,
                    "at": t.updated_at.isoformat()})
    return sorted(out, key=lambda x: x["at"], reverse=True)


def _get(s: Session, kind: str, item_id: uuid.UUID):
    row = s.get(Outbox if kind == "outbox" else LaneTask, item_id) if kind in ("outbox", "task") else None
    if row is None or (kind == "outbox" and row.status != "dead") or (kind == "task" and row.status != "failed"):
        raise DeadLetterError("This item is not waiting for review.")
    return row


def replay(s: Session, kind: str, item_id: uuid.UUID, actor: str) -> dict:
    row = _get(s, kind, item_id)
    if kind == "outbox":
        n = int((row.result or {}).get("replays", 0))
        if n >= MAX_REPLAYS:
            raise DeadLetterError(f"Already replayed {n} times; discard it instead.")
        if s.execute(select(ActionReceipt.id).where(ActionReceipt.outbox_id == row.id)).first():
            # we already hold proof it happened: close it as sent instead of asking again
            row.status, row.next_attempt_at = "sent", None
            row.result = {**(row.result or {}), "replays": n + 1}
            log(s, "replayed", f"{actor} replayed {row.connector_id}.{row.action}; a receipt already proves it "
                               "was delivered, so nothing was sent again.", agency_id=row.agency_id,
                data={"outbox_id": str(row.id)})
            audit(s, scope="agency", agency_id=row.agency_id, actor=actor, action="deadletter.replay.outbox",
                  target=str(row.id), details={"replay": n + 1, "receipt": True})
            return {"kind": kind, "id": str(row.id), "replays": n + 1}
        # back as 'uncertain': the dispatcher reconciles by idempotency key before any new send
        row.status, row.attempts, row.next_attempt_at = "uncertain", 0, now(s)
        row.result = {**(row.result or {}), "replays": n + 1, "_prev_status": "uncertain"}
        log(s, "replayed", f"{actor} replayed {row.connector_id}.{row.action}; it is checked with the provider "
                           "before any send.", agency_id=row.agency_id, data={"outbox_id": str(row.id)})
    else:
        n = int((row.state or {}).get("_replays", 0))
        if n >= MAX_REPLAYS:
            raise DeadLetterError(f"Already replayed {n} times; discard it instead.")
        row.status, row.attempt, row.next_wake_at = "pending", 0, now(s)
        row.state = {**(row.state or {}), "_replays": n + 1}
        log(s, "replayed", f"{actor} replayed the {row.lane} lane after: {row.last_error}", task=row)
    audit(s, scope="agency", agency_id=row.agency_id, actor=actor, action=f"deadletter.replay.{kind}",
          target=str(row.id), details={"replay": n + 1})
    return {"kind": kind, "id": str(row.id), "replays": n + 1}


def discard(s: Session, kind: str, item_id: uuid.UUID, actor: str, reason: str = "") -> dict:
    row = _get(s, kind, item_id)
    row.status = "cancelled"
    if kind == "task":
        row.next_wake_at = None
        log(s, "discarded", f"{actor} discarded the failed {row.lane} lane task.", task=row)
    else:
        log(s, "discarded", f"{actor} discarded {row.connector_id}.{row.action}; it will not be sent.",
            agency_id=row.agency_id, data={"outbox_id": str(row.id)})
    audit(s, scope="agency", agency_id=row.agency_id, actor=actor, action=f"deadletter.discard.{kind}",
          target=str(row.id), details={"reason": reason[:200]})
    return {"kind": kind, "id": str(row.id), "status": "cancelled"}
