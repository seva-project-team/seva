"""Functional: switching workspace leaves nothing of the previous agency reachable or cached (REQ-NGO-007)."""

from ..helpers import ids
from .test_api import H, staff


# Covers: REQ-NGO-007
def test_switching_away_from_an_agency_removes_access_and_api_answers_are_never_cached():
    _, ag, _ = ids()
    b = ag["tunga-digital"]
    ravi = staff("ravi@seva.demo", b)  # coordinates B
    roster = ravi.get("/api/agency/members", headers=H)
    assert roster.status_code == 200 and roster.json()
    assert roster.headers["cache-control"] == "no-store" and "Cookie" in roster.headers["vary"]
    assert roster.headers["referrer-policy"] == "no-referrer"
    assert ravi.post("/api/me/workspace", json={"workspace": "personal"}, headers=H).status_code == 200
    after = ravi.get("/api/agency/members", headers=H)
    assert after.status_code in (401, 403, 409) and "Tunga" not in after.text and after.json()["detail"]
    me = ravi.get("/api/me", headers=H)
    assert me.json()["workspace"] == "personal" and me.headers["cache-control"] == "no-store"
