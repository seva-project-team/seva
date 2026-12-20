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
from ..engine import mfa
from ..models import Agency, Membership, User, WebSession


@dataclass
class Ctx:
    user: User
    session_id: str
    workspace: str  # "personal" | agency uuid
    memberships: list[dict] = field(default_factory=list)
    mfa_pending: bool = False  # signed in with the first factor; the second is still owed (REQ-IDN-004)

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


# While the second factor is owed, only these calls work: enough to show the code screen, check it, or leave.
MFA_OPEN = {("GET", "/api/me"), ("POST", "/api/auth/mfa/verify"), ("GET", "/api/auth/mfa/demo-code"),
            ("POST", "/api/auth/logout"), ("PUT", "/api/me/language")}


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
        pending = user.mfa_enabled_at is not None and ws.mfa_verified_at is None
        s.expunge(user)
    if pending and (request.method, request.url.path) not in MFA_OPEN:
        raise HTTPException(401, "Enter the code from your authenticator app to finish signing in.")
    return Ctx(user, sid, ws.workspace, mems, pending)


def _admin_mfa(ctx: Ctx) -> None:
    if mfa.required_for_admins() and not mfa.is_on(ctx.user):
        raise HTTPException(403, "Turn on two-step sign-in (Privacy, Two-step sign-in) before using admin tools.")


def require_csrf(request: Request) -> None:
    """Browsers can't send custom headers cross-site without CORS approval, so this blocks CSRF."""
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-seva") != "1":
        raise HTTPException(403, "Missing X-Seva header.")


# Use these as Depends(x, scope="function"): the commit in their teardown must finish before the response is
# sent, or a page that reloads straight after a POST can read the old state (tests/unit/test_commit_before_response).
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
    _admin_mfa(ctx)
    with session_scope(agency_id=agency_id) as s:
        yield ctx, s


def reviewer(ctx: Ctx = Depends(current)) -> Ctx:
    if not ctx.user.is_platform_reviewer:
        raise HTTPException(403, "Platform reviewers only.")
    _admin_mfa(ctx)
    return ctx
