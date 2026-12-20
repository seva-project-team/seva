"""Unit: the shared lane lifecycle rules (ADR-009, REQ-AGT-003)."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.engine import lifecycle as L
from app.engine.lanes import HANDLERS

NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)


def task(key="invite", status="pending"):
    return SimpleNamespace(key=key, status=status, step="observe", state={}, scope="agency", agency_id=None,
                           user_id=None, run_id=None, lane="communications", objective="x", depends_on=[],
                           attempt=0, max_attempts=5, deadline=None, next_wake_at=None, policy_basis="",
                           ai_used={}, evidence=[], last_error="")


def walk(t, *steps):
    p = L.begin(t, NOW)
    for st in steps:
        L.advance(t, p, st, NOW)
    return p


# Covers: REQ-AGT-003
def test_every_lane_declares_its_steps_from_the_seven():
    assert set(HANDLERS) == set(L.LANE_STEPS)
    for steps in L.LANE_STEPS.values():
        assert set(steps) <= set(L.STEPS) and "observe" in steps and "report" in steps
    assert L.STEPS == ("observe", "plan", "authorize", "execute", "validate", "reconcile", "report")


# Covers: REQ-AGT-003
def test_unknown_or_undeclared_steps_and_states_are_errors():
    t = task()
    with pytest.raises(L.LifecycleError, match="Unknown lifecycle step"):
        walk(t, "observe", "think")
    with pytest.raises(L.LifecycleError, match="does not declare"):
        walk(task("assist"), "observe", "execute")
    with pytest.raises(L.LifecycleError, match="no declared lifecycle"):
        L.begin(task("mystery"), NOW)
    with pytest.raises(L.LifecycleError, match="not a waiting state"):
        L.check_wait("completed")
    with pytest.raises(L.LifecycleError, match="Unknown task state"):
        L.check_state("sleeping")


# Covers: REQ-AGT-003
def test_order_allows_per_item_loops_but_not_jumping_back():
    t = task()
    walk(t, "observe", "authorize", "plan", "authorize", "execute", "authorize", "execute", "validate", "report")
    with pytest.raises(L.LifecycleError, match="went back"):
        walk(task(), "observe", "execute", "observe")
    with pytest.raises(L.LifecycleError, match="executed again after validating"):
        walk(task(), "observe", "execute", "validate", "authorize", "execute")


# Covers: REQ-AGT-003
def test_a_pass_that_executes_must_validate():
    t = task()
    p = walk(t, "observe", "authorize", "execute")
    t.status = "waiting_participant"
    with pytest.raises(L.LifecycleError, match="without validating"):
        L.finish(t, p)
    L.advance(t, p, "validate", NOW)
    L.finish(t, p)


# Covers: REQ-AGT-003
def test_resuming_after_a_retry_or_provider_wait_reconciles_first():
    for status in ("retry_scheduled", "waiting_provider"):
        t = task(status=status)
        p = walk(t, "observe")
        assert p.steps == ["reconcile", "observe"] and p.resumed_from == status
    t = task("assist", status="retry_scheduled")  # a lane without reconcile skips it
    assert walk(t, "observe").steps == ["observe"]
    assert walk(task(status="waiting_participant"), "observe").steps == ["observe"]


# Covers: REQ-AGT-003
def test_trail_and_contract():
    t = task()
    for _ in range(15):
        walk(t, "observe", "plan", "report")
    trail = t.state["_trail"]
    assert len(trail) == L.TRAIL_MAX and trail[-1] == {"step": "report", "at": NOW.isoformat()}
    L.record_action_key(t, "offer:1:email")
    L.record_action_key(t, "offer:1:email")
    c = L.contract(t)
    assert set(L.CONTRACT) <= set(c) and c["action_keys"] == ["offer:1:email"] and c["step"] == "report"
