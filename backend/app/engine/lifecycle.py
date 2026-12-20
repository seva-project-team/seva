"""The one lifecycle every lane follows (ADR-009, REQ-AGT-003).

observe → plan → authorize → execute → validate → reconcile → report

A lane handler walks these steps through `Ctx` (engine/lanes.py). This module owns the vocabulary and the
rules, so every lane behaves the same and the Agent activity screen can show any of them:

* Only the seven steps and the declared task states exist. A typo is an error, not a new state.
* Each lane declares which steps it uses (`LANE_STEPS`); using an undeclared step is an error.
* Within one pass a lane may loop back to `plan` or `authorize` (one item at a time) but never jumps back
  before them, and once it reaches `validate` it cannot `execute` again in the same pass.
* A pass that executed something must validate it against authoritative records before it ends. If it
  does not, the worker treats the pass as failed: the savepoint rolls back and the retry budget applies.
* A pass that resumes after a retry, a provider wait or a crashed pass (expired lease) records
  `reconcile` first, so drift from the interrupted pass is checked before anything new happens.
* The last steps of every pass (with timestamps) are kept on the task as a trail for the activity screen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

STEPS = ("observe", "plan", "authorize", "execute", "validate", "reconcile", "report")
WAITING = ("waiting_participant", "waiting_provider", "waiting_human", "retry_scheduled", "paused")
TERMINAL = ("completed", "failed", "cancelled")
STATES = ("pending", "running", *WAITING, *TERMINAL)
RESUME_NEEDS_RECONCILE = ("retry_scheduled", "waiting_provider", "running")  # running = lease expired mid-pass
TRAIL_MAX = 20
LOOP_BACK_TO = ("plan", "authorize")

# Which steps each lane uses. Simple lanes carry less ceremony (ADR-009 "Cost").
LANE_STEPS: dict[str, tuple[str, ...]] = {
    "recruit": ("observe", "plan", "authorize", "execute", "validate", "reconcile", "report"),
    "invite": ("observe", "plan", "authorize", "execute", "validate", "reconcile", "report"),
    "schedule": ("observe", "plan", "authorize", "execute", "validate", "reconcile", "report"),
    "oversee": ("observe", "reconcile", "report"),
    "assist": ("observe", "plan", "report"),
}

# The task contract (ADR-009): every field the activity screen and the audit rely on.
CONTRACT = ("scope", "agency_id", "user_id", "run_id", "lane", "objective", "depends_on", "status", "step",
            "attempt", "max_attempts", "deadline", "next_wake_at", "policy_basis", "config", "action_keys",
            "evidence", "last_error", "trail")


class LifecycleError(RuntimeError):
    """A lane broke the shared lifecycle rules. Treated like any other lane failure (retry, then dead letter)."""


@dataclass
class Pass:
    lane: str
    resumed_from: str
    steps: list[str] = field(default_factory=list)

    @property
    def executed(self) -> bool:
        return "execute" in self.steps

    @property
    def validated(self) -> bool:
        return "validate" in self.steps


def begin(task, now: datetime) -> Pass:
    """Start a pass. If the last pass was interrupted (retry or provider wait), reconcile comes first."""
    if task.key not in LANE_STEPS:
        raise LifecycleError(f"Lane '{task.key}' has no declared lifecycle steps.")
    resumed = (task.state or {}).get("_resumed_from", task.status)
    p = Pass(lane=task.key, resumed_from=resumed)
    if resumed in RESUME_NEEDS_RECONCILE and "reconcile" in LANE_STEPS[task.key]:
        advance(task, p, "reconcile", now)
    return p


def advance(task, p: Pass, step: str, now: datetime) -> None:
    if step not in STEPS:
        raise LifecycleError(f"Unknown lifecycle step '{step}'.")
    if step not in LANE_STEPS[p.lane]:
        raise LifecycleError(f"Lane '{p.lane}' does not declare the '{step}' step.")
    if p.steps:
        last = p.steps[-1]
        backwards = STEPS.index(step) < STEPS.index(last)
        resume_reconcile = last == "reconcile" and len(p.steps) == 1  # resumed pass: reconcile, then start over
        if backwards and not resume_reconcile and step not in LOOP_BACK_TO:
            raise LifecycleError(f"Lane '{p.lane}' went back from '{last}' to '{step}'.")
        if step == "execute" and p.validated:
            raise LifecycleError(f"Lane '{p.lane}' executed again after validating in the same pass.")
    p.steps.append(step)
    task.step = step
    trail = list((task.state or {}).get("_trail", []))
    if not trail or trail[-1]["step"] != step:
        trail.append({"step": step, "at": now.isoformat()})
    task.state = {**(task.state or {}), "_trail": trail[-TRAIL_MAX:]}


def check_state(status: str) -> None:
    if status not in STATES:
        raise LifecycleError(f"Unknown task state '{status}'.")


def check_wait(status: str) -> None:
    if status not in WAITING:
        raise LifecycleError(f"'{status}' is not a waiting state; use one of {', '.join(WAITING)}.")


def finish(task, p: Pass) -> None:
    """End-of-pass rules, checked by the worker inside the lane's savepoint."""
    check_state(task.status)
    if p.executed and not p.validated:
        raise LifecycleError(f"Lane '{p.lane}' executed without validating against authoritative records.")


def record_action_key(task, key: str) -> None:
    keys = list((task.state or {}).get("_action_keys", []))
    if key not in keys:
        keys.append(key)
        task.state = {**(task.state or {}), "_action_keys": keys[-50:]}


def contract(task) -> dict:
    """The task contract as the activity screen and audit see it."""
    st = task.state or {}
    return {
        "scope": task.scope, "agency_id": str(task.agency_id) if task.agency_id else None,
        "user_id": str(task.user_id) if task.user_id else None, "run_id": str(task.run_id) if task.run_id else None,
        "lane": task.lane, "objective": task.objective, "depends_on": list(task.depends_on or []),
        "status": task.status, "step": task.step, "attempt": task.attempt, "max_attempts": task.max_attempts,
        "deadline": task.deadline.isoformat() if task.deadline else None,
        "next_wake_at": task.next_wake_at.isoformat() if task.next_wake_at else None,
        "policy_basis": task.policy_basis, "config": task.ai_used or {}, "action_keys": st.get("_action_keys", []),
        "evidence": task.evidence or [], "last_error": task.last_error, "trail": st.get("_trail", []),
        "waiting_for": st.get("_last_wait", ""),
    }
