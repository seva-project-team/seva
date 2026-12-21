"""The NGO network (REQ-NGO-009, ADR-031): connect, answer, end, and co-host activities.

Runs in the acting NGO's own session, so row-level security already limits connections and co-hosting rows to
the two NGOs in them. A partner's published activities are read as public cards (domain/social), the same as
any marketplace visitor sees, so no private field can reach a partner.
"""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..clock import now
from ..db import session_scope
from ..domain import network as N
from ..domain import social
from ..models import Agency, AgencyConnection, CohostInvite, Commitment, Opportunity, Shift
from . import skills
from .timeline import audit

ACTIVITY = "volunteer activities together"


def _mine(s: Session, me) -> list[AgencyConnection]:
    return list(s.execute(select(AgencyConnection).where(or_(
        AgencyConnection.requester_id == me, AgencyConnection.target_id == me))
        .order_by(AgencyConnection.created_at.desc())).scalars())


def default_message(me: Agency, partner: Agency) -> str:
    """The reviewed partnership-note template (ADR-029), in English with the NGO's own wording rules."""
    skill = skills.get("ngo_partnership_note")
    return skills.fill(skill.body["en"], {"agency": me.name, "partner": partner.name, "title": ACTIVITY})


def public_cards(agency_id) -> list[dict]:
    """A partner's published public activities with upcoming dates, exactly as the marketplace shows them."""
    with session_scope(bypass_rls=True) as s:  # public cards only (domain/social.opportunity_card)
        agency = s.get(Agency, agency_id)
        at = now(s)
        out = []
        for o in s.execute(select(Opportunity).where(Opportunity.agency_id == agency_id)).scalars():
            rows = s.execute(select(Shift, func.count(Commitment.id)).outerjoin(
                Commitment, (Commitment.shift_id == Shift.id) & (Commitment.status == "confirmed"))
                .where(Shift.opportunity_id == o.id).group_by(Shift.id)).all()
            try:
                card = social.opportunity_card(o, agency, [(sh, n) for sh, n in rows], at)
            except social.SocialError:
                continue
            if card["next"]:
                out.append(card)
        return out


def _cohost_out(s: Session, c: CohostInvite, me) -> dict:
    title = s.execute(select(Opportunity.title).where(Opportunity.id == c.opportunity_id)).scalar()
    if title is None:  # the partner's activity: our session can't read it, so use its public card
        title = next((x["title"] for x in public_cards(c.host_id) if x["id"] == str(c.opportunity_id)), "")
    host, partner = s.get(Agency, c.host_id), s.get(Agency, c.partner_id)
    return {"id": str(c.id), "opportunity_id": str(c.opportunity_id), "title": title, "status": c.status,
            "role": "host" if c.host_id == me else "partner", "host": host.name, "partner": partner.name,
            "created_by": c.created_by, "decided_by": c.decided_by}


def overview(s: Session, me) -> dict:
    mine = s.get(Agency, me)
    conns = _mine(s, me)
    live = {N.other(c, me) for c in conns if c.status in N.LIVE}
    connections = []
    for c in conns:
        partner = s.get(Agency, N.other(c, me))
        item = {"id": str(c.id), "status": c.status, "direction": N.direction(c, me), "message": c.message,
                "requested_by": c.requested_by, "decided_by": c.decided_by, "created_at": c.created_at.isoformat(),
                "partner": N.profile(partner)}
        if c.status == "connected":
            item["activities"] = public_cards(partner.id)
        connections.append(item)
    others = s.execute(select(Agency).where(Agency.id != me).order_by(Agency.name)).scalars()
    directory = [N.profile(a) for a in others if not N.ineligible(a) and a.id not in live]
    invites = s.execute(select(CohostInvite).where(or_(CohostInvite.host_id == me, CohostInvite.partner_id == me))
                        .order_by(CohostInvite.created_at.desc())).scalars()
    cohosts = [_cohost_out(s, c, me) for c in invites]
    own = [{"id": str(o.id), "title": o.title} for o in s.execute(select(Opportunity).where(
        Opportunity.agency_id == me, Opportunity.visibility == "public",
        Opportunity.status.in_(social.PUBLIC_STATUSES)).order_by(Opportunity.title)).scalars()]
    return {"me": N.profile(mine), "eligible": not N.ineligible(mine), "why_not": N.ineligible(mine),
            "connections": connections, "directory": directory, "cohosts": cohosts, "my_activities": own}


def _log(s: Session, me, actor: str, action: str, details: dict | None = None) -> None:
    """In the acting NGO's own audit log. The other NGO sees the change on its Network page (who decided, when);
    row-level security keeps each NGO's audit log its own."""
    audit(s, scope="agency", agency_id=me, actor=actor, action=action, details=details or {})


def request(s: Session, me, target_id, message: str, actor: str) -> dict:
    mine, target = s.get(Agency, me), s.get(Agency, target_id)
    live = {frozenset((c.requester_id, c.target_id)) for c in _mine(s, me) if c.status in N.LIVE}
    N.check_request(mine, target, live)
    text = message.strip() or default_message(mine, target)
    problems = skills.check_output(skills.get("ngo_partnership_note"), text, channel="email", language="en")
    problems = [p for p in problems if not p.startswith("Missing required")]
    if problems:
        raise N.NetworkError(" ".join(problems), 422)
    c = AgencyConnection(requester_id=me, target_id=target.id, status="pending", message=text, requested_by=actor)
    s.add(c)
    s.flush()
    _log(s, me, actor, "network.request", {"from": mine.name, "to": target.name})
    return overview(s, me)


def decide(s: Session, me, conn_id, choice: str, actor: str) -> dict:
    c = s.get(AgencyConnection, conn_id)
    N.check_decision(c, me, choice)
    c.status = {"accept": "connected", "decline": "declined", "end": "ended"}[choice]
    c.decided_by, c.decided_at = actor, now(s)
    if choice in ("decline", "end"):
        for inv in s.execute(select(CohostInvite).where(CohostInvite.connection_id == c.id,
                                                        CohostInvite.status.in_(("pending", "accepted")))).scalars():
            inv.status = "withdrawn" if inv.status == "pending" else "ended"
            inv.decided_by, inv.decided_at = actor, now(s)
    _log(s, me, actor, f"network.{choice}")
    return overview(s, me)


def invite_cohost(s: Session, me, conn_id, opportunity_id, actor: str) -> dict:
    c = s.get(AgencyConnection, conn_id)
    if c is None or me not in (c.requester_id, c.target_id):
        raise N.NetworkError("Not found.", 404)
    if c.status != "connected":
        raise N.NetworkError("You can co-host only with a connected organization.")
    o = s.get(Opportunity, opportunity_id)  # our own session: another NGO's activity is invisible here
    if o is None or o.agency_id != me:
        raise N.NetworkError("You can invite a partner only to your own activity.", 404)
    if o.visibility != "public" or o.status not in social.PUBLIC_STATUSES:
        raise N.NetworkError("Only a published public activity can be co-hosted.")
    partner = N.other(c, me)
    if s.execute(select(CohostInvite).where(CohostInvite.opportunity_id == o.id, CohostInvite.partner_id == partner,
                                            CohostInvite.status.in_(("pending", "accepted")))).first():
        raise N.NetworkError("This partner is already invited to this activity.")
    s.add(CohostInvite(connection_id=c.id, opportunity_id=o.id, host_id=me, partner_id=partner, status="pending",
                       created_by=actor))
    _log(s, me, actor, "network.cohost_invite", {"activity": o.title})
    return overview(s, me)


def decide_cohost(s: Session, me, invite_id, choice: str, actor: str) -> dict:
    inv = s.get(CohostInvite, invite_id)
    if inv is None or me not in (inv.host_id, inv.partner_id):
        raise N.NetworkError("Not found.", 404)
    if choice in ("accept", "decline"):
        if inv.partner_id != me:
            raise N.NetworkError("Only the invited partner can answer.", 403)
        if inv.status != "pending":
            raise N.NetworkError(f"This invitation is already {inv.status}.")
        inv.status = "accepted" if choice == "accept" else "declined"
    elif choice == "withdraw":
        if inv.status not in ("pending", "accepted"):
            raise N.NetworkError(f"This invitation is already {inv.status}.")
        inv.status = "withdrawn" if inv.status == "pending" else "ended"
    else:
        raise N.NetworkError("Unknown choice.", 422)
    inv.decided_by, inv.decided_at = actor, now(s)
    _log(s, me, actor, f"network.cohost_{choice}")
    return overview(s, me)


def cohost_names(s: Session, opportunity_id) -> list[str]:
    """Names of NGOs co-hosting an activity, for its public card (call with a bypass session)."""
    rows = s.execute(select(Agency.name).join(CohostInvite, CohostInvite.partner_id == Agency.id).where(
        CohostInvite.opportunity_id == opportunity_id, CohostInvite.status == "accepted")).scalars()
    return sorted(rows)
