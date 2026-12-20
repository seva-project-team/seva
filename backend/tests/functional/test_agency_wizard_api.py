"""Functional: the registration wizard over HTTP, including resume after closing and resubmitting."""

from .test_api import H, client_for

IDENTITY = {"name": "Sharavathi Helpers (fictional)", "region": "Sagara", "timezone": "Asia/Kolkata"}
ADMIN = {"responsible_admin": "Nikhil (fictional)", "admin_role": "President", "registration_number": "SIM-9",
         "evidence_note": "Trust deed, simulated check"}


# Covers: REQ-NGO-001 REQ-NGO-002
def test_wizard_resumes_then_submits_once_every_required_step_is_done():
    nik = client_for("nikhil@seva.demo")
    r = nik.post("/api/agencies/wizard", headers=H, json={"data": IDENTITY})
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    assert r.json()["step"] == "admin" and r.json()["state"] == "draft"
    assert nik.put(f"/api/agencies/{aid}/wizard/admin", headers=H, json={"data": ADMIN}).json()["step"] == "policies"

    # "closes the browser": a fresh client for the same person finds the draft at the same step
    again = client_for("nikhil@seva.demo")
    draft = next(d for d in again.get("/api/agencies/wizard").json() if d["id"] == aid)
    assert draft["step"] == "policies" and draft["data"]["admin"]["admin_role"] == "President"

    assert again.post(f"/api/agencies/{aid}/wizard/submit", headers=H).status_code == 409  # not finished
    assert again.put(f"/api/agencies/{aid}/wizard/policies", headers=H,
                     json={"data": {"delegated": {"seva.make_offer": "loud"}}}).status_code == 422
    again.put(f"/api/agencies/{aid}/wizard/policies", headers=H, json={"data": {}}).raise_for_status()
    assert again.post(f"/api/agencies/{aid}/wizard/goto", headers=H, json={"step": "identity"}).json()["step"] == \
        "identity"
    t = again.post(f"/api/agencies/{aid}/wizard/test", headers=H).json()
    assert t["test"]["passed"] and t["test"]["simulated"] and t["missing"] == []
    done = again.post(f"/api/agencies/{aid}/wizard/submit", headers=H)
    assert done.status_code == 200 and done.json()["state"] == "submitted"
    assert all(d["id"] != aid for d in again.get("/api/agencies/wizard").json())  # no longer editable
    assert again.put(f"/api/agencies/{aid}/wizard/admin", headers=H, json={"data": ADMIN}).status_code == 409

    # a reviewer asks for a correction: the same wizard opens again and resubmits
    rev = client_for("reviewer@seva.demo")
    rev.post(f"/api/platform/agencies/{aid}/transition", headers=H,
             json={"to": "needs_correction", "reason": "Deed page 2 missing"}).raise_for_status()
    assert any(d["id"] == aid and d["state"] == "needs_correction" for d in again.get("/api/agencies/wizard").json())
    assert again.post(f"/api/agencies/{aid}/wizard/submit", headers=H).json()["state"] == "submitted"


# Covers: REQ-NGO-001
def test_someone_else_cannot_see_or_edit_the_draft():
    nik = client_for("nikhil@seva.demo")
    aid = nik.post("/api/agencies/wizard", headers=H, json={"data": {**IDENTITY, "name": "Private Draft"}}).json()["id"]
    asha = client_for("asha@seva.demo")
    assert all(d["id"] != aid for d in asha.get("/api/agencies/wizard").json())
    assert asha.put(f"/api/agencies/{aid}/wizard/admin", headers=H, json={"data": ADMIN}).status_code == 404
    assert nik.post("/api/agencies/wizard", headers=H, json={"data": {"name": "x"}}).status_code == 422
