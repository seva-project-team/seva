"""Certificates and share links on the database (ADR-018, REQ-PAS-002, REQ-PAS-003).

* An NGO withdraws only its own certificates: the NGO session's row-level security hides other NGOs' records, so
  a foreign record id is simply "not found".
* A volunteer creates, lists and switches off only their own share links (personal row-level security).
* Opening a link is the one cross-scope read: it is matched by the hash of the token and returns the fixed,
  minimal view from `domain.sharing.shared_view`. The raw token is returned once, at creation, and never stored.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import secrets
import uuid
from datetime import timedelta

import segno
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..config import get_settings
from ..db import session_scope
from ..domain import placement as P
from ..domain import sharing as D
from ..models import Agency, Membership, ServiceRecord, ShareLink, User
from .timeline import audit


def _digest(token: str) -> str:
    return hmac.new(get_settings().secret_key.encode(), f"share:{token}".encode(), hashlib.sha256).hexdigest()


def qr_svg(text: str) -> str:
    """An inline SVG QR code. Black on white, quiet zone kept, so phone cameras read it on screen and on paper."""
    buf = io.BytesIO()
    # svgns: the SVG must declare its namespace, or browsers refuse it when it is shown as an <img> data URI
    segno.make(text, error="m").save(buf, kind="svg", xmldecl=False, svgns=True, svgclass=None, lineclass=None,
                                     scale=4, dark="#111111", light="#ffffff", border=4)
    return buf.getvalue().decode()


# ---------------------------------------------------------------- certificates (NGO side)


def revoke_certificate(s: Session, record_id: uuid.UUID, actor: str, reason: str) -> ServiceRecord:
    """NGO scope. Withdraws a verified record; its hours leave every total and every share link at once."""
    reason = D.check_revoke_reason(reason)
    r = s.get(ServiceRecord, record_id)  # RLS: another NGO's record is not visible, so it is not found
    if r is None:
        raise D.SharingError("Not found.", 404)
    if r.status != "verified":
        raise D.SharingError("Only a current, verified certificate can be withdrawn.", 409)
    r.status, r.revoked_reason, r.revoked_by, r.revoked_at = "revoked", reason, actor, now(s)
    P.emit(s, type="CreditRevoked", actor_scope=f"agency:{r.agency_id}", to_scope=f"personal:{r.user_id}",
           subject=f"record:{r.id}", correlation_id=f"record:{r.id}",
           payload={"record_id": str(r.id), "minutes": r.verified_minutes, "title": r.title},
           dedupe_key=f"revoked:{r.id}")
    audit(s, scope="agency", agency_id=r.agency_id, actor=actor, action="certificate.revoke", target=str(r.id),
          details={"minutes": r.verified_minutes})
    return r


def agency_records(s: Session) -> list[dict]:
    """NGO scope: this NGO's certificates, newest first, with the name each volunteer shared with this NGO."""
    names = {m.user_id: (m.shared_profile or {}).get("display_name", "Volunteer")
             for m in s.execute(select(Membership)).scalars()}
    recs = s.execute(select(ServiceRecord).where(ServiceRecord.status.in_(("verified", "revoked")))
                     .order_by(ServiceRecord.service_date.desc(), ServiceRecord.created_at.desc())).scalars().all()
    return [{"id": str(r.id), "certificate": D.certificate_number(r.id), "person": names.get(r.user_id, "Volunteer"),
             "title": r.title, "date": r.service_date.isoformat(), "minutes": r.verified_minutes, "status": r.status,
             "revoked_reason": r.revoked_reason, "revoked_by": r.revoked_by} for r in recs]


def _verifier_name(agency_id: uuid.UUID, verified_by: str) -> str:
    """The name the verifying coordinator uses in that NGO (actor labels are "user:<id>"). A narrow lookup of one
    display name; nothing else about the coordinator leaves the NGO."""
    try:
        uid = uuid.UUID(verified_by.removeprefix("user:"))
    except ValueError:
        return verified_by
    with session_scope(bypass_rls=True) as b:
        m = b.execute(select(Membership).where(Membership.agency_id == agency_id, Membership.user_id == uid)
                      ).scalars().first()
        return (m.shared_profile or {}).get("display_name", "") if m else ""


def certificate(s: Session, user: User, record_id: uuid.UUID) -> dict:
    """Personal scope: the printable certificate for one of the volunteer's own records."""
    r = s.get(ServiceRecord, record_id)
    if r is None or r.user_id != user.id:
        raise D.SharingError("Not found.", 404)
    return {"id": str(r.id), "certificate": D.certificate_number(r.id), "name": user.name,
            "organization": r.issuer_name, "title": r.title, "cause": r.cause, "skills": list(r.skills),
            "date": r.service_date.isoformat(), "minutes": r.verified_minutes, "status": r.status,
            "verified_by": _verifier_name(r.agency_id, r.verified_by) or "A coordinator",
            "revoked_reason": r.revoked_reason,
            "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None}


# ---------------------------------------------------------------- share links (volunteer side)


def _out(link: ShareLink, at, names: dict[uuid.UUID, str]) -> dict:
    return {"id": str(link.id), "label": link.label, "status": D.link_status(link.expires_at, link.revoked_at, at),
            "organizations": [names.get(a, "Organization") for a in link.agency_ids],
            "expires_at": link.expires_at.isoformat(), "views": link.views,
            "last_viewed_at": link.last_viewed_at.isoformat() if link.last_viewed_at else None,
            "created_at": link.created_at.isoformat() if link.created_at else None}


def _issuers(s: Session, user: User) -> dict[uuid.UUID, str]:
    """The NGOs that have issued this volunteer a record (the only NGOs a link can be limited to)."""
    return dict(s.execute(select(ServiceRecord.agency_id, ServiceRecord.issuer_name)
                          .where(ServiceRecord.user_id == user.id)).all())


def list_links(s: Session, user: User) -> dict:
    at, issuers = now(s), _issuers(s, user)
    links = s.execute(select(ShareLink).where(ShareLink.user_id == user.id)
                      .order_by(ShareLink.created_at.desc())).scalars().all()
    return {"links": [_out(x, at, issuers) for x in links],
            "organizations": [{"id": str(k), "name": v} for k, v in sorted(issuers.items(), key=lambda kv: kv[1])],
            "expiry_days": list(D.EXPIRY_DAYS)}


def create_link(s: Session, user: User, label: str, agency_ids: list[uuid.UUID], days: int, base_url: str) -> dict:
    """Personal scope. Returns the link and its QR code once; Seva keeps only a hash of the token."""
    D.check_expiry(days)
    issuers = _issuers(s, user)
    if any(a not in issuers for a in agency_ids):
        raise D.SharingError("You can only share records from organizations that have verified your service.")
    token = secrets.token_urlsafe(24)
    link = ShareLink(user_id=user.id, token_hash=_digest(token), label=" ".join(label.split())[:120],
                     agency_ids=sorted(set(agency_ids)), expires_at=now(s) + timedelta(days=days), views=0)
    s.add(link)
    s.flush()
    path = f"/verify/{token}"
    audit(s, scope="personal", user_id=user.id, actor=f"user:{user.id}", action="share_link.create",
          target=str(link.id), details={"days": days, "organizations": len(link.agency_ids)})
    return {**_out(link, now(s), issuers), "link": path, "qr_svg": qr_svg(base_url.rstrip("/") + path)}


def revoke_link(s: Session, user: User, link_id: uuid.UUID) -> dict:
    link = s.get(ShareLink, link_id)
    if link is None or link.user_id != user.id:
        raise D.SharingError("Not found.", 404)
    if link.revoked_at is None:
        link.revoked_at = now(s)
        audit(s, scope="personal", user_id=user.id, actor=f"user:{user.id}", action="share_link.revoke",
              target=str(link.id), details={})
    return _out(link, now(s), _issuers(s, user))


def open_link(s: Session, token: str) -> dict:
    """Cross-scope read for anyone holding the link (run with a bypass session). A link that is unknown, switched
    off or expired shows only that state, nothing about the person."""
    link = s.execute(select(ShareLink).where(ShareLink.token_hash == _digest(token))).scalar_one_or_none()
    if link is None:
        raise D.SharingError("This link doesn't exist.", 404)
    at = now(s)
    status = D.link_status(link.expires_at, link.revoked_at, at)
    if status != "active":
        return {"status": status}
    user = s.get(User, link.user_id)
    if user is None or user.deletion_requested_at is not None or user.purged_at is not None:
        return {"status": "revoked"}
    recs = s.execute(select(ServiceRecord).where(ServiceRecord.user_id == link.user_id)).scalars().all()
    link.views, link.last_viewed_at = link.views + 1, at
    issuer_status = {a.id: a.state for a in s.execute(select(Agency).where(
        Agency.id.in_({r.agency_id for r in recs}))).scalars()} if recs else {}
    view = D.shared_view(recs, link.agency_ids, user.name)
    return {"status": "active", "label": link.label, "expires_at": link.expires_at.isoformat(),
            "checked_at": at.isoformat(), **view,
            # issuer offboarding (ADR-018): show the NGO's true status next to its records
            "issuers": {r.issuer_name: issuer_status.get(r.agency_id, "active") for r in recs
                        if r.issuer_name in view["organizations"]}}
