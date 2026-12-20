"""Certificates and share links (ADR-018, REQ-PAS-002, REQ-PAS-003): pure rules, no database.

A verified service record *is* the issuing NGO's certificate. A share link is the volunteer's choice of which NGOs'
records someone else may see, for a limited time. What a link shows is fixed here: name, organization, activity,
date, hours and status. Never a phone number, email, address or anything the volunteer told another NGO.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import datetime
from typing import Any

EXPIRY_DAYS = (7, 30, 90, 365)
SHARED_FIELDS = ("organization", "title", "date", "minutes", "status", "certificate")
REVOKE_REASON_MAX = 300


class SharingError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def certificate_number(record_id: uuid.UUID | str) -> str:
    """Short, human-readable reference printed on a certificate (the first 8 hex digits of the record id)."""
    return "SEVA-" + str(record_id).replace("-", "")[:8].upper()


def link_status(expires_at: datetime, revoked_at: datetime | None, at: datetime) -> str:
    """revoked beats expired: a volunteer who switched a link off should see it as switched off."""
    if revoked_at is not None and revoked_at <= at:
        return "revoked"
    return "expired" if at >= expires_at else "active"


def check_expiry(days: int) -> int:
    if days not in EXPIRY_DAYS:
        raise SharingError(f"Choose how long the link works: {', '.join(map(str, EXPIRY_DAYS))} days.")
    return days


def check_revoke_reason(reason: str) -> str:
    reason = " ".join((reason or "").split())
    if not 3 <= len(reason) <= REVOKE_REASON_MAX:
        raise SharingError("Say why the certificate is withdrawn (3 to 300 characters). The volunteer will see it.")
    return reason


def shared_view(records: Iterable[Any], agency_ids: Iterable[uuid.UUID], name: str) -> dict[str, Any]:
    """What a share link shows. Records need agency_id, id, issuer_name, title, service_date, verified_minutes,
    status. Only verified records from the chosen NGOs (all NGOs when none are chosen) are shown or counted."""
    allowed = set(agency_ids)
    rows = [r for r in records if r.status == "verified" and (not allowed or r.agency_id in allowed)]
    rows.sort(key=lambda r: (r.service_date, str(r.id)), reverse=True)
    out = [{"organization": r.issuer_name, "title": r.title, "date": r.service_date.isoformat(),
            "minutes": int(r.verified_minutes), "status": r.status, "certificate": certificate_number(r.id)}
           for r in rows]
    assert all(set(o) == set(SHARED_FIELDS) for o in out)  # the allowlist above is the whole contract
    return {"name": name, "records": out, "total_minutes": sum(o["minutes"] for o in out),
            "organizations": sorted({o["organization"] for o in out})}
