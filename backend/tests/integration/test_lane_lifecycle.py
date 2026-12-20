"""Integration: real lanes walk the shared lifecycle in the worker; a lane that breaks it is rolled back and
retried (ADR-009, REQ-AGT-003)."""

import uuid

from sqlalchemy import select, text

from app import worker
from app.db import session_scope
from app.engine import lanes, lifecycle
from app.models import LaneTask, WorkflowRun

from ..helpers import ids
from .test_workflow import _no_quiet_hours, publish_reading_club  # noqa: F401  (autouse: runs at any hour)


def trail_steps(t):
    return [x["step"] for x in t.state.get("_trail", [])]


# Covers: REQ-AGT-003
def test_recruit_and_invite_follow_the_lifecycle_and_validate_what_they_did():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    shift_id = publish_reading_club(a, users["lakshmi"], title="Lifecycle maths circle")
    worker.drain()
    with session_scope(agency_id=a) as s:
        run = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == shift_id)).scalar_one()
        tasks = {t.key: t for t in s.execute(select(LaneTask).where(LaneTask.run_id == run.id)).scalars()}
        rec, inv = tasks["recruit"], tasks["invite"]
        assert "LifecycleError" not in rec.last_error + inv.last_error
        steps = trail_steps(rec)
        assert steps.index("observe") < steps.index("execute") < steps.index("validate")
        assert any(e.get("validated") == "offers" for e in rec.evidence)
        assert rec.status in lifecycle.WAITING
        inv_steps = trail_steps(inv)
        assert "validate" in inv_steps and inv_steps[-1] == "report"
        assert any(e.get("validated") == "outbox" for e in inv.evidence)
        assert inv.state["_action_keys"] and all(k.startswith("offer:") for k in inv.state["_action_keys"])
        assert trail_steps(tasks["oversee"])[-1] == "report"


def _bad_lane(c: lanes.Ctx) -> None:
    """Executes (creates nothing real) but forgets to validate."""
    c.step("observe")
    c.step("execute")
    c.task.state = {**c.task.state, "touched": True}
    c.wait("waiting_participant", None, "")


# Covers: REQ-AGT-003 REQ-REL-002
def test_a_lane_that_executes_without_validating_is_rolled_back_and_retried(monkeypatch):
    users, _, _ = ids()
    monkeypatch.setitem(lanes.HANDLERS, "careless", _bad_lane)
    monkeypatch.setitem(lifecycle.LANE_STEPS, "careless", ("observe", "execute", "validate", "reconcile", "report"))
    u = users["asha"]  # personal scope: claimable without an NGO run
    with session_scope(user_id=u) as s:
        t = LaneTask(scope="personal", user_id=u, key="careless", dedupe_key=f"lc:{uuid.uuid4()}", lane="test",
                     objective="Forgets to validate", status="pending", max_attempts=2,
                     next_wake_at=s.execute(text("select now() - interval '1 minute'")).scalar())
        s.add(t)
        s.flush()
        tid = t.id
    worker.run_task(_claim(tid))
    with session_scope(user_id=u) as s:
        t = s.get(LaneTask, tid)
        assert t.status == "retry_scheduled" and t.attempt == 1
        assert "without validating" in t.last_error and "touched" not in t.state  # savepoint rolled back
    # the retry pass reconciles first, then fails again and stops at the limit (dead-letter review)
    with session_scope(bypass_rls=True) as s:
        s.execute(text("update lane_tasks set next_wake_at = now() - interval '1 minute' where id = :i"), {"i": tid})
    worker.run_task(_claim(tid))
    with session_scope(user_id=u) as s:
        t = s.get(LaneTask, tid)
        assert t.status == "failed" and t.attempt == 2
        assert t.state["_resumed_from"] == "retry_scheduled"


def _claim(tid):
    """Claim exactly this task the way the worker does (other due tasks stay untouched)."""
    with session_scope(bypass_rls=True) as s:
        s.execute(text("update lane_tasks set next_wake_at = now() + interval '1 day' "
                       "where id <> :i and status in ('pending', 'retry_scheduled')"), {"i": tid})
    claimed = worker.claim_task(60)
    assert claimed == tid
    return tid


# Covers: REQ-AGT-003
def test_unknown_lane_key_fails_inside_the_savepoint():
    users, _, _ = ids()
    u = users["asha"]
    with session_scope(user_id=u) as s:
        t = LaneTask(scope="personal", user_id=u, key="nope", dedupe_key=f"lc:{uuid.uuid4()}", lane="test",
                     objective="No handler", status="pending", max_attempts=1,
                     next_wake_at=s.execute(text("select now() - interval '1 minute'")).scalar())
        s.add(t)
        s.flush()
        tid = t.id
    worker.run_task(_claim(tid))
    with session_scope(user_id=u) as s:
        t = s.get(LaneTask, tid)
        assert t.status == "failed" and "no lane handler" in t.last_error
