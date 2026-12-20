"""Functional: the AI provider catalogue and saving a custom provider over HTTP."""

from app.db import session_scope
from app.engine import ai_config
from app.models import AiAccount
from app.providers import custom

from ..helpers import ids
from .test_api import H, staff

GOOD = {"name": "Campus GPU lab", "base_url": "https://openrouter.ai/api/v1", "auth_header": "Authorization",
        "secret": "sk-or-fictional-0000-abcd", "models": ["meta-llama/llama-3-8b"], "capabilities": ["chat", "json"]}


def admin():
    _, ag, _ = ids()
    return staff("farah@seva.demo", ag["tunga-digital"]), ag["tunga-digital"]


# Covers: REQ-AIP-005
def test_catalogue_shows_indian_providers_as_planned_with_their_facts():
    c, _ = admin()
    rows = {r["id"]: r for r in c.get("/api/agency/settings/ai/providers").json()}
    sarvam = rows["sarvam"]
    assert sarvam["state"] == "planned" and not sarvam["implemented"]
    assert sarvam["origin"] == "india" and "Kannada" in sarvam["kannada"]
    assert sarvam["endpoint"] == "https://api.sarvam.ai/v1/chat/completions"
    assert rows["sarvam-translate"]["capabilities"] == ["translation"]
    assert rows["openrouter"]["state"] == "planned"
    assert rows["ai4bharat-indictrans2"]["needs_outside_setup"] is True
    # the simulators are still the only usable ones
    assert {r["id"] for r in rows.values() if r["implemented"]} == {"sim-lantern", "sim-banyan"}


# Covers: REQ-AIP-007 REQ-AIP-005 REQ-AIP-006
def test_admin_saves_custom_provider_which_stays_requires_setup_and_is_never_used(monkeypatch):
    monkeypatch.setattr(custom, "system_resolver", lambda host: ["104.18.2.3"])  # no real DNS in tests
    c, agency_id = admin()
    r = c.post("/api/agency/settings/ai/custom-providers", json=GOOD, headers=H)
    assert r.status_code == 200, r.text
    acc = r.json()
    assert acc["provider_id"] == "custom" and acc["status"] == "requires_setup"
    assert acc["masked_identity"] == "Authorization: …abcd"
    assert "sk-or-fictional" not in r.text  # the key is write-only
    assert acc["models"][0]["verified"] is False
    # testing it does not contact anything and does not make it usable
    t = c.post(f"/api/agency/settings/ai/accounts/{acc['id']}", json={"action": "test"}, headers=H)
    assert t.status_code == 200 and t.json()["status"] == "requires_setup"
    rows = {r["id"]: r for r in c.get("/api/agency/settings/ai/providers").json()}
    assert rows["custom"]["state"] == "requires_setup" and rows["custom"]["accounts"] == 1
    # and the settings check refuses to pick it for any lane
    with session_scope(agency_id=agency_id) as s:
        ok, problem, *_ = ai_config.check_choice(s, agency_id, {"account_id": acc["id"],
                                                                "model": "meta-llama/llama-3-8b"})
        assert not ok and "requires_setup" in problem
        assert s.get(AiAccount, acc["id"]).secret_encrypted != GOOD["secret"]


# Covers: REQ-AIP-007
def test_unsafe_custom_addresses_are_refused(monkeypatch):
    c, _ = admin()
    monkeypatch.setattr(custom, "system_resolver", lambda host: ["169.254.169.254"])
    r = c.post("/api/agency/settings/ai/custom-providers", json=GOOD, headers=H)
    assert r.status_code == 400 and "private or reserved" in r.json()["detail"]
    monkeypatch.setattr(custom, "system_resolver", lambda host: ["104.18.2.3"])
    r = c.post("/api/agency/settings/ai/custom-providers", json={**GOOD, "base_url": "https://my-server.example.com/v1"},
               headers=H)
    assert r.status_code == 400 and "approved AI hosts" in r.json()["detail"]


# Covers: REQ-AIP-007
def test_coordinators_cannot_add_custom_providers(monkeypatch):
    monkeypatch.setattr(custom, "system_resolver", lambda host: ["104.18.2.3"])
    _, ag, _ = ids()
    ravi = staff("ravi@seva.demo", ag["tunga-digital"])  # coordinator, not admin
    assert ravi.post("/api/agency/settings/ai/custom-providers", json=GOOD, headers=H).status_code == 403
