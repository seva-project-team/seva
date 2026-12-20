"""Functional: the suggestions inbox over HTTP. Coordinators see it, only admins decide, denied ones never show
(REQ-AGT-010)."""

from app.db import session_scope
from app.engine import skills, suggestions

from ..helpers import ids
from .test_api import H, staff

SKILL = skills.get("volunteer_invitation")


# Covers: REQ-AGT-010
def test_inbox_decide_rates_and_rollback_over_http():
    _, ag, _ = ids()
    b = ag["tunga-digital"]
    with session_scope(agency_id=b) as s:
        ok = suggestions.propose(s, b, lane="communications", kind="skill_wording", title="Shorter invitation",
                                 change={"skill_id": SKILL.id, "body": dict(SKILL.body)},
                                 evidence={"metric": "reply_rate", "verdict": "b_better"})
        bad = suggestions.propose(s, b, lane="communications", kind="skill_wording", title="Message everyone",
                                  change={"skill_id": SKILL.id, "body": dict(SKILL.body), "audience": ["all"]},
                                  evidence={})
        ok_id, bad_id = str(ok.id), str(bad.id)
    ravi, farah = staff("ravi@seva.demo", b), staff("farah@seva.demo", b)
    listed = ravi.get("/api/agency/suggestions").json()
    assert [x["id"] for x in listed["suggestions"]] == [ok_id] and bad_id not in str(listed)
    assert ravi.post(f"/api/agency/suggestions/{ok_id}/decide", headers=H, json={"choice": "accept"}).status_code == 403
    assert ravi.post("/api/agency/suggestions/sweep", headers=H).status_code == 403
    assert farah.post(f"/api/agency/suggestions/{bad_id}/decide", headers=H,
                      json={"choice": "accept"}).status_code == 404
    r = farah.post(f"/api/agency/suggestions/{ok_id}/decide", headers=H,
                   json={"choice": "edit", "change": {"skill_id": SKILL.id, "body": {k: "Hi" for k in SKILL.body}}})
    assert r.status_code == 422  # the edit drops required facts, so the Steward refuses it
    r = farah.post(f"/api/agency/suggestions/{ok_id}/decide", headers=H, json={"choice": "accept"})
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    again = farah.post(f"/api/agency/suggestions/{ok_id}/decide", headers=H, json={"choice": "dismiss"})
    assert again.status_code == 409
    rates = farah.get("/api/agency/suggestions").json()["rates"]
    assert rates == [{"lane": "communications", "accepted": 1, "edited": 0, "dismissed": 0, "answered": 1,
                      "accept_rate": 1.0, "ci": rates[0]["ci"]}]
    assert farah.post(f"/api/agency/suggestions/{ok_id}/rollback", headers=H).json()["status"] == "rolled_back"
    assert farah.post("/api/agency/suggestions/sweep", headers=H).json() == {"new": 0}  # no evidence yet
    # another NGO sees none of it
    assert staff("lakshmi@seva.demo", ag["malnad-learning"]).get("/api/agency/suggestions").json()["suggestions"] == []


# Covers: REQ-AGT-010 REQ-SKL-005 REQ-IDN-005
def test_simulated_reply_data_lets_the_manager_suggest_the_better_wording(monkeypatch):
    from app.config import get_settings

    _, ag, _ = ids()
    a = ag["malnad-learning"]
    lakshmi = staff("lakshmi@seva.demo", a)
    assert staff("ravi@seva.demo", ag["tunga-digital"]).post("/api/demo/reply-evidence", headers=H).status_code == 403
    r = lakshmi.post("/api/demo/reply-evidence", headers=H).json()
    assert r["simulated"] and r["own_version"] > r["standard_version"]
    assert lakshmi.post("/api/agency/suggestions/sweep", headers=H).json() == {"new": 1}
    sug = lakshmi.get("/api/agency/suggestions").json()["suggestions"][0]
    assert sug["kind"] == "skill_wording" and sug["evidence"]["verdict"] == "b_better"
    monkeypatch.setattr(type(get_settings()), "demo_enabled", property(lambda self: False))
    assert lakshmi.post("/api/demo/reply-evidence", headers=H).status_code == 404
