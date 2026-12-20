"""Unit: authenticator codes (RFC 6238), replay protection, recovery codes, setup rules (REQ-IDN-004)."""

import base64
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.engine import mfa

RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()  # RFC 6238 appendix B, SHA-1


def at(seconds: int) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)


def user(**kw):
    base = dict(email="lakshmi@seva.demo", phone=None, name="Lakshmi", is_platform_reviewer=False,
                mfa_secret=None, mfa_pending_secret=None, mfa_enabled_at=None, mfa_last_step=None, mfa_recovery=[])
    return SimpleNamespace(**{**base, **kw})


# Covers: REQ-IDN-004
@pytest.mark.parametrize(("t", "code"), [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"),
                                         (2000000000, "279037")])
def test_codes_match_the_rfc_6238_test_vectors(t, code):
    assert mfa.current_code(RFC_SECRET, at(t)) == code


# Covers: REQ-IDN-004
def test_one_step_of_clock_drift_is_accepted_and_a_used_code_never_works_twice():
    t = at(1111111109)
    step = mfa.step_of(t)
    prev, nxt = mfa.code_at(RFC_SECRET, step - 1), mfa.code_at(RFC_SECRET, step + 1)
    assert mfa.match_step(RFC_SECRET, prev, t, None) == step - 1
    assert mfa.match_step(RFC_SECRET, nxt, t, None) == step + 1
    assert mfa.match_step(RFC_SECRET, mfa.code_at(RFC_SECRET, step - 2), t, None) is None
    assert mfa.match_step(RFC_SECRET, "081804", t, last_step=step) is None  # replay
    assert mfa.match_step(RFC_SECRET, nxt, t, last_step=step) == step + 1
    assert mfa.match_step(RFC_SECRET, "08 18 04", t, None) == step  # spaces are fine
    for bad in ("", "12345", "abcdef", "1234567"):
        assert mfa.match_step(RFC_SECRET, bad, t, None) is None


# Covers: REQ-IDN-004
def test_setup_is_active_only_after_a_correct_code_and_recovery_codes_work_once():
    u = user()
    out = mfa.start_setup(u)
    assert out["otpauth_uri"].startswith("otpauth://totp/Seva%3Alakshmi%40seva.demo?secret=")
    assert out["secret"] not in (u.mfa_pending_secret or "")  # stored encrypted
    assert not mfa.is_on(u)
    t = at(1_800_000_000)
    with pytest.raises(mfa.MfaError):
        mfa.confirm_setup(u, str((int(mfa.current_code(out["secret"], t)) + 1) % 10**6).zfill(6), t)
    codes = mfa.confirm_setup(u, mfa.current_code(out["secret"], t), t)
    assert mfa.is_on(u) and u.mfa_pending_secret is None and len(codes) == mfa.RECOVERY_CODES
    assert all(c not in str(u.mfa_recovery) for c in codes)  # only hashes are kept
    with pytest.raises(mfa.MfaError):
        mfa.start_setup(u)  # already on
    with pytest.raises(mfa.MfaError):
        mfa.check(u, mfa.current_code(out["secret"], t), None, t)  # the setup code can't be reused
    assert mfa.check(u, None, codes[0].upper(), t) == "recovery"
    assert len(u.mfa_recovery) == mfa.RECOVERY_CODES - 1
    with pytest.raises(mfa.MfaError):
        mfa.check(u, None, codes[0], t)
    later = at(1_800_000_000 + 60)
    mfa.turn_off(u, mfa.current_code(out["secret"], later), later)
    assert not mfa.is_on(u) and u.mfa_secret is None and u.mfa_recovery == []


# Covers: REQ-IDN-004
def test_who_counts_as_an_admin_and_when_it_is_required(monkeypatch):
    member = [{"roles": ["coordinator"], "status": "active"}]
    admin = [{"roles": ["admin"], "status": "active"}]
    assert not mfa.is_admin(user(), member)
    assert mfa.is_admin(user(), admin)
    assert not mfa.is_admin(user(), [{"roles": ["admin"], "status": "removed"}])
    assert mfa.is_admin(user(is_platform_reviewer=True), [])
    st = SimpleNamespace(env="demo", admin_mfa_required=None)
    monkeypatch.setattr(mfa, "get_settings", lambda: st)
    assert not mfa.required_for_admins()
    st.env = "production"
    assert mfa.required_for_admins()
    st.admin_mfa_required = False
    assert not mfa.required_for_admins()
