"""Functional: an NGO admin invites a phone number; only the account that verified that number can accept
(REQ-IDN-003)."""

from fastapi.testclient import TestClient

from app.main import app

from ..helpers import ids
from .test_api import H, client_for, staff


# Covers: REQ-IDN-003
def test_invite_by_phone_and_accept_only_with_the_verified_number():
    _, ag, _ = ids()
    b = ag["tunga-digital"]
    farah = staff("farah@seva.demo", b)
    assert staff("ravi@seva.demo", b).post("/api/agency/invitations", headers=H,
                                           json={"channel": "phone", "target": "9000000001"}).status_code == 403
    r = farah.post("/api/agency/invitations", headers=H, json={"channel": "phone", "target": "90000 00001"})
    assert r.status_code == 200, r.text
    inv = r.json()
    token = inv["token"]
    listed = farah.get("/api/agency/invitations", headers=H).json()
    assert listed[0]["hint"] == "+91 ••••• •0001" and "token" not in listed[0]

    anon = TestClient(app).get(f"/api/invitations/{token}", headers=H).json()
    assert anon["agency"].startswith("Tunga") and not anon["signed_in"] and not anon["can_accept"]
    assert TestClient(app).post(f"/api/invitations/{token}/accept", headers=H).status_code == 401

    nikhil = client_for("nikhil@seva.demo")  # signed in, but this is not his number
    assert not nikhil.get(f"/api/invitations/{token}", headers=H).json()["can_accept"]
    assert nikhil.post(f"/api/invitations/{token}/accept", headers=H).status_code == 403
    assert all(m["agency_id"] != str(b) for m in nikhil.get("/api/me", headers=H).json()["memberships"])

    asha = client_for("asha@seva.demo")  # verified +919000000001 at sign-up
    assert asha.get(f"/api/invitations/{token}", headers=H).json()["can_accept"]
    assert asha.post(f"/api/invitations/{token}/accept", headers=H).json()["status"] == "active"
    assert any(m["agency_id"] == str(b) for m in asha.get("/api/me", headers=H).json()["memberships"])
    assert farah.get("/api/agency/invitations", headers=H).json()[0]["status"] == "accepted"
    assert asha.post(f"/api/invitations/{token}/accept", headers=H).status_code == 409
