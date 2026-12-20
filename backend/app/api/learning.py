"""The Learning screen's API: an NGO's self-learning loop, its proposals and the evidence behind them (ADR-030).

Staff (admins and coordinators) can read. Only the NGO's admin can run a cycle, pause or resume, revert an
adopted change or decide on a proposal that needs a person (REQ-LRN-006, REQ-LRN-009, REQ-LRN-010).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..engine import learning
from .deps import admin_db, require_csrf, staff_db

router = APIRouter(prefix="/api/agency/learning", dependencies=[Depends(require_csrf)])


class PauseIn(BaseModel):
    paused: bool


class DecideIn(BaseModel):
    choice: str = Field(pattern="^(accept|dismiss)$")


def _call(fn):
    try:
        return fn()
    except learning.LearningError as e:
        raise HTTPException(e.status, str(e)) from e


@router.get("")
def overview(db=Depends(staff_db, scope="function")):
    ctx, s = db
    return _call(lambda: learning.overview(s, ctx.agency_id))


@router.post("/cycle")
def run_cycle(db=Depends(admin_db, scope="function")):
    ctx, s = db
    made = _call(lambda: learning.run_cycle(s, ctx.agency_id, actor=ctx.actor))
    return {"made": [learning.proposal_out(p) for p in made], **learning.overview(s, ctx.agency_id)}


@router.post("/pause")
def pause(body: PauseIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    _call(lambda: learning.set_paused(s, ctx.agency_id, body.paused, ctx.actor))
    return learning.overview(s, ctx.agency_id)


@router.post("/proposals/{pid}/revert")
def revert(pid: uuid.UUID, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return learning.proposal_out(_call(lambda: learning.revert(s, ctx.agency_id, pid, ctx.actor)))


@router.post("/proposals/{pid}/decide")
def decide(pid: uuid.UUID, body: DecideIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return learning.proposal_out(_call(lambda: learning.decide(s, ctx.agency_id, pid, body.choice, ctx.actor)))
