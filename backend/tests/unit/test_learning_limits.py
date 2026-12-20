"""Unit: hard limits on self-learning, enforced in code (ADR-030)."""

from app.engine import learning_limits as L

A = "00000000-0000-0000-0000-00000000000a"


def change(**kw):
    return {"artefact": "skill_wording", "scope": "agency", "agency_id": A, "evidence_agencies": [A],
            "old": {"en": "x"}, "new": {"en": "y"}, **kw}


def test_allowed_change_passes():
    assert L.check_change(change()) == []


# Covers: REQ-LRN-003
def test_steward_rules_hook_order_and_code_are_refused():
    for kind in ("steward_policy", "hook_order", "code", "migration"):
        assert any("can never be changed" in p for p in L.check_change(change(artefact=kind))), kind
    assert any("not on the list" in p for p in L.check_change(change(artefact="anything_else")))


# Covers: REQ-LRN-008
def test_raising_a_budget_or_widening_an_audience_is_refused():
    assert L.check_change(change(artefact="budget"))
    out = L.check_change(change(artefact="default_setting", old={"monthly_budget_inr": 500},
                                new={"monthly_budget_inr": 900}))
    assert any("monthly_budget_inr" in p for p in out)
    out = L.check_change(change(artefact="matching_weights", new={"include_marketplace": True}))
    assert any("include_marketplace" in p for p in out)


# Covers: REQ-LRN-008
def test_one_agencys_outcomes_never_shape_another_agency():
    out = L.check_change(change(evidence_agencies=[A, "00000000-0000-0000-0000-00000000000b"]))
    assert any("only that agency's own outcomes" in p for p in out)
    out = L.check_change(change(scope="platform", agency_id=None, evidence_agencies=[A, "b", "c"]))
    assert any("enough agencies" in p for p in out)


def test_sensitive_defaults_always_go_to_the_owner():
    assert L.needs_owner(change(artefact="default_setting"))
    assert not L.needs_owner(change())


def test_loop_cannot_tune_itself_outside_fixed_bounds():
    assert L.check_loop_settings({"min_sample": 100, "alpha": 0.05}) == []
    assert any("outside its fixed bounds" in p for p in L.check_loop_settings({"min_sample": 5}))
    assert any("outside" in p for p in L.check_loop_settings({"guard_max_rise": 0.5}))
    assert any("not a setting" in p for p in L.check_loop_settings({"steward_mode": "execute"}))
