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
from ..domain import otp
from ..engine import mfa
from ..engine.timeline import audit
from ..models import Membership, OtpChallenge, User, VolunteerProfile, WebSession
from ..security import decrypt_secret, hash_password, new_token, verify_password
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


# ---------------------------------------------------------------- phone number + one-time code (REQ-IDN-004)


class OtpRequestIn(BaseModel):
    phone: str = Field(max_length=30)


class OtpVerifyIn(BaseModel):
    phone: str = Field(max_length=30)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    # only needed the first time a phone number is used: creates the account
    name: str | None = Field(default=None, min_length=2, max_length=120)
    adult_confirmed: bool | None = None


def _phone_or_400(raw: str) -> str:
    phone = otp.normalise_phone(raw)
    if not phone:
        raise HTTPException(400, "Please enter a 10-digit Indian mobile number.")
    return phone


@router.post("/auth/otp/request")
def otp_request(body: OtpRequestIn):
    """Send a one-time code by SMS. SMS is simulated: the demo shows the code on screen.

    The answer is the same whether or not the number already has an account, so it can't be used
    to find out who is registered.
    """
    st = get_settings()
    if not st.demo_enabled:
        # no real SMS provider is connected yet (ADR-023); never pretend a code was sent
        raise HTTPException(503, "Phone sign-in needs an SMS provider, which is not connected yet.")
    phone = _phone_or_400(body.phone)
    code = otp.new_code()
    with session_scope(bypass_rls=True) as s:
        t = now(s)
        recent = s.execute(select(OtpChallenge.created_at).where(
            OtpChallenge.phone == phone, OtpChallenge.created_at > t - otp.REQUEST_WINDOW)).scalars().all()
        if not otp.can_request(list(recent), t):
            raise HTTPException(429, "Too many codes requested. Please wait 15 minutes and try again.")
        # a new code replaces any earlier one for this number
        for old in s.execute(select(OtpChallenge).where(
                OtpChallenge.phone == phone, OtpChallenge.consumed_at.is_(None))).scalars():
            old.consumed_at = t
        s.add(OtpChallenge(phone=phone, code_hash=otp.hash_code(code, phone, st.secret_key),
                           attempts=0, expires_at=t + otp.CODE_TTL, created_at=t))
    return {"ok": True, "sent_to": otp.mask_phone(phone), "expires_in_seconds": int(otp.CODE_TTL.total_seconds()),
            "simulated": True, "demo_code": code}


@router.post("/auth/otp/verify")
def otp_verify(body: OtpVerifyIn, resp: Response):
    """Check the code. Signs in an existing account, or creates one (name + 18+ needed) for a new number."""
    st = get_settings()
    phone = _phone_or_400(body.phone)
    with session_scope(bypass_rls=True) as s:
        t = now(s)
        ch = s.execute(select(OtpChallenge).where(OtpChallenge.phone == phone)
                       .order_by(OtpChallenge.created_at.desc()).limit(1).with_for_update()).scalar_one_or_none()
        if not ch:
            raise HTTPException(400, "Please request a code first.")
        refusal = otp.verify_refusal(ch.attempts, ch.expires_at, ch.consumed_at is not None, t)
        if refusal == "locked":
            raise HTTPException(429, "Too many wrong codes. Please request a new code.")
        if refusal:
            raise HTTPException(400, "This code has expired or was already used. Please request a new one.")
        ch_id = ch.id
        if not otp.code_matches(body.code, phone, st.secret_key, ch.code_hash):
            ch.attempts += 1
            wrong_left = otp.MAX_ATTEMPTS - ch.attempts
        else:
            wrong_left = None
    if wrong_left is not None:
        # raised after the block so the counted attempt is committed, not rolled back
        raise HTTPException(400, f"That code is not right. {wrong_left} tries left." if wrong_left else
                            "That code is not right. Please request a new code.")
    with session_scope(bypass_rls=True) as s:
        t = now(s)
        ch = s.get(OtpChallenge, ch_id, with_for_update=True)
        if ch.consumed_at is not None:  # a parallel request used it first
            raise HTTPException(400, "This code has expired or was already used. Please request a new one.")
        u = s.execute(select(User).where(User.phone == phone)).scalar_one_or_none()
        if u is None:
            if not body.name:
                # the code stays valid so the person can add their name and send it again
                return {"ok": False, "needs_profile": True}
            if not body.adult_confirmed:
                raise HTTPException(400, "The pilot is for adults (18+) only.")
            u = User(email=None, phone=phone, phone_verified=True, name=body.name.strip(), password_hash="")
            s.add(u)
            s.flush()
            s.add(VolunteerProfile(user_id=u.id, display_name=body.name.strip().split()[0], discoverable=False))
        elif u.is_demo and not st.demo_enabled:
            raise HTTPException(403, "Demo identities are disabled in production.")
        u.phone_verified = True
        ch.consumed_at = t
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


# ---------------------------------------------------------------- two-step sign-in (REQ-IDN-004, ADR-023)


class MfaCodeIn(BaseModel):
    code: str | None = Field(default=None, max_length=10)
    recovery_code: str | None = Field(default=None, max_length=20)


def _mfa_status(user, memberships, session_verified: bool) -> dict:
    return {"enabled": mfa.is_on(user), "setup_started": bool(user.mfa_pending_secret),
            "recovery_codes_left": len(user.mfa_recovery or []), "is_admin": mfa.is_admin(user, memberships),
            "required": mfa.required_for_admins() and mfa.is_admin(user, memberships),
            "pending": mfa.is_on(user) and not session_verified}


def _mfa_error(e: mfa.MfaError) -> HTTPException:
    return HTTPException(e.status, str(e))


@router.post("/auth/mfa/setup")
def mfa_setup(ctx: Ctx = Depends(current)):
    """Start setup: a new secret for the authenticator app. It is active only after confirm."""
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, ctx.user.id)
        try:
            out = mfa.start_setup(u)
        except mfa.MfaError as e:
            raise _mfa_error(e) from e
    return {**out, "simulated_authenticator": get_settings().demo_enabled}


@router.post("/auth/mfa/confirm")
def mfa_confirm(body: MfaCodeIn, ctx: Ctx = Depends(current)):
    """First correct code turns it on and returns the recovery codes, shown this once."""
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, ctx.user.id)
        t = now(s)
        try:
            codes = mfa.confirm_setup(u, body.code or "", t)
        except mfa.MfaError as e:
            raise _mfa_error(e) from e
        ws = s.get(WebSession, ctx.session_id)
        ws.mfa_verified_at = t  # this browser just proved the second factor
        # every other browser signed in to this account must now give the second factor too
        for other in s.execute(select(WebSession).where(WebSession.user_id == u.id,
                                                        WebSession.id != ctx.session_id)).scalars():
            other.mfa_verified_at = None
        audit(s, scope="personal", actor=ctx.actor, action="mfa.enabled", user_id=u.id, details={})
    return {"ok": True, "recovery_codes": codes}


@router.post("/auth/mfa/verify")
def mfa_verify(body: MfaCodeIn, resp: Response, ctx: Ctx = Depends(current)):
    """The second step of signing in. Five wrong tries end this browser session."""
    if not ctx.mfa_pending:
        return {"ok": True}
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, ctx.user.id)
        ws = s.get(WebSession, ctx.session_id, with_for_update=True)
        t = now(s)
        try:
            how = mfa.check(u, body.code, body.recovery_code, t)
        except mfa.MfaError as e:
            ws.mfa_failures += 1
            failures = ws.mfa_failures
            if failures >= mfa.MAX_FAILURES:
                s.delete(ws)
            err = e
        else:
            ws.mfa_verified_at = t
            ws.mfa_failures = 0
            audit(s, scope="personal", actor=ctx.actor, action="mfa.verified", user_id=u.id, details={"method": how})
            left = len(u.mfa_recovery or [])
            err = None
    if err is not None:
        if failures >= mfa.MAX_FAILURES:
            resp.delete_cookie(get_settings().session_cookie, path="/")
            raise HTTPException(429, "Too many wrong codes. Please sign in again.")
        raise HTTPException(400, f"{err} {mfa.MAX_FAILURES - failures} tries left.")
    return {"ok": True, "method": how, "recovery_codes_left": left}


@router.post("/auth/mfa/off")
def mfa_off(body: MfaCodeIn, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, ctx.user.id)
        try:
            mfa.turn_off(u, body.code or "", now(s))
        except mfa.MfaError as e:
            raise _mfa_error(e) from e
        audit(s, scope="personal", actor=ctx.actor, action="mfa.disabled", user_id=u.id, details={})
    return {"ok": True}


@router.get("/auth/mfa/demo-code")
def mfa_demo_code(ctx: Ctx = Depends(current)):
    """Simulated authenticator app, demo only: the current code for this account's secret."""
    if not get_settings().demo_enabled:
        raise HTTPException(404, "Not found")
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, ctx.user.id)
        secret = decrypt_secret(u.mfa_pending_secret or u.mfa_secret or "")
        if not secret:
            raise HTTPException(409, "Two-step sign-in is not set up.")
        return {"code": mfa.current_code(secret, now(s)), "simulated": True}


@router.get("/me")
def me(ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        verified = s.get(WebSession, ctx.session_id).mfa_verified_at is not None
    return {
        "mfa": _mfa_status(ctx.user, ctx.memberships, verified),
        "user": {"id": str(ctx.user.id), "name": ctx.user.name, "email": ctx.user.email,
                 "phone": otp.mask_phone(ctx.user.phone) if ctx.user.phone else None,
                 "is_platform_reviewer": ctx.user.is_platform_reviewer, "is_demo": ctx.user.is_demo,
                 "language": ctx.user.preferred_language},
        "workspace": ctx.workspace,
        # nothing about NGOs until the second factor is given
        "memberships": [] if ctx.mfa_pending else ctx.memberships,
        "staff_workspaces": [] if ctx.mfa_pending else [m for m in ctx.memberships if m["status"] == "active"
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
