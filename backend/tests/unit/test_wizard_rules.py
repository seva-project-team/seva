"""Unit: registration wizard step validation, resume point and the deterministic test workflow."""

import pytest

from app.engine import steward
from app.engine import wizard as W


# Covers: REQ-NGO-001
def test_identity_validation_rejects_unknown_time_zone_and_short_names():
    ok = W.validate_step("identity", {"name": "Tunga Readers (fictional)", "region": "Shivamogga",
                                      "timezone": "Asia/Kolkata", "causes": ["reading"]})
    assert ok["language"] == "kn" and ok["agency_type"] == "ngo"
    with pytest.raises(ValueError, match="time zone"):
        W.validate_step("identity", {"name": "Tunga Readers", "region": "Shivamogga", "timezone": "Mars/Base"})
    with pytest.raises(ValueError, match="name"):
        W.validate_step("identity", {"name": "x", "region": "Shivamogga"})
    with pytest.raises(ValueError, match="Unknown step"):
        W.validate_step("payments", {})


# Covers: REQ-NGO-001
def test_policies_only_accept_delegable_actions_and_known_modes():
    assert W.validate_step("policies", {"delegated": {"seva.make_offer": "ask"}})["data_retention_days"] == 365
    with pytest.raises(ValueError, match="can't be delegated"):
        W.validate_step("policies", {"delegated": {"payments.pay": "execute"}})
    with pytest.raises(ValueError, match="Unknown mode"):
        W.validate_step("policies", {"delegated": {"seva.make_offer": "always"}})
    with pytest.raises(ValueError):
        W.validate_step("policies", {"data_retention_days": 7})
    assert W.validate_step("integrations", {"planned": ["sim-mail", "sim-mail"]})["planned"] == ["sim-mail"]
    with pytest.raises(ValueError, match="Unknown connector"):
        W.validate_step("integrations", {"planned": ["real-gmail"]})


# Covers: REQ-NGO-001
def test_resume_point_is_the_first_unfinished_step():
    assert W.next_step([]) == "identity"
    assert W.next_step(["identity"]) == "admin"
    assert W.next_step(["identity", "admin", "policies"]) == "integrations"
    assert W.missing({"done": ["identity", "admin"]}) == ["policies", "test"]
    assert W.missing({"done": list(W.REQUIRED)}) == []  # integrations are optional


# Covers: REQ-NGO-001
def test_dry_run_reports_each_choice_and_never_allows_unconsented_outreach():
    acts = W.effective_actions({"seva.make_offer": "draft"})
    assert acts["seva.make_offer"]["mode"] == "draft"
    assert acts["sim-mail.send_message"]["max_recipients"] == 60  # limits survive a mode change
    checks = {c["id"]: c for c in W.dry_run(acts, steward.DEFAULT_RULES)}
    assert all(c["ok"] for c in checks.values())
    assert "draft" in checks["mode:seva.make_offer"]["text"]
    bad = W.dry_run(W.effective_actions({"seva.invite_marketplace": "execute"}), {**steward.DEFAULT_RULES,
                                                                                 "payments_enabled": True})
    failed = {c["id"] for c in bad if not c["ok"]}
    assert failed == {"marketplace_consent", "payments"}
