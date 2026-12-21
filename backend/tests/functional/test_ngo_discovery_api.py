"""Functional: the NGO discovery agent through HTTP, as the platform reviewer and an invited NGO use it
(REQ-NGO-006, ADR-025, ADR-031)."""

from fastapi.testclient import TestClient

from app.main import app

from .test_api import H, client_for


# Covers: REQ-NGO-006
def test_reviewer_runs_edits_and_approves_then_the_ngo_says_no():
    priya = client_for("reviewer@seva.demo")
    run = priya.post("/api/platform/discovery/run", headers=H)
    assert run.status_code == 200, run.text
    first = run.json()["proposed"][0]
    assert first["status"] == "proposed" and first["reasons"] and "***@" in first["contact"]
    bad = priya.put(f"/api/platform/discovery/{first['id']}/draft", headers=H,
                    json={"text": first["draft"] + " Call 98450 12345."})
    assert bad.status_code == 422  # the same message checks as agent messages
    ok = priya.put(f"/api/platform/discovery/{first['id']}/draft", headers=H,
                   json={"text": first["draft"] + " Thank you."})
    assert ok.status_code == 200 and ok.json()["draft_edited_by"].startswith("reviewer:")
    sent = priya.post(f"/api/platform/discovery/{first['id']}/approve", headers=H).json()
    token = sent["link"].rsplit("/", 1)[1]
    ngo = TestClient(app)  # the organization, not signed in
    view = ngo.get(f"/api/ngo-invites/{token}", headers=H).json()
    assert view["status"] == "open" and view["name"] == first["name"] and "Thank you." in view["message"]
    no = ngo.post(f"/api/ngo-invites/{token}/decline", headers=H, json={"reason": "Too busy"})
    assert no.json()["status"] == "declined"
    assert ngo.get(f"/api/ngo-invites/{token}", headers=H).json() == {"status": "declined"}
    o = priya.get("/api/platform/discovery").json()
    assert o["simulated"] is True and any(d["source"] == "declined_link" for d in o["do_not_contact"])
    assert ngo.get("/api/ngo-invites/" + "x" * 32, headers=H).status_code == 404


# Covers: REQ-NGO-006
def test_only_platform_reviewers_reach_the_agent_and_an_invite_prefills_registration():
    assert client_for("lakshmi@seva.demo").get("/api/platform/discovery").status_code == 403
    assert TestClient(app).post("/api/platform/discovery/run", headers=H).status_code == 401
    priya = client_for("reviewer@seva.demo")
    left = [p for p in priya.get("/api/platform/discovery").json()["prospects"] if p["status"] == "proposed"]
    if not left:  # this module's database is freshly seeded, so a run always has proposals
        left = priya.post("/api/platform/discovery/run", headers=H).json()["proposed"]
    assert left
    token = priya.post(f"/api/platform/discovery/{left[0]['id']}/approve", headers=H).json()["link"].rsplit("/", 1)[1]
    nikhil = client_for("nikhil@seva.demo")
    view = nikhil.get(f"/api/ngo-invites/{token}", headers=H).json()
    r = nikhil.post("/api/agencies/wizard", headers=H, json={"invite": token, "data": {
        "name": view["name"], "region": view["district"], "causes": view["causes"]}})
    assert r.status_code == 200, r.text
    assert r.json()["prefill"]["registration_number"].startswith("FIC-")
    after = {p["id"]: p for p in priya.get("/api/platform/discovery").json()["prospects"]}[left[0]["id"]]
    assert after["status"] == "registering" and after["registration"]["state"] == "draft"
