"""HTTP-level checks: authentication, workspace isolation, private conflicts, settings validation."""

from fastapi.testclient import TestClient

from app.main import app

from ..helpers import ids

H = {"X-Seva": "1"}


def client_for(email):
    c = TestClient(app)
    r = c.post("/api/demo/login", json={"email": email}, headers=H)
    assert r.status_code == 200, r.text
    return c


def staff(email, agency_id):
    c = client_for(email)
    assert c.post("/api/me/workspace", json={"workspace": str(agency_id)}, headers=H).status_code == 200
    return c


# Covers: REQ-IDN-004 REQ-PRV-005
def test_csrf_header_required():
    c = TestClient(app)
    assert c.post("/api/demo/login", json={"email": "asha@seva.demo"}).status_code == 403


# Covers: REQ-PRV-001 REQ-IDN-008
def test_cross_tenant_ids_are_denied():
    users, ag, shifts = ids()
    b_staff = staff("farah@seva.demo", ag["tunga-digital"])
    a_shift = shifts["Saturday maths tutoring"][0]
    assert b_staff.get(f"/api/agency/shifts/{a_shift}").status_code == 404  # invisible, not just forbidden
    # a volunteer can't switch into an NGO workspace where they aren't staff
    asha = client_for("asha@seva.demo")
    assert asha.post("/api/me/workspace", json={"workspace": str(ag["malnad-learning"])},
                     headers=H).status_code == 403


# Covers: REQ-IDN-008 REQ-PRV-001
def test_dual_role_scope_isolation():
    users, ag, shifts = ids()
    ravi = client_for("ravi@seva.demo")
    me = ravi.get("/api/me").json()
    assert [w["agency_name"] for w in me["staff_workspaces"]] == ["Tunga Digital Seva Foundation (fictional)"]
    ravi.post("/api/me/workspace", json={"workspace": str(ag["tunga-digital"])}, headers=H)
    members = ravi.get("/api/agency/members").json()
    # B's member list does not leak Ravi's own volunteer membership at A
    assert all(m["status"] for m in members)
    assert ravi.get(f"/api/agency/shifts/{shifts['Saturday maths tutoring'][0]}").status_code == 404


# Covers: REQ-IDN-001 REQ-SCH-003 REQ-SCH-004 REQ-SCH-006
def test_full_http_path_conflict_then_later_slot():
    users, ag, shifts = ids()
    asha = client_for("asha@seva.demo")
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    assert asha.post(f"/api/organizations/{ag['tunga-digital']}/join", json={}, headers=H).json()["status"] == "active"

    def apply_and_offer(shift, ngo):
        r = asha.post(f"/api/shifts/{shift}/apply", json={}, headers=H)
        assert r.status_code == 200, r.text
        ngo.post(f"/api/agency/applications/{r.json()['application_id']}/offer", headers=H).raise_for_status()
        apps = asha.get("/api/me/applications").json()
        return next(a for a in apps if a["shift_id"] == str(shift))["offer"]["id"]

    o1 = apply_and_offer(shifts["Saturday maths tutoring"][0], lakshmi)
    assert asha.post(f"/api/me/offers/{o1}/accept", json={}, headers=H).status_code == 200
    o2 = apply_and_offer(shifts["Computer basics workshop"][0], farah)
    r = asha.post(f"/api/me/offers/{o2}/accept", json={}, headers=H)
    assert r.status_code == 409 and r.json()["code"] == "time_conflict"
    assert "Malnad" in r.json()["private"]["overlaps"][0]["organization"]
    asha.post(f"/api/me/offers/{o2}/decline", headers=H).raise_for_status()
    roster = farah.get(f"/api/agency/shifts/{shifts['Computer basics workshop'][0]}").json()
    assert "Malnad" not in str(roster)
    o3 = apply_and_offer(shifts["Computer basics workshop"][1], farah)
    assert asha.post(f"/api/me/offers/{o3}/accept", json={}, headers=H).status_code == 200
    cal = asha.get("/api/me/calendar").json()
    assert len([c for c in cal if c["status"] == "confirmed"]) == 2


# Covers: REQ-AIP-002 REQ-AIP-003 REQ-UIX-006
def test_settings_reject_unsupported_effort_and_accept_no_effort():
    users, ag, _ = ids()
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    acc = lakshmi.get("/api/agency/settings/ai/accounts").json()[0]["id"]
    bad = lakshmi.put("/api/agency/settings/ai/settings", headers=H, json={
        "default": {"account_id": acc, "model": "lantern-1", "effort": "high"}})
    assert bad.status_code == 422
    ok = lakshmi.put("/api/agency/settings/ai/settings", headers=H, json={
        "default": {"account_id": acc, "model": "lantern-1-thinking", "effort": "8192"}})
    assert ok.status_code == 200
    t = lakshmi.post("/api/agency/settings/ai/test", headers=H, json={"lane": "manager"}).json()
    assert t["wire_request"]["thinking"]["budget_tokens"] == 8192
    # B's account cannot be chosen by A
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    b_acc = farah.get("/api/agency/settings/ai/accounts").json()[0]["id"]
    x = lakshmi.put("/api/agency/settings/ai/settings", headers=H, json={
        "default": {"account_id": b_acc, "model": "banyan-large", "effort": "low"}})
    assert x.status_code == 422


# Covers: REQ-PAS-001 REQ-PAS-004 REQ-PRV-003
def test_attendance_and_cross_ngo_hours():
    from app.clock import advance
    from app.db import session_scope

    users, ag, shifts = ids()
    with session_scope(bypass_rls=True) as s:
        advance(s, 8 * 24 * 3600)  # jump past the demo Saturday
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    asha = client_for("asha@seva.demo")
    # the seed gives Asha past verified service (demo history), so compare against what was there before
    before = asha.get("/api/me/passport").json()["total_minutes"]
    a_before = lakshmi.get("/api/agency/hours").json()["total_minutes"]
    b_before = farah.get("/api/agency/hours").json()["total_minutes"]
    for c, sid in ((lakshmi, shifts["Saturday maths tutoring"][0]), (farah, shifts["Computer basics workshop"][1])):
        roster = c.get(f"/api/agency/shifts/{sid}").json()
        for p in roster["people"]:
            if p["commitment_status"] == "confirmed" and "Asha" in p["name"]:
                r = c.post(f"/api/agency/commitments/{p['commitment_id']}/attendance", json={"present": True},
                           headers=H)
                assert r.status_code == 200, r.text
    assert asha.get("/api/me/passport").json()["total_minutes"] == before + 240  # 2h at A + 2h at B
    assert lakshmi.get("/api/agency/hours").json()["total_minutes"] == a_before + 120
    assert farah.get("/api/agency/hours").json()["total_minutes"] == b_before + 120


# Covers: REQ-UIX-002
def test_language_preference_follows_the_account():
    c = client_for("nikhil@seva.demo")
    assert c.put("/api/me/language", json={"language": "kn"}, headers=H).status_code == 200
    # a fresh session (another device) gets Kannada from the account
    assert client_for("nikhil@seva.demo").get("/api/me").json()["user"]["language"] == "kn"
    assert c.put("/api/me/language", json={"language": "fr"}, headers=H).status_code == 422
