"""Integration: two-step sign-in state in the database: secrets encrypted, never exported, erased by the purge,
and a second factor owed by every other browser once it is turned on (REQ-IDN-004, ADR-019)."""

from datetime import timedelta

from sqlalchemy import select

from app.clock import now
from app.db import session_scope
from app.engine import datarights, mfa
from app.models import AuditEvent, User, WebSession
from app.security import decrypt_secret, new_token

from ..helpers import ids


def _on(user_id):
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, user_id)
        secret = mfa.start_setup(u)["secret"]
        mfa.confirm_setup(u, mfa.current_code(secret, now(s)), now(s))
        return secret


# Covers: REQ-IDN-004
def test_secret_is_stored_encrypted_and_never_exported():
    users, _, _ = ids()
    secret = _on(users["meena"])
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, users["meena"])
        assert u.mfa_secret != secret and decrypt_secret(u.mfa_secret) == secret
        assert len(u.mfa_recovery) == mfa.RECOVERY_CODES and all(len(h) == 64 for h in u.mfa_recovery)
    with session_scope(user_id=users["meena"]) as s:
        account = datarights.export(s, s.get(User, users["meena"]))["account"]
    assert account["mfa_enabled_at"] and not {"mfa_secret", "mfa_pending_secret", "mfa_recovery",
                                              "mfa_last_step"} & set(account)


# Covers: REQ-IDN-004
def test_turning_it_on_asks_every_other_browser_for_the_second_factor():
    from fastapi.testclient import TestClient

    from app.main import app

    users, _, _ = ids()
    H = {"X-Seva": "1"}
    with session_scope(bypass_rls=True) as s:
        other = new_token()
        s.add(WebSession(id=other, user_id=users["asha"], workspace="personal", mfa_verified_at=now(s),
                         expires_at=now(s) + timedelta(hours=1)))
    c = TestClient(app)
    c.post("/api/demo/login", json={"email": "asha@seva.demo"}, headers=H)
    c.post("/api/auth/mfa/setup", headers=H)
    code = c.get("/api/auth/mfa/demo-code").json()["code"]
    assert c.post("/api/auth/mfa/confirm", headers=H, json={"code": code}).status_code == 200
    with session_scope(bypass_rls=True) as s:
        assert s.get(WebSession, other).mfa_verified_at is None
        actions = s.execute(select(AuditEvent.action).where(AuditEvent.user_id == users["asha"])).scalars().all()
        assert "mfa.enabled" in actions


# Covers: REQ-IDN-004 REQ-PRV-007
def test_purge_erases_the_second_factor():  # last: the purge removes nikhil's email
    users, _, _ = ids()
    _on(users["nikhil"])
    with session_scope(bypass_rls=True) as s:
        datarights.purge(s, users["nikhil"])
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, users["nikhil"])
        assert (u.mfa_secret, u.mfa_enabled_at, u.mfa_last_step, u.mfa_recovery) == (None, None, None, [])
