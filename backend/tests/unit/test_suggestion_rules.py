"""Unit: the Steward's screen for Manager suggestions and their fingerprints (ADR-021, REQ-AGT-010)."""

import uuid

from app.engine import skills, suggestions

A = uuid.uuid4()
SKILL = skills.get("volunteer_invitation")


def body():
    return dict(SKILL.body)


# Covers: REQ-AGT-010
def test_wording_change_passes_when_it_keeps_every_required_fact():
    assert suggestions.check(None, A, "skill_wording", "communications", {"skill_id": SKILL.id, "body": body()}) == []


# Covers: REQ-AGT-010 REQ-LRN-003
def test_authority_kind_lane_and_extra_keys_are_refused():
    def problems(kind, lane, change):
        return " ".join(suggestions.check(None, A, kind, lane, change))

    assert "not a kind" in problems("steward_policy", "communications", {})
    widened = problems("skill_wording", "communications", {"skill_id": SKILL.id, "body": body(), "max_recipients": 500})
    assert "authority" in widened and "max_recipients" in widened
    assert "communications lane" in problems("skill_wording", "recruit", {"skill_id": SKILL.id, "body": body()})
    assert "Unknown skill" in problems("skill_wording", "communications", {"skill_id": "nope", "body": {}})
    broken = {lang: "Hello {name}" for lang in SKILL.languages}  # drops the required facts
    assert problems("skill_wording", "communications", {"skill_id": SKILL.id, "body": broken})


# Covers: REQ-AGT-010
def test_fingerprint_ignores_key_order_and_changes_with_content():
    a = suggestions.fingerprint("lane_model", "communications", {"model": "x", "account_id": "1"})
    b = suggestions.fingerprint("lane_model", "communications", {"account_id": "1", "model": "x"})
    c = suggestions.fingerprint("lane_model", "communications", {"account_id": "1", "model": "y"})
    assert a == b != c and len(a) == 64
