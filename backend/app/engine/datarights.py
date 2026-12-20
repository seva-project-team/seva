"""A person's data rights: export, correction, deletion with a 30-day grace period, and the purge job
(ADR-019, REQ-PRV-007).

* Export: everything Seva holds about the person, read in their own (personal) scope, as one JSON document.
  Secrets (password hash, provider credentials) are never exported.
* Correction: the person edits their name here and their volunteer profile on the Profile page; the copies an
  NGO holds (what they chose to share) are refreshed from it.
* Deletion: starts a 30-day grace period. They stop being discoverable at once and can cancel until the purge.
* Purge (worker job, system scope): after the grace period, personal data is erased and the users row becomes
  an anonymous tombstone, so NGO hour totals stay unchanged. Future commitments are cancelled (the NGO is told a
  place opened up, never why) and open applications and offers are withdrawn.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, inspect, select, text, update
from sqlalchemy.orm import Session

from ..clock import now
from ..domain import placement as P
from ..models import (
    ActivityLog,
    AiAccount,
    AiCall,
    Application,
    Attendance,
    Checkin,
    Commitment,
    ConsentGrant,
    Follow,
    LaneTask,
    Membership,
    Notification,
    Offer,
    ServiceRecord,
    ShareLink,
    Shift,
    Transition,
    User,
    VolunteerProfile,
    WebSession,
)
from .timeline import audit

PURGE_AFTER = timedelta(days=30)
DELETED_NAME = "Deleted volunteer"
EXPORT_FORMAT = "seva-export-v1"
NEVER_EXPORTED = {"password_hash", "secret", "secret_ref", "token", "token_hash", "credentials", "mfa_secret",
                  "mfa_pending_secret", "mfa_recovery", "mfa_last_step"}
# what the person's export contains, table by table (all filtered to their own user id)
EXPORT_TABLES = {
    "profile": VolunteerProfile, "consents": ConsentGrant, "memberships": Membership,
    "applications": Application, "offers": Offer, "commitments": Commitment, "attendance": Attendance,
    "service_records": ServiceRecord, "transitions": Transition, "notifications": Notification,
    "follows": Follow, "assistant_activity": ActivityLog, "assistant_model_calls": AiCall,
    "share_links": ShareLink, "checkins": Checkin,
}
OPEN_APPLICATION = ("submitted", "shortlisted", "offered", "waitlisted")


class DataRightsError(RuntimeError):
    pass


def _value(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (list, tuple)):
        return [_value(x) for x in v]
    return v


def _row(obj) -> dict:
    return {c.key: _value(getattr(obj, c.key)) for c in inspect(obj).mapper.column_attrs
            if c.key not in NEVER_EXPORTED}


def export(s: Session, user: User) -> dict:
    """Run in the person's own scope: row-level security decides what they may read, the filter keeps it theirs."""
    out: dict = {"format": EXPORT_FORMAT, "generated_at": now(s).isoformat(),
                 "account": {k: v for k, v in _row(user).items() if k not in ("is_platform_reviewer",)}}
    for name, model in EXPORT_TABLES.items():
        q = select(model).where(model.user_id == user.id)
        if model in (ActivityLog, AiCall):
            q = q.where(model.agency_id.is_(None))  # mixed tables: only the person's own assistant rows
        out[name] = [_row(r) for r in s.execute(q).scalars()]
    out["ai_accounts"] = [{"id": str(a.id), "provider_id": a.provider_id, "created_at": _value(a.created_at)}
                          for a in s.execute(select(AiAccount).where(AiAccount.user_id == user.id)).scalars()]
    audit(s, scope="personal", user_id=user.id, actor=f"user:{user.id}", action="account.export",
          target=str(user.id), details={"tables": len(EXPORT_TABLES) + 1})
    return out


def correct_name(s: Session, user: User, name: str) -> User:
    name = " ".join(name.split())
    if not 1 <= len(name) <= 200:
        raise DataRightsError("Enter a name between 1 and 200 characters.")
    user.name = name
    p = s.get(VolunteerProfile, user.id)
    if p and not p.display_name:
        p.display_name = name
    audit(s, scope="personal", user_id=user.id, actor=f"user:{user.id}", action="account.correct",
          target=str(user.id), details={"field": "name"})
    return user


def status(user: User) -> dict:
    due = user.deletion_requested_at + PURGE_AFTER if user.deletion_requested_at else None
    return {"deletion_requested_at": _value(user.deletion_requested_at), "purge_on": _value(due),
            "purged": user.purged_at is not None}


def request_deletion(s: Session, user: User, keep_session: str | None = None) -> dict:
    if user.is_platform_reviewer:
        raise DataRightsError("Platform reviewer accounts are removed by the platform, not from here.")
    if user.deletion_requested_at is None:
        user.deletion_requested_at = now(s)
        p = s.get(VolunteerProfile, user.id)
        if p:
            p.discoverable = False  # stop appearing in matching straight away
        s.execute(update(ShareLink).where(ShareLink.user_id == user.id, ShareLink.revoked_at.is_(None))
                  .values(revoked_at=now(s)))  # shared passport links stop working at once
        s.execute(delete(WebSession).where(WebSession.user_id == user.id, WebSession.id != (keep_session or "")))
        audit(s, scope="personal", user_id=user.id, actor=f"user:{user.id}", action="account.delete_requested",
              target=str(user.id), details={"purge_after_days": PURGE_AFTER.days})
    return status(user)


def cancel_deletion(s: Session, user: User) -> dict:
    if user.deletion_requested_at is None:
        raise DataRightsError("No deletion is scheduled.")
    user.deletion_requested_at = None
    audit(s, scope="personal", user_id=user.id, actor=f"user:{user.id}", action="account.delete_cancelled",
          target=str(user.id), details={})
    return status(user)


def due(s: Session) -> list[uuid.UUID]:
    cutoff = now(s) - PURGE_AFTER
    return list(s.execute(select(User.id).where(User.deletion_requested_at <= cutoff,
                                                User.purged_at.is_(None))).scalars())


def purge(s: Session, user_id: uuid.UUID) -> dict:
    """System scope (bypass_rls). Erase personal data; keep anonymous service records for NGO totals."""
    user = s.get(User, user_id)
    if user is None or user.purged_at is not None:
        return {"purged": False}
    t = now(s)
    actor = P.Actor("system:account-purge")
    cancelled = 0
    future = s.execute(select(Commitment).join(Shift, Shift.id == Commitment.shift_id).where(
        Commitment.user_id == user_id, Commitment.status == "confirmed", Shift.starts_at > t)).scalars().all()
    for c in future:
        P.cancel_commitment(s, c.id, actor, reason="account deleted")
        cancelled += 1
    s.execute(update(Offer).where(Offer.user_id == user_id, Offer.status == "open").values(status="withdrawn"))
    s.execute(update(Application).where(Application.user_id == user_id, Application.status.in_(OPEN_APPLICATION))
              .values(status="withdrawn"))
    anon = {"display_name": DELETED_NAME}
    s.execute(update(Application).where(Application.user_id == user_id).values(shared_profile=anon, match_reason=""))
    s.execute(update(Membership).where(Membership.user_id == user_id).values(shared_profile=anon))
    s.execute(update(Membership).where(Membership.user_id == user_id,
                                       Membership.status.in_(["requested", "invited", "active", "suspended"]))
              .values(status="left"))
    personal_tasks = select(LaneTask.id).where(LaneTask.user_id == user_id, LaneTask.scope == "personal")
    s.execute(delete(AiCall).where(AiCall.user_id == user_id, AiCall.agency_id.is_(None)))
    s.execute(delete(ActivityLog).where(ActivityLog.user_id == user_id, ActivityLog.agency_id.is_(None)))
    s.execute(delete(AiCall).where(AiCall.task_id.in_(personal_tasks)))
    s.execute(delete(ActivityLog).where(ActivityLog.task_id.in_(personal_tasks)))
    s.execute(delete(LaneTask).where(LaneTask.id.in_(personal_tasks)))
    # the combined calendar is reachable only through the restricted scheduling functions, which act for the
    # person named in app.user_id (transaction-local here)
    s.execute(text("select set_config('app.user_id', :u, true)"), {"u": str(user_id)})
    for cid in s.execute(select(Commitment.id).where(Commitment.user_id == user_id)).scalars():
        s.execute(text("select sched_release(:c)"), {"c": cid})
    for model in (Notification, Follow, ConsentGrant, WebSession, AiAccount, ShareLink, Checkin):
        s.execute(delete(model).where(model.user_id == user_id))
    s.execute(delete(VolunteerProfile).where(VolunteerProfile.user_id == user_id))
    user.name, user.email, user.phone = DELETED_NAME, None, None
    user.email_verified = user.phone_verified = False
    user.password_hash = "!purged"  # matches no password
    user.mfa_secret = user.mfa_pending_secret = user.mfa_enabled_at = user.mfa_last_step = None
    user.mfa_recovery = []
    user.purged_at = t
    audit(s, scope="platform", user_id=None, actor="system:account-purge", action="account.purged",
          target=str(user_id), details={"cancelled_future_commitments": cancelled})
    return {"purged": True, "cancelled": cancelled}


def purge_due(s: Session) -> int:
    n = 0
    for uid in due(s):
        with s.begin_nested():
            n += 1 if purge(s, uid)["purged"] else 0
    return n
