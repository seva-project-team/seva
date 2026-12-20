"""Functional: Insights → Activity and impact over HTTP."""

from ..helpers import ids
from .test_api import staff


# Covers: REQ-INS-001 REQ-INS-002
def test_impact_numbers_and_their_records():
    _, ag, _ = ids()
    lak = staff("lakshmi@seva.demo", ag["malnad-learning"])
    sm = lak.get("/api/agency/insights/impact").json()
    assert set(sm) >= {"fill", "show_up", "hours_by_month", "pending_decisions"} and len(sm["hours_by_month"]) == 6
    fill = lak.get("/api/agency/insights/impact/records", params={"kind": "fill"}).json()
    assert fill["count"] == sm["fill"]["filled"] == len(fill["records"])
    dec = lak.get("/api/agency/insights/impact/records", params={"kind": "decisions"}).json()
    assert dec["count"] == sm["pending_decisions"]
    m = sm["hours_by_month"][-1]["month"]
    hours = lak.get("/api/agency/insights/impact/records", params={"kind": "hours", "month": m}).json()
    assert sum(r["minutes"] for r in hours["records"]) == sm["hours_by_month"][-1]["minutes"]
    assert lak.get("/api/agency/insights/impact/records", params={"kind": "hours"}).status_code == 422
    assert lak.get("/api/agency/insights/impact/records", params={"kind": "people"}).status_code == 422
    for a in sm["fill"]["activities"]:
        per = lak.get("/api/agency/insights/impact/records", params={"kind": "fill", "shift": a["shift_id"]}).json()
        assert per["count"] == a["confirmed"]


# Covers: REQ-INS-001
def test_impact_is_staff_only():
    from .test_api import client_for

    nik = client_for("nikhil@seva.demo")
    assert nik.get("/api/agency/insights/impact").status_code in (401, 403, 409)
