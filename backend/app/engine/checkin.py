"""QR check-in on the database (REQ-PAS-004, issue #46).

* The NGO makes codes for its own shifts only (agency row-level security).
* A volunteer checks in with a code: the code is found by its hash (a narrow cross-scope read), then the person
  must hold a confirmed place on *that* shift. A code for one activity can never check anyone into another.
* One check-in per place; a second scan answers "already checked in". Hours still come only from a coordinator.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..config import get_settings
from ..domain import checkin as D
from ..models import Agency, Checkin, CheckinCode, Commitment, Opportunity, Shift
from .timeline import audit


def _digest(token: str) -> str:
    return hmac.new(get_settings().secret_key.encode(), f"checkin:{token}".encode(), hashlib.sha256).hexdigest()


def _qr(text: str) -> str:
    from .sharing import qr_svg

    return qr_svg(text)


def issue_code(s: Session, shift_id: uuid.UUID, actor: str, base_url: str, lat: float | None = None,
               lng: float | None = None) -> dict:
    """NGO scope. A fresh code for one shift, valid for a few minutes. Returns the token once, as a link + QR."""
    sh = s.get(Shift, shift_id)  # RLS: another NGO's shift is not found
    if sh is None:
        raise D.CheckinError("Not found.", 404)
    at = now(s)
    D.window_check(sh.starts_at, sh.ends_at, at)
    token = secrets.token_urlsafe(18)
    anchor = (lat, lng) if D.valid_point(lat, lng) else (None, None)
    code = CheckinCode(agency_id=sh.agency_id, shift_id=sh.id, token_hash=_digest(token),
                       expires_at=at + D.CODE_TTL, anchor_lat=anchor[0], anchor_lng=anchor[1], created_by=actor)
    s.add(code)
    s.flush()
    path = f"/check-in/{token}"
    return {"link": path, "qr_svg": _qr(base_url.rstrip("/") + path), "expires_at": code.expires_at.isoformat(),
            "refresh_after_seconds": int(D.REFRESH_EVERY.total_seconds()), "proximity": anchor[0] is not None}


def check_in(s: Session, user_id: uuid.UUID, token: str, lat: float | None = None, lng: float | None = None) -> dict:
    """Run with a bypass session: the code belongs to the NGO. Every rule below re-checks who the person is."""
    code = s.execute(select(CheckinCode).where(CheckinCode.token_hash == _digest(token))).scalar_one_or_none()
    if code is None:
        raise D.CheckinError("This check-in code isn't valid. Scan the code the coordinator is showing now.", 404)
    at = now(s)
    if D.code_status(code.expires_at, at) == "expired":
        raise D.CheckinError("This code has expired. Ask the coordinator to show the current one.", 410)
    sh = s.get(Shift, code.shift_id)
    D.window_check(sh.starts_at, sh.ends_at, at)
    c = s.execute(select(Commitment).where(Commitment.shift_id == sh.id, Commitment.user_id == user_id,
                                           Commitment.status.in_(("confirmed", "completed")))).scalar_one_or_none()
    if c is None:
        raise D.CheckinError("You're not on the confirmed list for this activity, so you can't check in here.", 403)
    title = s.get(Opportunity, sh.opportunity_id).title
    org = s.get(Agency, sh.agency_id).name
    done = s.execute(select(Checkin).where(Checkin.commitment_id == c.id)).scalar_one_or_none()
    if done:
        return {"status": "already", "at": done.at.isoformat(), "title": title, "organization": org,
                "near_venue": done.near_venue}
    near = D.near_venue((code.anchor_lat, code.anchor_lng), (lat, lng))  # the reading is used here and dropped
    ci = Checkin(agency_id=sh.agency_id, user_id=user_id, shift_id=sh.id, commitment_id=c.id, code_id=code.id,
                 method="qr", near_venue=near, at=at)
    s.add(ci)
    s.flush()
    audit(s, scope="agency", agency_id=sh.agency_id, actor=f"user:{user_id}", action="attendance.self_checkin",
          target=str(c.id), details={"near_venue": near})
    return {"status": "checked_in", "at": at.isoformat(), "title": title, "organization": org, "near_venue": near}


def for_shift(s: Session, shift_id: uuid.UUID) -> dict[uuid.UUID, dict]:
    """NGO scope: check-ins on one shift, by commitment."""
    return {c.commitment_id: {"at": c.at.isoformat(), "method": c.method, "near_venue": c.near_venue}
            for c in s.execute(select(Checkin).where(Checkin.shift_id == shift_id)).scalars()}
