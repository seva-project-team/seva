"""Helpers to write the agent activity timeline and the audit trail."""

import uuid

from sqlalchemy.orm import Session

from ..clock import now
from ..models import ActivityLog, AuditEvent


def log(s: Session, kind: str, message: str, *, agency_id: uuid.UUID | None = None, user_id: uuid.UUID | None = None,
        task=None, run_id=None, lane: str = "", data: dict | None = None) -> None:
    """Exactly one of agency_id (NGO agent) or user_id (personal assistant) scopes the entry."""
    if task is not None:
        agency_id = agency_id or task.agency_id
        user_id = user_id if agency_id is None else None
        user_id = user_id or (task.user_id if task.scope == "personal" else None)
        run_id = run_id or task.run_id
        lane = lane or task.lane
    s.add(ActivityLog(agency_id=agency_id, user_id=None if agency_id else user_id, run_id=run_id,
                      task_id=task.id if task is not None else None, lane=lane, kind=kind, message=message,
                      data=data or {}, at=now(s)))


def audit(s: Session, *, scope: str, actor: str, action: str, agency_id=None, user_id=None, target: str = "",
          details: dict | None = None, policy_version: int = 0) -> None:
    s.add(AuditEvent(scope=scope, agency_id=agency_id, user_id=user_id, actor=actor, action=action, target=target,
                     details=details or {}, policy_version=policy_version))
