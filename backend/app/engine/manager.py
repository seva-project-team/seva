"""Manager: owns the desired state ("this shift is staffed") and turns it into a plan of lane tasks.

The plan is a small dependency graph. Plans are checked for cycles before they
are stored (a cycle would mean "A waits for B waits for A": nothing ever runs).
Each run pins the AI settings version and policy version it started with, so a
settings change mid-run can't silently change half a run; new runs pick it up.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select

from ..clock import now
from ..db import session_scope
from ..models import Agency, LaneTask, Opportunity, Shift, WorkflowRun
from . import ai_config, ai_gateway, steward
from .timeline import log

PLAN_STAFF_SHIFT = [
    {"key": "recruit", "lane": "recruitment", "objective": "Fill every seat with eligible, willing volunteers",
     "depends_on": []},
    {"key": "invite", "lane": "communications", "objective": "Send opt-in invitations for new offers",
     "depends_on": []},
    {"key": "schedule", "lane": "scheduling",
     "objective": "Book the activity on the calendar; confirmed only with the provider's receipt", "depends_on": []},
    {"key": "oversee", "lane": "manager", "objective": "Watch progress, escalate stalls, close the run",
     "depends_on": []},
]


class CyclicPlan(ValueError):
    pass


def check_acyclic(plan: list[dict]) -> list[str]:
    """Kahn's algorithm: returns a valid order or raises CyclicPlan."""
    deps = {t["key"]: set(t["depends_on"]) for t in plan}
    unknown = {d for ds in deps.values() for d in ds} - set(deps)
    if unknown:
        raise CyclicPlan(f"Unknown dependencies: {sorted(unknown)}")
    order, ready = [], [k for k, d in deps.items() if not d]
    while ready:
        k = ready.pop()
        order.append(k)
        for other, d in deps.items():
            if k in d:
                d.discard(k)
                if not d and other not in order and other not in ready:
                    ready.append(other)
    if len(order) != len(deps):
        raise CyclicPlan("Plan contains a cycle")
    return order


def start_run_for_shift(shift_id: uuid.UUID, actor: str) -> uuid.UUID | None:
    """Idempotent: one running staffing run per shift."""
    with session_scope(bypass_rls=True) as probe:
        shift = probe.get(Shift, shift_id)
        agency_id = shift.agency_id if shift else None
    if not agency_id:
        return None
    with session_scope(agency_id=agency_id) as s:
        existing = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == shift_id,
                                                       WorkflowRun.status.in_(["running", "paused"]))
                             ).scalar_one_or_none()
        if existing:
            return existing.id
        shift = s.get(Shift, shift_id)
        opp = s.get(Opportunity, shift.opportunity_id)
        agency = s.get(Agency, agency_id)
        if agency.state != "active":
            return None
        check_acyclic(PLAN_STAFF_SHIFT)
        settings = ai_config.latest_settings(s, agency_id)
        policy = steward.current_policy(s, agency_id)
        run = WorkflowRun(agency_id=agency_id, shift_id=shift_id, kind="staff_shift",
                          objective=f"Staff '{opp.title}' ({shift.capacity} seats) before it starts",
                          ai_settings_version=settings.version if settings else 0, policy_version=policy.version,
                          config_snapshot=ai_config.snapshot(s, agency_id, settings),
                          limits={"max_steps": 500, "max_cost_inr": 50}, plan={"tasks": PLAN_STAFF_SHIFT})
        s.add(run)
        s.flush()
        summary, trace = ai_gateway.generate(
            s, agency_id=agency_id, run=run, task=None, lane="manager", purpose="plan_summary",
            messages=[{"role": "system", "content": "Summarise this staffing plan in one line."},
                      {"role": "user", "content": run.objective}],
            vars={"steps": [t["objective"] for t in PLAN_STAFF_SHIFT]},
            fallback_text="Plan: " + "; ".join(t["objective"] for t in PLAN_STAFF_SHIFT))
        run.plan = {**run.plan, "summary": summary, "summary_ai": trace}
        for t in PLAN_STAFF_SHIFT:
            s.add(LaneTask(scope="agency", agency_id=agency_id, run_id=run.id, key=t["key"],
                           dedupe_key=f"run:{run.id}:{t['key']}", lane=t["lane"], objective=t["objective"],
                           depends_on=t["depends_on"], input={"shift_id": str(shift_id)}, status="pending",
                           next_wake_at=now(s), deadline=shift.starts_at))
        log(s, "run_started", f"Manager started: {run.objective}", agency_id=agency_id, run_id=run.id,
            lane="manager", data={"actor": actor, "ai": trace, "policy_version": policy.version,
                                  "ai_settings_version": run.ai_settings_version})
        return run.id
