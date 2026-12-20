"""Functional: the Learning screen's API, as an NGO admin and a coordinator use it (ADR-030)."""

from ..helpers import ids
from .test_api import H, staff


# Covers: REQ-LRN-002, REQ-LRN-009, REQ-LRN-010
def test_admin_runs_pauses_and_resumes_learning_and_reads_the_evidence():
    _, ag, _ = ids()
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    o = lakshmi.get("/api/agency/learning").json()
    assert o["simulated"] is True and o["proposals"]
    assert o["impact"]["now"]["reply_rate"] > o["impact"]["start"]["reply_rate"]
    assert {"reminder_hour", "language_first"} <= set(o["config"]) and o["kinds"]
    cycle = o["cycle"]
    r = lakshmi.post("/api/agency/learning/cycle", headers=H)
    assert r.status_code == 200 and r.json()["cycle"] == cycle + 1
    assert lakshmi.post("/api/agency/learning/pause", headers=H, json={"paused": True}).json()["paused"] is True
    assert lakshmi.post("/api/agency/learning/cycle", headers=H).status_code == 409
    assert lakshmi.post("/api/agency/learning/pause", headers=H, json={"paused": False}).json()["paused"] is False


# Covers: REQ-LRN-006, REQ-LRN-008
def test_coordinators_can_read_but_only_admins_decide():
    _, ag, _ = ids()
    b = ag["tunga-digital"]
    ravi = staff("ravi@seva.demo", b)  # coordinator at Tunga
    assert ravi.get("/api/agency/learning").status_code == 200
    assert ravi.post("/api/agency/learning/cycle", headers=H).status_code == 403
    farah = staff("farah@seva.demo", b)
    malnad_ids = {p["id"] for p in staff("lakshmi@seva.demo", ag["malnad-learning"]).get(
        "/api/agency/learning").json()["proposals"]}
    tunga_ids = {p["id"] for p in farah.get("/api/agency/learning").json()["proposals"]}
    assert malnad_ids and not malnad_ids & tunga_ids
    some = next(iter(malnad_ids))
    assert farah.post(f"/api/agency/learning/proposals/{some}/revert", headers=H).status_code == 404
    assert farah.post(f"/api/agency/learning/proposals/{some}/decide", headers=H,
                      json={"choice": "maybe"}).status_code == 422
