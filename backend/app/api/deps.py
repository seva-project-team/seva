"""Request context: who is calling, which workspace they act in, and a correctly scoped DB session.

Two modes, kept visibly separate (a dual-role person switches between them):
* personal  – session scoped to the person (app.user_id). Sees their own data across NGOs.
* agency    – session scoped to one NGO (app.agency_id) and NOT to the person, so a coordinator's
              own volunteer life at other NGOs never leaks into the NGO screens.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..config import get_settings
from ..db import session_scope
from ..models import Agency, Membership, User, WebSession


@dataclass
class Ctx:
    user: User
    session_id: str
    workspace: str  # "personal" | agency uuid
    memberships: list[dict] = field(default_factory=list)

    @property
    def agency_id(self) -> uuid.UUID | None:
        return None if self.workspace == "personal" else uuid.UUID(self.workspace)

    def roles_in(self, agency_id) -> list[str]:
        for m in self.memberships:
            if m["agency_id"] == str(agency_id) and m["status"] == "active":
                return m["roles"]
        return []

    @property
    def actor(self) -> str:
        return f"user:{self.user.id}"


def current(request: Request) -> Ctx:
    sid = request.cookies.get(get_settings().session_cookie)
    if not sid:
        raise HTTPException(401, "Please sign in.")
    with session_scope(bypass_rls=True) as s:  # authentication itself is a platform function
        ws = s.get(WebSession, sid)
        if not ws or ws.expires_at <= now(s):
            raise HTTPException(401, "Your session expired. Please sign in again.")
        user = s.get(User, ws.user_id)
        rows = s.execute(select(Membership, Agency).join(Agency, Agency.id == Membership.agency_id)
                         .where(Membership.user_id == user.id)).all()
        mems = [{"agency_id": str(a.id), "agency_name": a.name, "agency_state": a.state, "roles": list(m.roles),
                 "status": m.status} for m, a in rows]
        s.expunge(user)
        return Ctx(user, sid, ws.workspace, mems)


def require_csrf(request: Request) -> None:
    """Browsers can't send custom headers cross-site without CORS approval, so this blocks CSRF."""
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-seva") != "1":
        raise HTTPException(403, "Missing X-Seva header.")


def personal_db(ctx: Ctx = Depends(current)) -> Iterator[tuple[Ctx, Session]]:
    with session_scope(user_id=ctx.user.id) as s:
        yield ctx, s


def staff_db(ctx: Ctx = Depends(current)) -> Iterator[tuple[Ctx, Session]]:
    """NGO workspace, coordinator or admin. Membership is re-checked on every request."""
    agency_id = ctx.agency_id
    if agency_id is None:
        raise HTTPException(409, "Switch to an organization workspace first.")
    roles = ctx.roles_in(agency_id)
    if not ({"coordinator", "admin"} & set(roles)):
        raise HTTPException(403, "You don't have staff access to this organization.")
    with session_scope(agency_id=agency_id) as s:
        yield ctx, s


def admin_db(ctx: Ctx = Depends(current)) -> Iterator[tuple[Ctx, Session]]:
    agency_id = ctx.agency_id
    if agency_id is None or "admin" not in ctx.roles_in(agency_id):
        raise HTTPException(403, "Only this organization's administrators can change settings.")
    with session_scope(agency_id=agency_id) as s:
        yield ctx, s


def reviewer(ctx: Ctx = Depends(current)) -> Ctx:
    if not ctx.user.is_platform_reviewer:
        raise HTTPException(403, "Platform reviewers only.")
    return ctx
