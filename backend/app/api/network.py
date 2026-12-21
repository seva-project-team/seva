"""The NGO network screens (REQ-NGO-009, ADR-031). Coordinators and admins read it; only admins connect,
answer, end a connection or co-host. Every row is limited by row-level security to the two NGOs in it."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..domain.network import NetworkError
from ..engine import network
from .deps import admin_db, require_csrf, staff_db

router = APIRouter(prefix="/api/agency/network", dependencies=[Depends(require_csrf)])


def _do(fn):
    try:
        return fn()
    except NetworkError as e:
        raise HTTPException(e.status, str(e)) from e


class RequestIn(BaseModel):
    agency_id: uuid.UUID
    message: str = Field("", max_length=1000)


class ChoiceIn(BaseModel):
    choice: str = Field(pattern="^(accept|decline|end|withdraw)$")


class CohostIn(BaseModel):
    connection_id: uuid.UUID
    opportunity_id: uuid.UUID


def _actor(ctx) -> str:
    return f"user:{ctx.user.name}"


@router.get("")
def overview(db=Depends(staff_db, scope="function")):
    ctx, s = db
    return network.overview(s, ctx.agency_id)


@router.post("/requests")
def request(body: RequestIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _do(lambda: network.request(s, ctx.agency_id, body.agency_id, body.message, _actor(ctx)))


@router.post("/{cid}/decide")
def decide(cid: uuid.UUID, body: ChoiceIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _do(lambda: network.decide(s, ctx.agency_id, cid, body.choice, _actor(ctx)))


@router.post("/cohosts")
def cohost(body: CohostIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _do(lambda: network.invite_cohost(s, ctx.agency_id, body.connection_id, body.opportunity_id, _actor(ctx)))


@router.post("/cohosts/{iid}/decide")
def decide_cohost(iid: uuid.UUID, body: ChoiceIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _do(lambda: network.decide_cohost(s, ctx.agency_id, iid, body.choice, _actor(ctx)))
