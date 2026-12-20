"""Resolving human decisions.

A decision is bound to the exact scope it was asked about. If the world has
changed since (e.g. the shift was edited and its version moved on), the old
decision is *invalidated* rather than applied to something nobody approved.
Approvals are one-time: the lane marks them used when it acts on them.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..clock import now
from ..domain.placement import DomainError
from ..models import Decision, LaneTask, Shift
from .timeline import audit, log


def still_valid(s: Session, d: Decision) -> bool:
    sc = d.scope or {}
    if "shift_id" in sc and "shift_version" in sc:
        sh = s.get(Shift, uuid.UUID(sc["shift_id"]))
        return bool(sh and sh.version == sc["shift_version"])
    return True


def resolve(s: Session, decision_id: uuid.UUID, choice: str, actor: str) -> Decision:
    d = s.get(Decision, decision_id)
    if not d:
        raise DomainError("not_found", "Decision not found.", 404)
    if d.status != "pending":
        raise DomainError("bad_state", f"This decision is already {d.status}.", 409)
    if d.expires_at <= now(s):
        d.status = "expired"
        raise DomainError("expired", "This decision expired; the agent will ask again if still needed.", 409)
    if choice not in {o["id"] for o in d.options}:
        raise DomainError("bad_choice", "Unknown option.", 400)
    if not still_valid(s, d):
        d.status = "invalidated"
        raise DomainError("stale", "The situation changed since this was asked; the agent will re-evaluate.", 409)
    d.status, d.choice, d.decided_by, d.decided_at = "resolved", choice, actor, now(s)
    audit(s, scope="agency", agency_id=d.agency_id, actor=actor, action=f"decision.{choice}", target=str(d.id),
          details={"kind": d.kind, "scope": d.scope})
    if d.task_id:
        t = s.get(LaneTask, d.task_id)
        if t and d.kind == "hook_review" and choice == "refuse":
            log(s, "paused", f"{actor} kept the lane paused after a failed message check.", task=t)
        elif t and t.status not in ("completed", "cancelled", "failed"):
            t.status, t.next_wake_at = "pending", now(s)
            log(s, "resumed", f"Decision '{choice}' recorded by {actor}; work resumes automatically.", task=t)
    return d
