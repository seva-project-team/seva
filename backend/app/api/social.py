"""Social share cards (REQ-INS-004): a public card for a public activity, and an NGO's monthly impact card.

The public endpoint needs no sign-in and reads with a bypass session, but returns only the fixed public fields
in domain/social.opportunity_card. A volunteer's card for a share link is drawn in their own browser,
so it has no endpoint here.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from ..clock import IST, now
from ..db import session_scope
from ..domain import social
from ..engine import network
from ..models import Agency, Commitment, Opportunity, ServiceRecord, Shift
from .deps import require_csrf, staff_db

router = APIRouter(prefix="/api", dependencies=[Depends(require_csrf)])
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def public_card(oid: uuid.UUID) -> dict:
    with session_scope(bypass_rls=True) as s:  # public fields only, chosen in domain/social.py
        opp = s.get(Opportunity, oid)
        agency = s.get(Agency, opp.agency_id) if opp else None
        rows = s.execute(select(Shift, func.count(Commitment.id)).outerjoin(
            Commitment, (Commitment.shift_id == Shift.id) & (Commitment.status == "confirmed"))
            .where(Shift.opportunity_id == oid).group_by(Shift.id)).all() if opp else []
        card = social.opportunity_card(opp, agency, [(sh, n) for sh, n in rows], now(s))
        return {**card, "cohosts": network.cohost_names(s, opp.id)}  # NGOs co-hosting it (REQ-NGO-009)


def preview_html(oid: str, index_html: str, base_url: str) -> str | None:
    """index.html with link-preview tags for /o/<oid>, or None when that activity isn't public."""
    try:
        card = public_card(uuid.UUID(oid))
    except (ValueError, social.SocialError):
        return None
    return social.inject_head(index_html, card, base_url)


@router.get("/public/opportunities/{oid}")
def public_opportunity(oid: uuid.UUID):
    try:
        return public_card(oid)
    except social.SocialError as e:
        raise HTTPException(e.status, str(e)) from e


@router.get("/agency/share-card")
def impact_card(month: str = "", db=Depends(staff_db, scope="function")):
    """This NGO's month in numbers, safe to post publicly (fewer than 10 volunteers is not counted exactly)."""
    ctx, s = db
    local = now(s).astimezone(IST)
    month = month or f"{local.year:04d}-{local.month:02d}"
    if not MONTH.match(month):
        raise HTTPException(422, "Month must look like 2026-12.")
    y, m = int(month[:4]), int(month[5:])
    start = datetime(y, m, 1, tzinfo=IST)
    end = datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=IST)
    minutes, people, activities = s.execute(select(
        func.coalesce(func.sum(ServiceRecord.verified_minutes), 0), func.count(func.distinct(ServiceRecord.user_id)),
        func.count(func.distinct(ServiceRecord.title))).where(
        ServiceRecord.agency_id == ctx.agency_id, ServiceRecord.status == "verified",
        ServiceRecord.service_date >= start, ServiceRecord.service_date < end)).one()
    return social.impact_card(s.get(Agency, ctx.agency_id).name, month, int(minutes), int(people), int(activities))
