"""Personal workspace: everything a volunteer sees across all their NGOs.

Every query here runs in the person's own scope. Data owned by an NGO is
reached only through the person's projection (their own applications,
offers, commitments, service records) or the restricted functions
(`discover_shifts`, `my_calendar`).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from ..clock import IST, now
from ..db import session_scope, set_scope
from ..domain import placement as P
from ..domain.checkin import CheckinError
from ..domain.passport import summarise as passport_summary
from ..domain.sharing import SharingError
from ..engine import checkin, datarights, invitations, sharing
from ..models import (
    Agency,
    AiAccount,
    Application,
    ConsentGrant,
    Follow,
    Membership,
    Notification,
    Offer,
    ServiceRecord,
    User,
    VolunteerProfile,
)
from ..providers import registry as providers
from .deps import current, personal_db, require_csrf

router = APIRouter(prefix="/api/me", dependencies=[Depends(require_csrf)])
public = APIRouter(prefix="/api", dependencies=[Depends(require_csrf)])


def iso(dt):
    return dt.isoformat() if dt else None


# ---------------------------------------------------------------- profile & privacy


class ProfileIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    skills: list[str] = []
    languages: list[str] = []
    causes: list[str] = []
    locality: str = ""
    remote_ok: bool = True
    availability: list[dict] = []
    weekly_hour_limit: int = Field(0, ge=0, le=80)
    discoverable: bool = False


NO_PROFILE = ("This account is set up for NGO work only, so it has no volunteer profile. "
              "Use a volunteer account to join organizations or apply.")


def _volunteer(s, user_id) -> VolunteerProfile:
    """The caller's volunteer profile, or a clear 409 for staff-only accounts (issue #42). Staff-only accounts
    (NGO admins, coordinators, the platform reviewer) are not given a profile automatically."""
    p = s.get(VolunteerProfile, user_id)
    if p is None:
        raise HTTPException(409, NO_PROFILE)
    return p


def _profile_out(p: VolunteerProfile | None) -> dict:
    if p is None:
        return {"has_profile": False, "message": NO_PROFILE}
    return {"has_profile": True, "display_name": p.display_name, "skills": p.skills, "languages": p.languages,
            "causes": p.causes,
            "locality": p.locality, "remote_ok": p.remote_ok, "availability": p.availability,
            "weekly_hour_limit": p.weekly_hour_limit, "discoverable": p.discoverable,
            "assistant_mode": p.assistant_mode, "assistant_ai": p.assistant_ai}


@router.get("/profile")
def get_profile(db=Depends(personal_db, scope="function")):
    ctx, s = db
    return _profile_out(s.get(VolunteerProfile, ctx.user.id))


@router.put("/profile")
def put_profile(body: ProfileIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    p = _volunteer(s, ctx.user.id)
    for k, v in body.model_dump().items():
        setattr(p, k, [x.strip() for x in v if x.strip()] if isinstance(v, list) and k != "availability" else v)
    p.updated_at = now(s)
    return _profile_out(p)


@router.get("/share-preview")
def share_preview(db=Depends(personal_db, scope="function")):
    """Exactly what an NGO receives when you join or apply. Nothing else is shared."""
    ctx, s = db
    profile = s.get(VolunteerProfile, ctx.user.id)  # staff-only accounts (e.g. the platform reviewer) have none
    return {"fields": P.share_preview(profile) if profile else {},
            "never_shared": ["email", "phone", "other organizations", "calendar", "AI settings", "locality"]}


@router.get("/consents")
def consents(db=Depends(personal_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(ConsentGrant, Agency).outerjoin(Agency, Agency.id == ConsentGrant.agency_id)
                     .where(ConsentGrant.user_id == ctx.user.id).order_by(ConsentGrant.created_at)).all()
    return [{"id": str(c.id), "purpose": c.purpose, "channel": c.channel, "organization": a.name if a else "Seva",
             "agency_id": str(c.agency_id) if c.agency_id else None, "revoked": c.revoked_at is not None,
             "created_at": iso(c.created_at)} for c, a in rows]


class ConsentIn(BaseModel):
    agency_id: uuid.UUID | None = None
    purpose: str = Field(pattern="^(contact|share_profile|discovery)$")
    channel: str = Field("email", pattern="^(email|in_app)$")


@router.post("/consents")
def add_consent(body: ConsentIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    c = ConsentGrant(user_id=ctx.user.id, agency_id=body.agency_id, purpose=body.purpose, channel=body.channel)
    s.add(c)
    s.flush()
    return {"id": str(c.id)}


@router.post("/consents/{cid}/revoke")
def revoke_consent(cid: uuid.UUID, db=Depends(personal_db, scope="function")):
    """Takes effect immediately: the outbox re-checks consent right before every send."""
    ctx, s = db
    c = s.get(ConsentGrant, cid)
    if not c or c.user_id != ctx.user.id:
        raise HTTPException(404, "Not found.")
    c.revoked_at = now(s)
    return {"ok": True}


# ---------------------------------------------------------------- discovery & organizations


@router.get("/discover")
def discover(q: str = "", cause: str = "", skill: str = "", mode: str = "", language: str = "",
             date: str = "", db=Depends(personal_db, scope="function")):
    ctx, s = db
    rows = s.execute(text("select * from discover_shifts()")).mappings().all()
    prof = s.get(VolunteerProfile, ctx.user.id)
    # oldest first, so a new application after a withdrawn one wins (issue #59)
    applied = {a.shift_id: a.status for a in s.execute(select(Application).where(
        Application.user_id == ctx.user.id).order_by(Application.created_at)).scalars()}
    out = []
    for r in rows:
        if r["starts_at"] <= now(s):
            continue
        if q and q.lower() not in (r["title"] + " " + r["description"] + " " + r["agency_name"]).lower():
            continue
        if cause and r["cause"] != cause:
            continue
        if skill and skill not in (r["skills"] or []):
            continue
        if mode and r["mode"] != mode:
            continue
        if language and language not in (r["languages"] or []):
            continue
        if date and r["starts_at"].astimezone(IST).date().isoformat() != date:
            continue
        fit = sorted(set(r["skills"] or []) & set(prof.skills if prof else []))
        free = s.execute(text("select sched_is_free(:u,:a,:b)"),
                         {"u": ctx.user.id, "a": r["starts_at"], "b": r["ends_at"]}).scalar()
        why = []
        if fit:
            why.append("matches your skills: " + ", ".join(fit))
        if prof and set(r["languages"] or []) & set(prof.languages):
            why.append("in a language you speak")
        out.append({**{k: (iso(v) if isinstance(v, datetime) else (str(v) if isinstance(v, uuid.UUID) else v))
                       for k, v in r.items()},
                    "why": why, "fits_calendar": bool(free), "my_status": applied.get(r["shift_id"])})
    return out


@public.get("/organizations")
def organizations(db=Depends(personal_db, scope="function")):
    ctx, s = db
    agencies = s.execute(select(Agency).where(Agency.state == "active").order_by(Agency.name)).scalars().all()
    mine = {m.agency_id: m for m in s.execute(select(Membership).where(Membership.user_id == ctx.user.id)).scalars()}
    follows = set(s.execute(select(Follow.agency_id).where(Follow.user_id == ctx.user.id)).scalars())
    return [{"id": str(a.id), "name": a.name, "causes": a.causes, "region": a.region,
             "verification": a.verification, "membership_policy": (a.wizard or {}).get("membership_policy",
                                                                                         "approval"),
             "my_membership": {"status": mine[a.id].status, "roles": mine[a.id].roles} if a.id in mine else None,
             "following": a.id in follows} for a in agencies]


class JoinIn(BaseModel):
    share_fields: list[str] = ["display_name", "skills", "languages"]
    email_contact: bool = False


@public.post("/organizations/{agency_id}/join")
def join(agency_id: uuid.UUID, body: JoinIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    prof = _volunteer(s, ctx.user.id)
    set_scope(s, agency_id, ctx.user.id)
    m = P.request_membership(s, ctx.user.id, agency_id, P.share_preview(prof, body.share_fields))
    if body.email_contact:
        s.add(ConsentGrant(user_id=ctx.user.id, agency_id=agency_id, purpose="contact", channel="email"))
    return {"status": m.status}


@public.post("/organizations/{agency_id}/leave")
def leave(agency_id: uuid.UUID, db=Depends(personal_db, scope="function")):
    ctx, s = db
    set_scope(s, agency_id, ctx.user.id)
    return P.leave(s, ctx.user.id, agency_id)


@public.post("/organizations/{agency_id}/follow")
def follow(agency_id: uuid.UUID, db=Depends(personal_db, scope="function")):
    ctx, s = db
    f = s.execute(select(Follow).where(Follow.user_id == ctx.user.id, Follow.agency_id == agency_id)
                  ).scalar_one_or_none()
    if f:
        s.delete(f)
        return {"following": False}
    s.add(Follow(user_id=ctx.user.id, agency_id=agency_id))
    return {"following": True}


# ---------------------------------------------------------------- applications, offers, calendar


class ApplyIn(BaseModel):
    share_fields: list[str] = ["display_name", "skills", "languages"]


@public.post("/shifts/{shift_id}/apply")
def apply(shift_id: uuid.UUID, body: ApplyIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    prof = _volunteer(s, ctx.user.id)
    info = P.visible_shift(s, shift_id)
    if not info:
        raise HTTPException(404, "This shift isn't open to you.")
    set_scope(s, info["agency_id"], ctx.user.id)
    app = P.apply(s, ctx.user.id, shift_id, P.share_preview(prof, body.share_fields))
    return {"application_id": str(app.id), "status": app.status}


@router.get("/applications")
def my_applications(db=Depends(personal_db, scope="function")):
    ctx, s = db
    shifts = {r["shift_id"]: r for r in s.execute(text("select * from discover_shifts()")).mappings()}
    apps = s.execute(select(Application).where(Application.user_id == ctx.user.id)
                     .order_by(Application.created_at.desc())).scalars().all()
    offers = {o.application_id: o for o in s.execute(select(Offer).where(Offer.user_id == ctx.user.id)).scalars()}
    out = []
    for a in apps:
        sh = shifts.get(a.shift_id) or {}
        o = offers.get(a.id)
        out.append({"id": str(a.id), "status": a.status, "source": a.source, "shift_id": str(a.shift_id),
                    "title": sh.get("title"), "organization": sh.get("agency_name"),
                    "starts_at": iso(sh.get("starts_at")),
                    "ends_at": iso(sh.get("ends_at")), "area": sh.get("area"), "match_reason": a.match_reason,
                    "offer": {"id": str(o.id), "status": o.status, "expires_at": iso(o.expires_at)} if o else None,
                    "fits_calendar": bool(s.execute(text("select sched_is_free(:u,:a,:b)"), {
                        "u": ctx.user.id, "a": sh["starts_at"], "b": sh["ends_at"]}).scalar()) if sh else None})
    return out


class AcceptIn(BaseModel):
    replaces: uuid.UUID | None = None


@router.post("/offers/{offer_id}/accept")
def accept(offer_id: uuid.UUID, body: AcceptIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    o = s.get(Offer, offer_id)
    if not o or o.user_id != ctx.user.id:
        raise HTTPException(404, "Offer not found.")
    set_scope(s, o.agency_id, ctx.user.id)
    c = P.accept_offer(s, ctx.user.id, offer_id, replaces=body.replaces)
    return {"commitment_id": str(c.id), "status": "confirmed"}


@router.post("/offers/{offer_id}/decline")
def decline(offer_id: uuid.UUID, db=Depends(personal_db, scope="function")):
    ctx, s = db
    P.decline_offer(s, ctx.user.id, offer_id)
    return {"status": "declined", "note": "The organization sees only that you declined, never why."}


@router.post("/applications/{app_id}/withdraw")
def withdraw(app_id: uuid.UUID, db=Depends(personal_db, scope="function")):
    ctx, s = db
    P.withdraw(s, ctx.user.id, app_id)
    return {"status": "withdrawn"}


@router.get("/calendar")
def calendar(db=Depends(personal_db, scope="function")):
    ctx, s = db
    rows = s.execute(text("select * from my_calendar()")).mappings().all()
    return [{k: (iso(v) if isinstance(v, datetime) else (str(v) if isinstance(v, uuid.UUID) else v))
             for k, v in r.items()} for r in rows]


@router.post("/commitments/{cid}/cancel")
def cancel(cid: uuid.UUID, db=Depends(personal_db, scope="function")):
    ctx, s = db
    row = s.execute(text("select agency_id from my_calendar() where commitment_id = :c"), {"c": cid}).first()
    if not row:
        raise HTTPException(404, "Not found.")
    set_scope(s, row[0], ctx.user.id)
    P.cancel_commitment(s, cid, P.Actor(f"user:{ctx.user.id}", ctx.user.id))
    return {"status": "cancelled"}


# ---------------------------------------------------------------- inbox, passport, assistant


@router.get("/notifications")
def notifications(db=Depends(personal_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(Notification).where(Notification.user_id == ctx.user.id)
                     .order_by(Notification.created_at.desc()).limit(100)).scalars().all()
    return [{"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "data": n.data,
             "read": n.read_at is not None, "created_at": iso(n.created_at)} for n in rows]


@router.post("/notifications/read-all")
def read_all(db=Depends(personal_db, scope="function")):
    ctx, s = db
    for n in s.execute(select(Notification).where(Notification.user_id == ctx.user.id,
                                                  Notification.read_at.is_(None))).scalars():
        n.read_at = now(s)
    return {"ok": True}


@router.get("/passport")
def passport(db=Depends(personal_db, scope="function")):
    """Verified service across every NGO. Only the volunteer sees this combined view."""
    ctx, s = db
    recs = s.execute(select(ServiceRecord).where(ServiceRecord.user_id == ctx.user.id)
                     .order_by(ServiceRecord.service_date.desc(), ServiceRecord.version.desc())).scalars().all()
    return {**passport_summary(recs),
            "records": [{"id": str(r.id), "organization": r.issuer_name, "title": r.title, "cause": r.cause,
                         "skills": r.skills, "date": iso(r.service_date), "minutes": r.verified_minutes,
                         "status": r.status, "version": r.version, "revoked_reason": r.revoked_reason,
                         "corrects": str(r.corrects_id) if r.corrects_id else None} for r in recs]}


# ---------------------------------------------------------------- certificates and share links (ADR-018)


def _share(fn):
    try:
        return fn()
    except SharingError as e:
        raise HTTPException(e.status, str(e)) from e


@router.get("/passport/records/{rid}/certificate")
def my_certificate(rid: uuid.UUID, db=Depends(personal_db, scope="function")):
    """Printable certificate for one of your own records (REQ-PAS-002). The issuing NGO's name is on it."""
    ctx, s = db
    return _share(lambda: sharing.certificate(s, ctx.user, rid))


class ShareLinkIn(BaseModel):
    label: str = Field("", max_length=120)
    organizations: list[uuid.UUID] = []  # empty: every NGO that has verified your service
    days: int = 30


@router.get("/share-links")
def my_share_links(db=Depends(personal_db, scope="function")):
    ctx, s = db
    return sharing.list_links(s, ctx.user)


@router.post("/share-links")
def create_share_link(body: ShareLinkIn, request: Request, db=Depends(personal_db, scope="function")):
    """A link that shows only the records you choose, until it expires or you switch it off (REQ-PAS-003)."""
    ctx, s = db
    return _share(lambda: sharing.create_link(s, ctx.user, body.label, body.organizations, body.days,
                                              str(request.base_url)))


@router.post("/share-links/{lid}/revoke")
def revoke_share_link(lid: uuid.UUID, db=Depends(personal_db, scope="function")):
    ctx, s = db
    return _share(lambda: sharing.revoke_link(s, ctx.user, lid))


class AssistantIn(BaseModel):
    mode: str = Field(pattern="^(discover_only|draft_application)$")  # auto-apply: M2 behind consent
    account_id: str | None = None
    model: str | None = None
    effort: str = "provider_default"


@router.get("/assistant")
def assistant(db=Depends(personal_db, scope="function")):
    ctx, s = db
    p = s.get(VolunteerProfile, ctx.user.id)
    profiles = []
    for a in s.execute(select(AiAccount).where(AiAccount.status == "connected")).scalars():
        if a.scope == "platform" or (a.scope == "personal" and a.user_id == ctx.user.id):
            ad = providers.adapter(a.provider_id)
            profiles.append({"account_id": str(a.id), "label": a.label, "scope": a.scope,
                             "provider": a.provider_id, "simulated": bool(ad and ad.simulated),
                             "models": a.models_cache})
    return {"mode": p.assistant_mode if p else None, "ai": p.assistant_ai if p else None,
            "has_profile": p is not None, "profiles": profiles,
            "modes": [{"id": "discover_only", "label": "Recommend only (default)"},
                      {"id": "draft_application", "label": "Prepare applications for me to send"},
                      {"id": "submit_within_rules", "label": "Apply within my rules (planned, M2)",
                       "available": False},
                      {"id": "accept_within_instructions", "label": "Accept on my behalf (not offered)",
                       "available": False}],
            "note": "Your assistant uses your own or an approved platform model profile, never an NGO's."}


@router.put("/assistant")
def put_assistant(body: AssistantIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    p = _volunteer(s, ctx.user.id)
    p.assistant_mode = body.mode
    p.assistant_ai = {"account_id": body.account_id, "model": body.model, "effort": body.effort}
    return {"ok": True}


@router.get("/activity")
def my_activity(db=Depends(personal_db, scope="function")):
    """What your personal assistant did (personal scope only)."""
    from ..models import ActivityLog

    ctx, s = db
    rows = s.execute(select(ActivityLog).where(ActivityLog.user_id == ctx.user.id, ActivityLog.agency_id.is_(None))
                     .order_by(ActivityLog.at.desc()).limit(50)).scalars().all()
    return [{"at": iso(r.at), "lane": r.lane, "kind": r.kind, "message": r.message} for r in rows]



# ---------------------------------------------------------------- invitation links (REQ-IDN-003)


def _maybe_user(request: Request):
    try:
        return current(request).user
    except HTTPException:
        return None


@public.get("/invitations/{token}")
def invitation_preview(token: str, request: Request):
    user = _maybe_user(request)
    with session_scope(bypass_rls=True) as s:  # matched by token; the person is not yet in the agency
        try:
            return invitations.preview(s, token, user)
        except invitations.InvitationError as e:
            raise HTTPException(e.status, str(e)) from e


@public.post("/invitations/{token}/accept")
def invitation_accept(token: str, request: Request):
    user = current(request).user
    with session_scope(bypass_rls=True) as s:
        try:
            return invitations.accept(s, token, s.get(User, user.id))
        except invitations.InvitationError as e:
            raise HTTPException(e.status, str(e)) from e


class CheckinIn(BaseModel):
    lat: float | None = Field(None, ge=-90, le=90)  # optional, used once for "near the venue" and not stored
    lng: float | None = Field(None, ge=-180, le=180)


@public.post("/check-in/{token}")
def self_checkin(token: str, body: CheckinIn, request: Request):
    """A confirmed volunteer scans the code at the venue (REQ-PAS-004). This records arrival only; hours are
    credited when a coordinator verifies attendance."""
    user = current(request).user
    if not 16 <= len(token) <= 64:
        raise HTTPException(404, "This check-in code isn't valid. Scan the code the coordinator is showing now.")
    with session_scope(bypass_rls=True) as s:  # the code is the NGO's; check_in re-checks the person's own place
        try:
            return checkin.check_in(s, user.id, token, body.lat, body.lng)
        except CheckinError as e:
            raise HTTPException(e.status, str(e)) from e


@public.get("/share/{token}")
def open_share_link(token: str):
    """Anyone with the link sees name, organization, activity, date, hours and status only (REQ-PAS-003)."""
    if not 16 <= len(token) <= 64:
        raise HTTPException(404, "This link doesn't exist.")
    with session_scope(bypass_rls=True) as s:  # matched by the token's hash; returns the fixed minimal view
        try:
            return sharing.open_link(s, token)
        except SharingError as e:
            raise HTTPException(e.status, str(e)) from e


# ---------------------------------------------------------------- your data (ADR-019, REQ-PRV-007)


class NameIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class DeleteIn(BaseModel):
    confirm: str


def _me(s, ctx) -> User:
    return s.get(User, ctx.user.id)


@router.get("/data")
def data_status(db=Depends(personal_db, scope="function")):
    ctx, s = db
    return datarights.status(_me(s, ctx))


@router.get("/data/export")
def data_export(db=Depends(personal_db, scope="function")):
    ctx, s = db
    body = datarights.export(s, _me(s, ctx))
    return JSONResponse(body, headers={"Content-Disposition": 'attachment; filename="seva-my-data.json"',
                                       "Cache-Control": "no-store"})


@router.put("/data/name")
def data_name(body: NameIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    try:
        u = datarights.correct_name(s, _me(s, ctx), body.name)
    except datarights.DataRightsError as e:
        raise HTTPException(400, str(e)) from e
    return {"name": u.name}


@router.post("/data/delete")
def data_delete(body: DeleteIn, db=Depends(personal_db, scope="function")):
    ctx, s = db
    if body.confirm != "DELETE":
        raise HTTPException(400, "Type DELETE to confirm.")
    try:
        return datarights.request_deletion(s, _me(s, ctx), keep_session=ctx.session_id)
    except datarights.DataRightsError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/data/delete/cancel")
def data_delete_cancel(db=Depends(personal_db, scope="function")):
    ctx, s = db
    try:
        return datarights.cancel_deletion(s, _me(s, ctx))
    except datarights.DataRightsError as e:
        raise HTTPException(409, str(e)) from e
