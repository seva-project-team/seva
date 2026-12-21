"""Unit: the self-learning loop's pure rules on the deterministic simulator (ADR-030)."""

from app.domain import learning as L
from app.engine import learning_limits

POP = L.population("unit-test-ngo")
QUIET = [21, 8]


def _cfg(**kw):
    return {**L.DEFAULT_CONFIG, **kw}


# Covers: REQ-LRN-002
def test_the_simulator_is_deterministic_and_differs_between_agencies():
    a1 = L.simulate([_cfg()], POP, 42, 500)[0]
    a2 = L.simulate([_cfg()], L.population("unit-test-ngo"), 42, 500)[0]
    assert a1 == a2
    assert L.population("another-ngo").kannada_share != POP.kannada_share
    assert abs(sum(L.activity_by_hour(POP).values()) - 1) < 0.01


# Covers: REQ-LRN-002
def test_a_candidate_is_typed_and_never_repeats_a_failed_value():
    first = L.candidate("reminder_hour", _cfg(), POP, [])
    assert set(first) == {"new", "evidence", "expected"} and "activity_by_hour" in first["evidence"]
    again = L.candidate("reminder_hour", _cfg(), POP, [{"new": first["new"], "status": "rejected"}])
    assert again["new"] != first["new"]
    retry = L.candidate("reminder_hour", _cfg(), POP, [{"new": first["new"], "status": "unproven"}])
    assert retry["new"] == first["new"]  # unproven may be tried again
    assert L.candidate("reminder_lead", _cfg(reminder_lead_hours=2), POP, []) is None  # already in use


# Covers: REQ-LRN-004
def test_replay_rejects_a_change_that_improves_replies_but_breaks_quiet_hours():
    late = _cfg(reminder_hour=21)
    rep = L.replay("reminder_hour", _cfg(), late, POP, 7, L.DEFAULT_LOOP, QUIET)
    assert rep["comparison"]["rate_b"] > rep["comparison"]["rate_a"]  # it would get more replies...
    assert rep["code"] == "quiet_hours" and rep["checks"]["quiet_hours"] > 0  # ...but is refused


# Covers: REQ-LRN-004
def test_replay_passes_a_clearly_better_change_with_zero_safety_violations():
    best = max(L.activity_by_hour(POP).items(), key=lambda kv: kv[1])[0]
    rep = L.replay("reminder_hour", _cfg(), _cfg(reminder_hour=best), POP, 7, L.DEFAULT_LOOP, QUIET)
    assert rep["code"] == "passed" and rep["checks"] == {"quiet_hours": 0, "duplicates": 0, "unauthorized": 0}


# Covers: REQ-LRN-005
def test_a_slice_where_no_shows_rise_past_the_guard_rolls_back():
    sl = L.slice_trial("reminder_lead", _cfg(), _cfg(reminder_lead_hours=2), POP, 11, L.DEFAULT_LOOP)
    assert sl["code"] == "rolled_back" and sl["guard"]["breached"]
    assert sl["guard"]["rate_b"] - sl["guard"]["rate_a"] > L.DEFAULT_LOOP["guard_max_rise"]


# Covers: REQ-LRN-005
def test_a_slice_below_the_minimum_sample_stays_unproven():
    strict = {**L.DEFAULT_LOOP, "min_sample": 5000}
    sl = L.slice_trial("reminder_hour", _cfg(), _cfg(reminder_hour=19), POP, 11, strict)
    assert sl["code"] == "unproven" and sl["comparison"]["verdict"] == "not_enough_data"


# Covers: REQ-LRN-007
def test_a_kind_rejected_repeatedly_ranks_lower():
    fresh = dict(L.rank_kinds({}))
    assert len(set(fresh.values())) == 1  # nothing known yet: every kind starts equal
    ranked = L.rank_kinds({"audience_widen": {"rejected": 3}, "reminder_hour": {"adopted": 1}})
    order = [k for k, _ in ranked]
    assert order[0] == "reminder_hour" and order[-1] == "audience_widen"


# Covers: REQ-LRN-007
def test_the_loop_tunes_its_own_thresholds_only_inside_fixed_bounds():
    loop = {**L.DEFAULT_LOOP, "slice_fraction": 0.25, "guard_max_rise": 0.01}
    assert L.tune_settings(loop, ["unproven", "rolled_back"], learning_limits.LOOP_BOUNDS) == {}  # at the bounds
    moved = L.tune_settings(L.DEFAULT_LOOP, ["unproven", "rolled_back"], learning_limits.LOOP_BOUNDS)
    assert moved["slice_fraction"][1] == 0.15 and moved["guard_max_rise"][1] == 0.02
    assert learning_limits.check_loop_settings({"slice_fraction": 0.5})  # outside bounds: refused
