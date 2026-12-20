"""Functional: the Agent activity API shows each lane's step, trail, wake-up, retries and evidence
(ADR-009, REQ-AGT-003)."""

from app import worker
from app.engine import lifecycle

from ..helpers import ids
from ..integration.test_workflow import publish_reading_club
from .test_api import H, staff


# Covers: REQ-AGT-003
def test_run_detail_returns_the_task_contract_for_every_lane():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    publish_reading_club(a, users["lakshmi"], title="Contract maths circle")
    worker.drain()
    c = staff("lakshmi@seva.demo", a)
    run = next(r for r in c.get("/api/agency/runs", headers=H).json() if "Contract maths circle" in r["objective"])
    detail = c.get(f"/api/agency/runs/{run['id']}", headers=H).json()
    by_key = {t["key"]: t for t in detail["tasks"]}
    assert {"recruit", "invite", "oversee"} <= set(by_key)
    for t in detail["tasks"]:
        assert set(lifecycle.CONTRACT) <= set(t)
        assert t["status"] in lifecycle.STATES and t["step"] in t["steps"]
        assert t["trail"] and all(x["step"] in lifecycle.STEPS for x in t["trail"])
    rec = by_key["recruit"]
    assert rec["max_attempts"] == 5 and rec["attempt"] == 0 and rec["waiting_for"]
    assert any(e.get("validated") == "offers" for e in rec["evidence"])
    assert by_key["oversee"]["next_wake_at"]  # wakes at the shift start
