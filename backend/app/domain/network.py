"""NGO-to-NGO network rules (REQ-NGO-009, ADR-031). Pure functions, no database.

Two verified, active NGOs can connect when both agree. A connection lets each see the other's public profile
and published public activities, and lets one invite the other to co-host an activity. It never shares
volunteers, rosters, applications or records: everything a partner sees is already public on the marketplace.
Either side can end it at any time, which also withdraws every co-hosting invitation between them.
"""

from __future__ import annotations

LIVE = ("pending", "connected")
PROFILE_FIELDS = ("id", "name", "agency_type", "region", "causes", "verification")


class NetworkError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def ineligible(agency) -> str:
    """Why this NGO can't join the network, or "" if it can."""
    if agency is None:
        return "No such organization."
    if agency.state != "active":
        return "Only active organizations can connect."
    if agency.verification in ("", "none"):
        return "Only verified organizations can connect."
    return ""


def profile(agency) -> dict:
    """The partner's public profile: the same fields the marketplace already shows."""
    return {"id": str(agency.id), "name": agency.name, "agency_type": agency.agency_type, "region": agency.region,
            "causes": list(agency.causes or []), "verification": agency.verification}


def other(conn, me) -> object:
    return conn.target_id if conn.requester_id == me else conn.requester_id


def direction(conn, me) -> str:
    return "outgoing" if conn.requester_id == me else "incoming"


def check_request(me_agency, target, live_pairs: set[frozenset]) -> None:
    for a in (me_agency, target):
        why = ineligible(a)
        if why:
            raise NetworkError(why if a is target else f"Your organization can't connect yet: {why}", 409)
    if me_agency.id == target.id:
        raise NetworkError("An organization can't connect to itself.", 422)
    if frozenset((me_agency.id, target.id)) in live_pairs:
        raise NetworkError("There is already a request or connection between these organizations.")


def check_decision(conn, me, choice: str) -> None:
    """accept / decline: only the invited NGO, only while pending. end: either NGO, while pending or connected."""
    if conn is None or me not in (conn.requester_id, conn.target_id):
        raise NetworkError("Not found.", 404)
    if choice in ("accept", "decline"):
        if conn.status != "pending":
            raise NetworkError(f"This request is already {conn.status}.")
        if conn.target_id != me:
            raise NetworkError("Only the invited organization can answer this request.", 403)
    elif choice == "end":
        if conn.status not in LIVE:
            raise NetworkError(f"This connection is already {conn.status}.")
    else:
        raise NetworkError("Unknown choice.", 422)
