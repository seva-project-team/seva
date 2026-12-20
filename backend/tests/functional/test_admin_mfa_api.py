"""Functional: an admin turns on two-step sign-in; signing in then needs the second factor (REQ-IDN-004)."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app

from ..helpers import ids
from .test_api import H, client_for, staff


def demo_code(c):
    r = c.get("/api/auth/mfa/demo-code")
    assert r.status_code == 200, r.text
    return r.json()["code"]


def wrong(code: str) -> str:
    return str((int(code) + 1) % 10**6).zfill(6)


def next_step(monkeypatch, seconds=30):
    """Move the clock on one step so a fresh code exists (a used code never works twice)."""
    from app import clock
    real = clock.real_now
    monkeypatch.setattr(clock, "real_now", lambda: real() + timedelta(seconds=seconds))


# Covers: REQ-IDN-004
def test_admin_with_mfa_on_must_give_a_second_factor_at_sign_in(monkeypatch):
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    first = staff("lakshmi@seva.demo", a)
    me = first.get("/api/me").json()
    assert me["mfa"] == {"enabled": False, "setup_started": False, "recovery_codes_left": 0, "is_admin": True,
                         "required": False, "pending": False}

    setup = first.post("/api/auth/mfa/setup", headers=H).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/") and setup["simulated_authenticator"]
    assert first.post("/api/auth/mfa/confirm", headers=H, json={"code": wrong(demo_code(first))}).status_code == 400
    codes = first.post("/api/auth/mfa/confirm", headers=H, json={"code": demo_code(first)}).json()["recovery_codes"]
    assert len(codes) == 8
    assert first.get("/api/me").json()["mfa"]["enabled"]
    assert first.get("/api/agency/members").status_code == 200  # this browser proved it during setup

    # a new sign-in: first factor done, second owed
    second = client_for("lakshmi@seva.demo")
    me = second.get("/api/me").json()
    assert me["mfa"]["pending"] and me["memberships"] == [] and me["staff_workspaces"] == []
    assert second.post("/api/me/workspace", headers=H, json={"workspace": str(a)}).status_code == 401
    assert second.get("/api/me/data").status_code == 401
    next_step(monkeypatch)
    r = second.post("/api/auth/mfa/verify", headers=H, json={"code": wrong(demo_code(second))})
    assert r.status_code == 400 and "4 tries left" in r.json()["detail"]
    assert second.post("/api/auth/mfa/verify", headers=H, json={"code": demo_code(second)}).json()["method"] == "code"
    assert not second.get("/api/me").json()["mfa"]["pending"]
    assert second.post("/api/me/workspace", headers=H, json={"workspace": str(a)}).status_code == 200

    # a recovery code works once
    third = client_for("lakshmi@seva.demo")
    r = third.post("/api/auth/mfa/verify", headers=H, json={"recovery_code": codes[0]}).json()
    assert r["method"] == "recovery" and r["recovery_codes_left"] == 7
    fourth = client_for("lakshmi@seva.demo")
    assert fourth.post("/api/auth/mfa/verify", headers=H, json={"recovery_code": codes[0]}).status_code == 400

    # five wrong codes end the session
    fifth = client_for("lakshmi@seva.demo")
    for _ in range(4):
        assert fifth.post("/api/auth/mfa/verify", headers=H, json={"code": "000000"}).status_code == 400
    assert fifth.post("/api/auth/mfa/verify", headers=H, json={"code": "000000"}).status_code == 429
    assert fifth.get("/api/me").status_code == 401

    # turning it off needs a fresh code
    next_step(monkeypatch, 60)
    assert second.post("/api/auth/mfa/off", headers=H, json={"code": "123"}).status_code == 400
    assert second.post("/api/auth/mfa/off", headers=H, json={"code": demo_code(second)}).status_code == 200
    assert not client_for("lakshmi@seva.demo").get("/api/me").json()["mfa"]["pending"]


# Covers: REQ-IDN-004
def test_production_rule_admin_tools_need_mfa_turned_on(monkeypatch):
    _, ag, _ = ids()
    monkeypatch.setattr(get_settings(), "admin_mfa_required", True)
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    assert farah.get("/api/me").json()["mfa"]["required"]
    r = farah.post("/api/agency/settings/ai/accounts", headers=H, json={})
    assert r.status_code == 403 and "two-step" in r.json()["detail"]
    reviewer = client_for("reviewer@seva.demo")
    assert reviewer.get("/api/platform/agencies").status_code == 403
    # the reviewer reaches Privacy to turn it on; a staff-only account has no volunteer profile to preview
    assert reviewer.get("/api/me/share-preview").json()["fields"] == {}
    # coordinators and volunteers are not admins: nothing changes for them
    assert staff("ravi@seva.demo", ag["tunga-digital"]).get("/api/agency/members").status_code == 200
    assert not client_for("asha@seva.demo").get("/api/me").json()["mfa"]["required"]
    # once on, the admin tools open again
    farah.post("/api/auth/mfa/setup", headers=H)
    farah.post("/api/auth/mfa/confirm", headers=H, json={"code": demo_code(farah)})
    assert farah.post("/api/agency/settings/ai/accounts", headers=H, json={}).status_code != 403


# Covers: REQ-IDN-004 REQ-IDN-005
def test_simulated_authenticator_is_demo_only(monkeypatch):
    c = client_for("asha@seva.demo")
    c.post("/api/auth/mfa/setup", headers=H)
    assert c.get("/api/auth/mfa/demo-code").status_code == 200
    monkeypatch.setattr(type(get_settings()), "demo_enabled", property(lambda self: False))
    assert c.get("/api/auth/mfa/demo-code").status_code == 404
    assert TestClient(app).get("/api/auth/mfa/demo-code").status_code == 401

