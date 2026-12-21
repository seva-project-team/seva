"""The marketplace map (REQ-MKT-007) and the coverage view on Insights (REQ-INS-003).

Any signed-in person may read it. It holds only public activity cards (domain/social.opportunity_card) placed at
their taluk, and per-taluk counts of volunteers who chose to be discoverable, with fewer than 10 never counted
exactly. No map tiles or outside map service are used: the browser draws the places itself.
"""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from ..clock import now
from ..db import session_scope
from ..domain import geo, social
from ..models import Agency, Commitment, Opportunity, Shift, VolunteerProfile
from .deps import Ctx, current, require_csrf

router = APIRouter(prefix="/api", dependencies=[Depends(require_csrf)])


def map_data() -> dict:
    with session_scope(bypass_rls=True) as s:  # public cards and per-taluk counts only, chosen in domain/
        at = now(s)
        opps = s.execute(select(Opportunity, Agency).join(Agency, Agency.id == Opportunity.agency_id).where(
            Agency.state == "active", Opportunity.visibility == "public",
            Opportunity.status.in_(social.PUBLIC_STATUSES))).all()
        shifts: dict = defaultdict(list)
        if opps:
            rows = s.execute(select(Shift, func.count(Commitment.id)).outerjoin(
                Commitment, (Commitment.shift_id == Shift.id) & (Commitment.status == "confirmed"))
                .where(Shift.opportunity_id.in_([o.id for o, _ in opps])).group_by(Shift.id)).all()
            for sh, n in rows:
                shifts[sh.opportunity_id].append((sh, n))
        cards = [c for o, a in opps if (c := social.opportunity_card(o, a, shifts[o.id], at))["next"]]
        localities = list(s.execute(select(VolunteerProfile.locality).where(
            VolunteerProfile.discoverable.is_(True), VolunteerProfile.locality != "")).scalars())
    return {**geo.build(cards, localities, geo.load_taluks()), "min_people": social.MIN_PEOPLE}


@router.get("/map")
def marketplace_map(ctx: Ctx = Depends(current)):
    return map_data()
