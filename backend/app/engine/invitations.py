"""Verified invitation linking (REQ-IDN-003, ADR-004).

An NGO admin invites a person by phone number or email. Seva stores only a hash of that contact and a masked hint
("+91 ••••• •4321", "n•••@example.org"), and a hash of a one-time link token. The person opens the link while
signed in; the invitation links to *their existing account* only if that account has **verified** the same phone
or email (phone: one-time code sign-in; email: verification). Anyone else, or the owner before verifying, gets
nothing: no membership is created and the NGO learns nothing about who opened the link.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..config import get_settings
from ..domain import otp
from ..models import Agency, AgencyInvitation, Membership, User
from .timeline import audit

VALID_FOR = timedelta(days=7)
ROLES = ("volunteer", "coordinator")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InvitationError(RuntimeError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _digest(value: str) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def normalise(channel: str, target: str) -> str:
    if channel == "phone":
        phone = otp.normalise_phone(target)
        if not phone:
            raise InvitationError("Enter a 10-digit Indian mobile number.")
        return phone
    if channel == "email":
        email = (target or "").strip().lower()
        if not EMAIL.match(email):
            raise InvitationError("Enter a valid email address.")
        return email
    raise InvitationError("Invite by phone or email.")


def hint(channel: str, target: str) -> str:
    if channel == "phone":
        return f"+91 ••••• •{target[-4:]}"
    name, _, domain = target.partition("@")
    return f"{name[0]}•••@{domain}"


def create(s: Session, agency_id: uuid.UUID, channel: str, target: str, roles: list[str], actor: str) -> dict:
    """Agency scope. Returns the one-time link token; it is never stored or shown again."""
    roles = sorted(set(roles or ["volunteer"]))
    if not set(roles) <= set(ROLES):
        raise InvitationError("Invitations can give the volunteer or coordinator role; admins are added by hand.")
    value = normalise(channel, target)
    th = _digest(f"{channel}:{value}")
    dupe = s.execute(select(AgencyInvitation).where(AgencyInvitation.target_hash == th,
                                                    AgencyInvitation.status == "pending",
                                                    AgencyInvitation.expires_at > now(s))).scalar_one_or_none()
    if dupe:
        raise InvitationError("This person already has a pending invitation. Revoke it to send a new one.", 409)
    token = secrets.token_urlsafe(24)
    inv = AgencyInvitation(agency_id=agency_id, channel=channel, target_hash=th, target_hint=hint(channel, value),
                           roles=roles, token_hash=_digest(f"token:{token}"), status="pending", invited_by=actor,
                           expires_at=now(s) + VALID_FOR)
    s.add(inv)
    s.flush()
    audit(s, scope="agency", agency_id=agency_id, actor=actor, action="invitation.create", target=str(inv.id),
          details={"channel": channel, "roles": roles})
    return {**out(inv), "token": token, "link": f"/join/{token}"}


def out(inv: AgencyInvitation) -> dict:
    return {"id": str(inv.id), "channel": inv.channel, "hint": inv.target_hint, "roles": list(inv.roles),
            "status": inv.status, "invited_by": inv.invited_by, "expires_at": inv.expires_at.isoformat(),
            "accepted_at": inv.accepted_at.isoformat() if inv.accepted_at else None}


def listing(s: Session) -> list[dict]:
    rows = s.execute(select(AgencyInvitation).order_by(AgencyInvitation.created_at.desc()).limit(100)).scalars()
    return [out(r) for r in rows]


def revoke(s: Session, inv_id: uuid.UUID, actor: str) -> dict:
    inv = s.get(AgencyInvitation, inv_id)
    if not inv or inv.status != "pending":
        raise InvitationError("This invitation is not pending.", 409)
    inv.status = "revoked"
    audit(s, scope="agency", agency_id=inv.agency_id, actor=actor, action="invitation.revoke", target=str(inv.id))
    return out(inv)


def _by_token(s: Session, token: str) -> AgencyInvitation:
    """System scope: the person opening the link is not yet in the agency."""
    inv = s.execute(select(AgencyInvitation).where(AgencyInvitation.token_hash == _digest(f"token:{token}"))
                    ).scalar_one_or_none()
    if not inv:
        raise InvitationError("This invitation link is not valid.", 404)
    if inv.status == "pending" and inv.expires_at <= now(s):
        inv.status = "expired"
    return inv


def _owns(user: User, inv: AgencyInvitation) -> bool:
    """True only for a verified contact with the same hash. Unverified matches count as no match."""
    if inv.channel == "phone":
        value, verified = user.phone, user.phone_verified
    else:
        value, verified = user.email, user.email_verified
    return bool(value and verified and hmac.compare_digest(_digest(f"{inv.channel}:{value}"), inv.target_hash))


def preview(s: Session, token: str, user: User | None) -> dict:
    inv = _by_token(s, token)
    agency = s.get(Agency, inv.agency_id)
    return {"agency": agency.name, "channel": inv.channel, "hint": inv.target_hint, "roles": list(inv.roles),
            "status": inv.status, "expires_at": inv.expires_at.isoformat(),
            "signed_in": user is not None, "can_accept": bool(user and inv.status == "pending" and _owns(user, inv))}


def accept(s: Session, token: str, user: User) -> dict:
    """System scope. Links to the existing account and creates or extends one Membership."""
    inv = _by_token(s, token)
    if inv.status != "pending":
        raise InvitationError(f"This invitation is {inv.status}.", 409)
    if not _owns(user, inv):
        what = "phone number" if inv.channel == "phone" else "email address"
        raise InvitationError(f"Verify the invited {what} on your account first, then open this link again.", 403)
    m = s.execute(select(Membership).where(Membership.user_id == user.id, Membership.agency_id == inv.agency_id)
                  ).scalar_one_or_none()
    if m is None:
        m = Membership(user_id=user.id, agency_id=inv.agency_id, roles=list(inv.roles), status="active",
                       shared_profile={"display_name": user.name})
        s.add(m)
    else:
        m.roles = sorted(set(m.roles or []) | set(inv.roles))
        if m.status in ("requested", "invited", "left"):
            m.status = "active"
    inv.status, inv.accepted_by, inv.accepted_at = "accepted", user.id, now(s)
    audit(s, scope="agency", agency_id=inv.agency_id, user_id=user.id, actor=f"user:{user.id}",
          action="invitation.accept", target=str(inv.id), details={"roles": list(inv.roles)})
    return {"agency_id": str(inv.agency_id), "roles": list(m.roles), "status": m.status}
