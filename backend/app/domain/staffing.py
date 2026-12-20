"""Staffing board for one shift (REQ-NGO-008): pure functions over the NGO's own roster.

Stages follow the placement lifecycle a coordinator already knows:
applied (waiting for you) → invited (offer open) → confirmed → checked in → hours verified, with a waitlist
beside it. A person whose acceptance was refused because of a clash elsewhere simply stays "invited": the board
has no stage, label or count that could reveal another NGO's commitment (REQ-SCH-003).

Next steps are plain suggestions with the action that fixes each gap. Nothing here acts on its own.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

STAGES = ("applied", "invited", "waitlist", "confirmed", "checked_in", "verified")


@dataclass(frozen=True)
class Row:
    """One application on the roster, as the NGO already sees it."""

    application_status: str  # submitted | offered | accepted | waitlisted | declined | withdrawn | expired | ...
    offer_status: str | None = None  # open | consumed | declined | expired | withdrawn
    commitment_status: str | None = None  # confirmed | completed | cancelled
    attendance: str | None = None  # present | absent | disputed
    verified_minutes: int = 0
    key: str = ""  # the application id, so a next step can name who to offer a place to


def stage(r: Row) -> str | None:
    """Where a person is now, or None if they've left this shift (declined, expired, cancelled, absent)."""
    if r.attendance == "present":
        return "verified" if r.verified_minutes > 0 else "checked_in"
    if r.attendance in ("absent", "disputed"):
        return None
    if r.commitment_status in ("confirmed", "completed"):
        return "confirmed"
    if r.commitment_status == "cancelled":
        return None
    if r.offer_status == "open":
        return "invited"
    if r.application_status == "waitlisted":
        return "waitlist"
    if r.application_status == "submitted" and r.offer_status is None:
        return "applied"
    return None


def board(rows: Iterable[Row], capacity: int, started: bool, suggestions_available: int = 0) -> dict[str, Any]:
    """Counts per stage, seats, and the next steps that would close each gap."""
    rows = list(rows)
    counts = dict.fromkeys(STAGES, 0)
    minutes = 0
    for r in rows:
        st = stage(r)
        if st:
            counts[st] += 1
        if st == "verified":
            minutes += r.verified_minutes
    filled = counts["confirmed"] + counts["checked_in"] + counts["verified"]
    open_seats = max(0, capacity - filled)
    short = max(0, open_seats - counts["invited"])  # seats not covered even if every open invitation is accepted
    steps: list[dict[str, Any]] = []
    if not started:
        applied = [r.key for r in rows if stage(r) == "applied"]
        waiting = [r.key for r in rows if stage(r) == "waitlist"]
        if open_seats and applied:
            n = min(open_seats, len(applied))
            steps.append({"code": "offer_applicants", "count": n, "action": "offer", "targets": applied[:n]})
        if short and waiting:
            n = min(short, len(waiting))
            steps.append({"code": "offer_waitlist", "count": n, "action": "offer", "targets": waiting[:n]})
        remaining = short - min(short, counts["waitlist"]) - min(open_seats, counts["applied"])
        if remaining > 0 and suggestions_available:
            steps.append({"code": "invite_suggested", "count": min(remaining, suggestions_available),
                          "action": "agent"})
        elif remaining > 0:
            steps.append({"code": "widen_search", "count": remaining, "action": "agent"})
        if counts["invited"]:
            steps.append({"code": "await_replies", "count": counts["invited"], "action": None})
    else:
        if counts["confirmed"]:
            steps.append({"code": "record_attendance", "count": counts["confirmed"], "action": "attendance"})
    return {"stages": [{"stage": s, "count": counts[s]} for s in STAGES], "capacity": capacity, "filled": filled,
            "open_seats": open_seats, "short": short, "verified_minutes": minutes, "next_steps": steps}
