"""The NGO discovery agent's screens (REQ-NGO-006, ADR-025, ADR-031).

Platform reviewers run the agent, read and edit each draft, and approve or drop it; nothing is sent without that
approval, and the send is SIMULATED. The organization's invitation link is public: it can see the invitation,
start a pre-filled registration, or say "don't contact us again".
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..config import get_settings
from ..db import session_scope
from ..domain.discovery import DiscoveryError
from ..engine import discovery
from .deps import Ctx, require_csrf, reviewer

router = APIRouter(prefix="/api", dependencies=[Depends(require_csrf)])


def _run(fn):
    with session_scope(bypass_rls=True) as s:  # platform tables: only platform code behind the reviewer check
        try:
            return fn(s)
        except DiscoveryError as e:
            raise HTTPException(e.status, str(e)) from e


class DraftIn(BaseModel):
    text: str = Field(min_length=20, max_length=2400)


class SkipIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    never: bool = False


class DeclineIn(BaseModel):
    reason: str = Field("", max_length=500)


@router.get("/platform/discovery")
def overview(ctx: Ctx = Depends(reviewer)):
    return _run(discovery.overview)


@router.post("/platform/discovery/run")
def run(ctx: Ctx = Depends(reviewer)):
    return _run(lambda s: discovery.run(s, f"reviewer:{ctx.user.name}"))


@router.put("/platform/discovery/{pid}/draft")
def edit(pid: uuid.UUID, body: DraftIn, ctx: Ctx = Depends(reviewer)):
    return _run(lambda s: discovery.edit_draft(s, pid, body.text, f"reviewer:{ctx.user.name}"))


@router.post("/platform/discovery/{pid}/approve")
def approve(pid: uuid.UUID, request: Request, ctx: Ctx = Depends(reviewer)):
    base = get_settings().public_base_url or str(request.base_url)
    return _run(lambda s: discovery.approve(s, pid, f"reviewer:{ctx.user.name}", base))


@router.post("/platform/discovery/{pid}/skip")
def skip(pid: uuid.UUID, body: SkipIn, ctx: Ctx = Depends(reviewer)):
    return _run(lambda s: discovery.skip(s, pid, f"reviewer:{ctx.user.name}", body.reason, body.never))


@router.get("/ngo-invites/{token}")
def invite(token: str):
    return _run(lambda s: discovery.invite_view(s, token))


@router.post("/ngo-invites/{token}/decline")
def decline(token: str, body: DeclineIn):
    return _run(lambda s: discovery.decline(s, token, body.reason))
