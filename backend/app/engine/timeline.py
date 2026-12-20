"""Helpers to write the agent activity timeline and the audit log."""

import uuid

from sqlalchemy.orm import Session

from ..clock import now
from ..models import ActivityLog, AuditLog


def log(s: Session, agency_id: uuid.UUID, kind: str, message: str, *, event_id=None, task=None,
        lane: str = "", data: dict | None = None) -> None:
    s.add(ActivityLog(
        agency_id=agency_id, event_id=event_id or (task.event_id if task else None),
        task_id=task.id if task else None, lane=lane or (task.lane if task else ""),
        kind=kind, message=message, data=data or {}, at=now(s),
    ))


def audit(s: Session, agency_id: uuid.UUID, actor: str, action: str, target: str = "",
          details: dict | None = None, policy_version: int = 0) -> None:
    s.add(AuditLog(agency_id=agency_id, actor=actor, action=action, target=target, details=details or {},
                   policy_version=policy_version))
