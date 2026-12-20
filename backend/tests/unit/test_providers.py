"""Unit tests: AI provider adapters (REQ ids are added when docs/requirements/ lands)."""

import pytest

from app.providers.base import Credentials, GenerateRequest, ProviderError, ReasoningSpec
from app.providers.sim import SimBanyan, SimLantern

KEY = Credentials("sim-test-key", "")


# Covers: REQ-AIP-003
def test_budget_spec_accepts_only_numbers_in_range():
    spec = ReasoningSpec("budget", "thinking.budget_tokens", min_budget=1024, max_budget=16384, unit="tokens")
    assert spec.accepts("4096")
    assert not spec.accepts("512")
    assert not spec.accepts("high")


# Covers: REQ-AIP-003
def test_level_spec_accepts_only_named_levels():
    spec = ReasoningSpec("levels", "reasoning_effort", ("low", "medium", "high"))
    assert spec.accepts("medium") and not spec.accepts("4096")


# Covers: REQ-AIP-001 REQ-AIP-003
def test_lantern_sends_thinking_budget_only_for_reasoning_models():
    a = SimLantern()
    models = {m.id: m for m in a.discover_models(KEY)}
    with_r = a.build_wire_request(GenerateRequest("lantern-1-thinking", [{"role": "user", "content": "hi"}], "4096"),
                                  models["lantern-1-thinking"])
    assert with_r["thinking"] == {"type": "enabled", "budget_tokens": 4096}
    without = a.build_wire_request(GenerateRequest("lantern-1", [{"role": "user", "content": "hi"}]),
                                   models["lantern-1"])
    assert "thinking" not in without


# Covers: REQ-AIP-001 REQ-AIP-003
def test_banyan_sends_named_effort():
    a = SimBanyan()
    m = {m.id: m for m in a.discover_models(KEY)}["banyan-large"]
    body = a.build_wire_request(GenerateRequest("banyan-large", [{"role": "user", "content": "hi"}], "medium"), m)
    assert body["reasoning"] == {"effort": "medium"}


# Covers: REQ-AIP-003
def test_unsupported_effort_is_rejected_not_silently_sent():
    with pytest.raises(ProviderError):
        SimLantern().generate(KEY, GenerateRequest("lantern-1", [{"role": "user", "content": "hi"}], "4096"))


# Covers: REQ-AIP-005
def test_simulated_providers_reject_non_sim_keys():
    with pytest.raises(ProviderError):
        SimBanyan().validate_credentials(Credentials("real-looking-key", ""))
