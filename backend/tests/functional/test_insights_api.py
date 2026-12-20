"""Functional: learning metrics in Insights over HTTP (REQ-LRN-012)."""

from app.db import session_scope
from app.engine import outcomes

from ..helpers import ids
from .test_api import H, client_for, staff


# Covers: REQ-LRN-012
def test_coordinator_sees_own_metrics_funnel_and_daily_series():
    _, ag, _ = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    c = staff("lakshmi@seva.demo", a)
    # the seed holds past demo history for A; count what this test adds on top of it
    m0 = {x["metric"]: x for x in c.get("/api/agency/insights/learning", headers=H).json()["metrics"]}
    num0, den0 = m0["acceptance_rate"]["numerator"], m0["acceptance_rate"]["denominator"]
    with session_scope(agency_id=b) as s:  # NGO B's record must not show up for NGO A
        outcomes.record(s, agency_id=b, signal="offer_made", subject="offer:b-only", dedupe_key="fx:b:1")
    with session_scope(agency_id=a) as s:
        for i in range(3):
            outcomes.record(s, agency_id=a, signal="offer_made", subject=f"offer:a{i}", dedupe_key=f"fx:a:{i}")
        outcomes.record(s, agency_id=a, signal="offer_accepted", subject="offer:a0", dedupe_key="fx:a:acc")
    r = c.get("/api/agency/insights/learning", headers=H).json()
    m = {x["metric"]: x for x in r["metrics"]}
    assert m["acceptance_rate"]["numerator"] == num0 + 1 and m["acceptance_rate"]["denominator"] == den0 + 3
    assert len(m["acceptance_rate"]["ci"]) == 2
    assert {d["metric"] for d in r["definitions"]} >= {"no_show_rate", "time_to_fill_hours"}
    assert [f["step"] for f in r["funnel"]] == ["invited", "replied", "accepted", "attended", "verified"]
    daily = c.get("/api/agency/insights/daily?days=7", headers=H).json()
    assert len(daily) == 7 and sum(d["offer_made"] for d in daily) == 3
    rows = c.get("/api/agency/insights/outcomes", headers=H).json()
    assert rows and all(x["subject"] != "offer:b-only" for x in rows)


# Covers: REQ-LRN-012
def test_compare_and_platform_rollup_endpoints():
    _, ag, _ = ids()
    c = staff("lakshmi@seva.demo", ag["malnad-learning"])
    res = c.get("/api/agency/insights/compare?skill=volunteer_invitation&a=1&b=2", headers=H).json()
    assert res["verdict"] == "not_enough_data" and "ci_a" in res
    assert c.get("/api/agency/insights/compare?skill=nope&a=1&b=2", headers=H).status_code == 400
    reviewer = client_for("reviewer@seva.demo")
    roll = reviewer.get("/api/platform/insights/rollup", headers=H).json()
    assert roll["rollup"] is None and "at least 5" in roll["note"]
    assert c.get("/api/platform/insights/rollup", headers=H).status_code == 403
