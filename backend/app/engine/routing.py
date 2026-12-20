"""Connector account routing (REQ-CON-002).

An agency may connect several accounts of the same kind (for example two mail accounts: one for volunteer
invitations, one for coordinator notes). A *route* names one kind of agent work as ``lane.action``. Each route
belongs to at most one account; work with no route uses the category's default account.

The catalogue entry (manifest), the configured account and the permitted action stay separate: routing only
chooses *which account*; the Steward still decides *whether* the action may happen.
"""

from __future__ import annotations

from dataclasses import dataclass

# The kinds of agent work that can be routed, per connector category: (route, plain-words purpose).
ROUTES: dict[str, list[tuple[str, str]]] = {
    "email": [("communications.send_message", "Volunteer invitations and reminders"),
              ("manager.send_message", "Notes to coordinators")],
    "calendar": [("scheduling.create_event", "Activity bookings")],
    "meetings": [("online.create_meeting", "Online activity links")],
    "forms": [("feedback.create_feedback_form", "Feedback forms")],
}


def route_key(lane: str | None, action: str | None) -> str | None:
    return f"{lane}.{action}" if lane and action else None


def valid_routes(category: str) -> set[str]:
    return {r for r, _ in ROUTES.get(category, [])}


@dataclass
class Candidate:
    id: object
    status: str
    is_default: bool
    routes: list[str]
    order: int = 0


def pick(cands: list[Candidate], lane: str | None, action: str | None) -> Candidate | None:
    """The account for one action: its route owner if usable, else the default, else the first usable one.

    Disabled accounts are never picked. A routed account that needs attention is still returned, so the
    caller reports it (and the work waits) instead of silently sending from a different mailbox."""
    usable = [c for c in sorted(cands, key=lambda c: c.order) if c.status != "disabled"]
    key = route_key(lane, action)
    if key:
        for c in usable:
            if key in c.routes:
                return c
    for c in usable:
        if c.is_default:
            return c
    return usable[0] if usable else None


def disconnect_effect(cands: list[Candidate], target_id, category: str) -> dict:
    """What happens to each kind of work if this account is disabled: who takes it over, or nothing does."""
    rest = [c for c in cands if c.id != target_id]
    target = next(c for c in cands if c.id == target_id)
    moved = []
    for r, purpose in ROUTES.get(category, []):
        lane, action = r.split(".", 1)
        before = pick(cands, lane, action)
        if before is None or before.id != target_id:
            continue
        after = pick(rest, lane, action)
        moved.append({"route": r, "purpose": purpose, "falls_back_to": str(after.id) if after else None})
    return {"account": str(target.id), "routes": moved, "stops": [m["route"] for m in moved if not m["falls_back_to"]]}
