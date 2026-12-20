"""Demo controls (simulation only). The whole router is absent when SEVA_ENV=production."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import worker
from ..clock import advance, now
from ..config import get_settings
from ..db import session_scope
from ..engine import outcomes, skills
from ..models import BrokerEvent, LaneTask, Outbox, SimFault, SimRecord
from .deps import Ctx, admin_db, current, require_csrf


def _demo_only() -> None:
    if not get_settings().demo_enabled:
        raise HTTPException(404, "Not found.")


router = APIRouter(prefix="/api/demo", dependencies=[Depends(require_csrf), Depends(_demo_only)])


@router.get("/status")
def status(ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        return {
            "now": now(s).isoformat(),
            "queued_tasks": s.execute(select(func.count()).select_from(LaneTask).where(
                LaneTask.status.in_(["pending", "running", "retry_scheduled"]))).scalar(),
            "pending_events": s.execute(select(func.count()).select_from(BrokerEvent).where(
                BrokerEvent.status == "pending")).scalar(),
            "outbox_pending": s.execute(select(func.count()).select_from(Outbox).where(
                Outbox.status.in_(["pending", "sending", "uncertain"]))).scalar(),
            "simulated_messages": s.execute(select(func.count()).select_from(SimRecord).where(
                SimRecord.kind == "message")).scalar(),
            "label": "SIMULATION: no real messages, bookings or payments happen in this demo.",
        }


class ClockIn(BaseModel):
    seconds: int = Field(ge=0, le=60 * 60 * 24 * 30)


@router.post("/clock")
def clock(body: ClockIn, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        return {"now": advance(s, body.seconds).isoformat()}


@router.post("/tick")
def tick(ctx: Ctx = Depends(current)):
    """Run one worker pass now (the real worker also runs in the background)."""
    return {"work_done": worker.drain(10)}


class FaultIn(BaseModel):
    agency_id: str
    target: str
    fault: str = Field(pattern="^(timeout_after_commit|outage)$")


@router.post("/fault")
def fault(body: FaultIn, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        s.add(SimFault(agency_id=body.agency_id, target=body.target, fault=body.fault, remaining=1))
    return {"ok": True}


@router.get("/mailbox")
def mailbox(ctx: Ctx = Depends(current)):
    """What the simulated email provider 'received' (for verifying no duplicates)."""
    with session_scope(bypass_rls=True) as s:
        rows = s.execute(select(SimRecord).where(SimRecord.kind == "message").order_by(SimRecord.created_at.desc())
                         .limit(50)).scalars().all()
        return [{"ref": r.provider_ref, "key": r.idempotency_key, "subject": r.data.get("subject"),
                 "to": r.data.get("to", "")[:2] + "…", "at": r.created_at.isoformat()} for r in rows]


@router.post("/reply-evidence")
def reply_evidence(db=Depends(admin_db, scope="function")):
    """Simulated reply data for the Manager suggestions demo (ADR-021), labelled as simulated.

    Gives this NGO its own invitation wording and 40 fictional invitations for each wording: 20% reply to the
    NGO's version, 70% to the standard one. "Ask the Manager now" then finds the difference with the same
    statistics a real NGO's outcomes would go through."""
    ctx, s = db
    base = skills.get("volunteer_invitation")
    own = skills.effective(s, ctx.agency_id, base.id)
    if own.origin != "agency":
        own = skills.save_version(s, ctx.agency_id, base.id,
                                  {k: v.replace("Hi", "Hello there", 1) for k, v in base.body.items()},
                                  ctx.actor, note="Demo: the NGO's own wording (simulated)")
    tag = uuid.uuid4().hex[:8]
    for version, replies, label in ((own.version, 8, "own"), (base.version, 28, "std")):
        for i in range(40):
            subject = f"offer:demo-{tag}-{label}{i}"
            outcomes.record(s, agency_id=ctx.agency_id, signal="message_queued", subject=subject, lane="communications",
                            dedupe_key=f"demo-{tag}-{label}-m{i}", skill_id=base.id, skill_version=version,
                            data={"simulated": True})
            if i < replies:
                outcomes.record(s, agency_id=ctx.agency_id, signal="offer_accepted", subject=subject,
                                lane="communications", dedupe_key=f"demo-{tag}-{label}-r{i}", data={"simulated": True})
    return {"ok": True, "simulated": True, "own_version": own.version, "standard_version": base.version}
