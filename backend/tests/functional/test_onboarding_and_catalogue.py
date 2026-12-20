"""Functional: signup without an NGO, public opportunity data, agency lifecycle, planned connectors."""

from fastapi.testclient import TestClient

from app.api import platform
from app.config import Settings
from app.main import app

from ..helpers import ids
from .test_api import H, client_for, staff


# Covers: REQ-IDN-002 REQ-MKT-002
def test_signup_without_an_ngo_then_search():
    c = TestClient(app)
    r = c.post("/api/auth/signup", headers=H, json={"name": "Tara (fictional)", "email": "tara@seva.demo",
                                                    "password": "long-enough-1", "adult_confirmed": True})
    assert r.status_code == 200, r.text
    me = c.get("/api/me").json()
    assert me["workspace"] == "personal" and me["memberships"] == [] and me["staff_workspaces"] == []
    # no location shared: text and mode filters still work
    everything = c.get("/api/me/discover").json()
    assert everything
    maths = c.get("/api/me/discover", params={"q": "maths"}).json()
    assert maths and all("maths" in (s["title"] + s["description"]).lower() for s in maths)
    assert c.get("/api/me/discover", params={"mode": "remote"}).json() == []  # seed has only on-site shifts


# Covers: REQ-IDN-002
def test_signup_requires_adult_confirmation():
    r = TestClient(app).post("/api/auth/signup", headers=H, json={
        "name": "Young (fictional)", "email": "young@seva.demo", "password": "long-enough-1", "adult_confirmed": False})
    assert r.status_code in (400, 422)


# Covers: REQ-MKT-001
def test_public_listing_hides_private_venue_and_rosters():
    nikhil = client_for("nikhil@seva.demo")
    shifts = nikhil.get("/api/me/discover").json()
    assert shifts
    for s in shifts:
        assert "venue_private" not in s and "people" not in s and "meeting_url" not in s
        assert "library" not in str(s).lower()  # the seeded private venue text never leaks


# Covers: REQ-NGO-002 REQ-NGO-003
def test_agency_lifecycle_with_correction_and_simulated_verification():
    nik = client_for("nikhil@seva.demo")
    r = nik.post("/api/agencies/register", headers=H, json={
        "name": "Bhadra Reading Circle (fictional)", "region": "Bhadravathi", "registration_number": "SIM-0001"})
    assert r.status_code == 200 and r.json()["state"] == "submitted"
    aid = r.json()["id"]
    rev = client_for("reviewer@seva.demo")
    assert rev.post(f"/api/platform/agencies/{aid}/transition", headers=H,
                    json={"to": "active", "reason": "skip ahead"}).status_code == 409  # not allowed from submitted
    rev.post(f"/api/platform/agencies/{aid}/transition", headers=H,
             json={"to": "needs_correction", "reason": "Registration number unreadable"}).raise_for_status()
    row = next(a for a in rev.get("/api/platform/agencies").json() if a["id"] == aid)
    assert row["state"] == "needs_correction"
    last = row["history"][-1]
    assert last["reason"] == "Registration number unreadable" and last["actor"].startswith("reviewer:")
    for step in ("submitted", "verified", "active"):
        rev.post(f"/api/platform/agencies/{aid}/transition", headers=H,
                 json={"to": step, "reason": f"move to {step}"}).raise_for_status()
    row = next(a for a in rev.get("/api/platform/agencies").json() if a["id"] == aid)
    assert row["state"] == "active" and row["verification"] == "simulated"


# Covers: REQ-NGO-003 REQ-OPS-006
def test_simulated_verification_refused_in_production(monkeypatch):
    rev = client_for("reviewer@seva.demo")
    nik = client_for("nikhil@seva.demo")
    aid = nik.post("/api/agencies/register", headers=H, json={"name": "Prod Check (fictional)",
                                                              "region": "Sagara"}).json()["id"]
    monkeypatch.setattr(platform, "get_settings", lambda: Settings(env="production", secret_key="x" * 40))
    r = rev.post(f"/api/platform/agencies/{aid}/transition", headers=H, json={"to": "verified", "reason": "check"})
    assert r.status_code == 409 and "production" in r.json()["detail"]


# Covers: REQ-OPS-006 REQ-CON-001
def test_planned_live_connectors_cannot_be_activated():
    users, ag, _ = ids()
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    r = lakshmi.post("/api/agency/settings/connectors", headers=H,
                     json={"connector_id": "whatsapp-business", "secret": "real-token", "config": {"label": "x"}})
    assert r.status_code == 400 and "planned" in r.json()["detail"].lower()


# Covers: REQ-QA-001 REQ-IDN-002
def test_duplicate_registration_is_refused_without_creating_a_second_account():
    body = {"name": "Asha again (fictional)", "email": "ASHA@seva.demo", "password": "long-enough-1",
            "adult_confirmed": True}
    r = TestClient(app).post("/api/auth/signup", headers=H, json=body)
    assert r.status_code == 409
    from sqlalchemy import func, select

    from app.db import session_scope
    from app.models import User
    with session_scope(bypass_rls=True) as s:
        assert s.execute(select(func.count()).select_from(User).where(User.email == "asha@seva.demo")).scalar() == 1
