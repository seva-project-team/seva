"""Sign up, sign in, workspace switching and the local-only demo role switcher."""

from __future__ import annotations

import re
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..clock import now
from ..config import get_settings
from ..db import session_scope
from ..models import Membership, User, VolunteerProfile, WebSession
from ..security import hash_password, new_token, verify_password
from .deps import Ctx, current, require_csrf

router = APIRouter(prefix="/api", dependencies=[Depends(require_csrf)])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class SignupIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)
    adult_confirmed: bool


class LoginIn(BaseModel):
    email: str
    password: str


def _start_session(resp: Response, user_id: uuid.UUID) -> None:
    st = get_settings()
    sid = new_token()
    with session_scope(bypass_rls=True) as s:
        s.add(WebSession(id=sid, user_id=user_id, workspace="personal",
                         expires_at=now(s) + timedelta(hours=st.session_hours)))
    resp.set_cookie(st.session_cookie, sid, httponly=True, samesite="lax", secure=st.env == "production",
                    max_age=st.session_hours * 3600, path="/")


@router.post("/auth/signup")
def signup(body: SignupIn, resp: Response):
    """Independent signup: no NGO needed. Creates one identity + a private volunteer profile."""
    if not body.adult_confirmed:
        raise HTTPException(400, "The pilot is for adults (18+) only.")
    email = body.email.strip().lower()
    if not EMAIL.match(email):
        raise HTTPException(400, "Please enter a valid email address.")
    with session_scope(bypass_rls=True) as s:
        if s.execute(select(User.id).where(User.email == email)).first():
            # do not reveal whether the address is registered beyond what is necessary
            raise HTTPException(409, "An account with this email already exists. Try signing in.")
        u = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password),
                 email_verified=False)
        s.add(u)
        s.flush()
        s.add(VolunteerProfile(user_id=u.id, display_name=body.name.strip().split()[0], discoverable=False))
        uid = u.id
    _start_session(resp, uid)
    return {"ok": True, "note": "Email verification is simulated in the demo."}


@router.post("/auth/login")
def login(body: LoginIn, resp: Response):
    with session_scope(bypass_rls=True) as s:
        u = s.execute(select(User).where(User.email == body.email.strip().lower())).scalar_one_or_none()
        if not u or not verify_password(body.password, u.password_hash):
            raise HTTPException(401, "Email or password is incorrect.")
        if u.is_demo and not get_settings().demo_enabled:
            raise HTTPException(403, "Demo identities are disabled in production.")
        uid = u.id
    _start_session(resp, uid)
    return {"ok": True}


@router.post("/auth/logout")
def logout(resp: Response, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        ws = s.get(WebSession, ctx.session_id)
        if ws:
            s.delete(ws)
    resp.delete_cookie(get_settings().session_cookie, path="/")
    return {"ok": True}


@router.get("/me")
def me(ctx: Ctx = Depends(current)):
    return {
        "user": {"id": str(ctx.user.id), "name": ctx.user.name, "email": ctx.user.email,
                 "is_platform_reviewer": ctx.user.is_platform_reviewer, "is_demo": ctx.user.is_demo,
                 "language": ctx.user.preferred_language},
        "workspace": ctx.workspace,
        "memberships": ctx.memberships,
        "staff_workspaces": [m for m in ctx.memberships if m["status"] == "active"
                             and {"admin", "coordinator"} & set(m["roles"])],
        "demo": get_settings().demo_enabled,
    }


class WorkspaceIn(BaseModel):
    workspace: str  # "personal" or an agency id where the person is staff


@router.post("/me/workspace")
def switch_workspace(body: WorkspaceIn, ctx: Ctx = Depends(current)):
    if body.workspace != "personal":
        try:
            aid = uuid.UUID(body.workspace)
        except ValueError as e:
            raise HTTPException(400, "Unknown workspace.") from e
        if not ({"admin", "coordinator"} & set(ctx.roles_in(aid))):
            raise HTTPException(403, "You are not staff in that organization.")
    with session_scope(bypass_rls=True) as s:
        s.get(WebSession, ctx.session_id).workspace = body.workspace
    return {"workspace": body.workspace}


class LanguageIn(BaseModel):
    language: str = Field(pattern="^(en|kn)$")


@router.put("/me/language")
def set_language(body: LanguageIn, ctx: Ctx = Depends(current)):
    """Saved on the account so the choice follows the person to every device."""
    with session_scope(bypass_rls=True) as s:
        s.get(User, ctx.user.id).preferred_language = body.language
    return {"language": body.language}


# ---------------------------------------------------------------- local-only demo role switcher


def _demo_only() -> None:
    if not get_settings().demo_enabled:
        raise HTTPException(404, "Not found.")


@router.get("/demo/identities", dependencies=[Depends(_demo_only)])
def demo_identities():
    with session_scope(bypass_rls=True) as s:
        users = s.execute(select(User).where(User.is_demo.is_(True)).order_by(User.created_at)).scalars().all()
        out = []
        for u in users:
            roles = s.execute(select(Membership).where(Membership.user_id == u.id)).scalars().all()
            out.append({"email": u.email, "name": u.name, "reviewer": u.is_platform_reviewer,
                        "summary": ", ".join(sorted({r for m in roles for r in m.roles})) or
                        ("platform reviewer" if u.is_platform_reviewer else "no NGO yet")})
        return out


class DemoLoginIn(BaseModel):
    email: str


@router.post("/demo/login", dependencies=[Depends(_demo_only)])
def demo_login(body: DemoLoginIn, resp: Response):
    with session_scope(bypass_rls=True) as s:
        u = s.execute(select(User).where(User.email == body.email, User.is_demo.is_(True))).scalar_one_or_none()
        if not u:
            raise HTTPException(404, "Unknown demo identity.")
        uid = u.id
    _start_session(resp, uid)
    return {"ok": True}
