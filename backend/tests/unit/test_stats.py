"""Unit: the statistics behind evidence-based improvement (ADR-030, REQ-LRN-011). Reference values are
textbook results, so a regression in any formula is caught."""

import pytest

from app.engine import metrics, stats


# Covers: REQ-LRN-011
def test_wilson_interval_matches_reference_values():
    low, high = stats.wilson(81, 263)  # the standard worked example
    assert low == pytest.approx(0.2553, abs=1e-4) and high == pytest.approx(0.3662, abs=1e-4)
    low, high = stats.wilson(5, 10)
    assert low == pytest.approx(0.2366, abs=1e-4) and high == pytest.approx(0.7634, abs=1e-4)
    assert stats.wilson(0, 10)[0] == pytest.approx(0.0, abs=1e-12)  # never below 0, even with no successes
    assert stats.wilson(10, 10)[1] == pytest.approx(1.0)
    assert stats.wilson(0, 0) == (0.0, 1.0)  # no data: anything is possible
    with pytest.raises(ValueError):
        stats.wilson(11, 10)


# Covers: REQ-LRN-011
def test_two_proportion_z_test():
    z, p = stats.two_proportion(45, 100, 60, 100)
    assert z == pytest.approx(2.124, abs=1e-3) and p == pytest.approx(0.0337, abs=1e-4)
    z2, p2 = stats.two_proportion(60, 100, 45, 100)
    assert z2 == pytest.approx(-z) and p2 == pytest.approx(p)
    assert stats.two_proportion(0, 0, 1, 1) == (0.0, 1.0)
    assert stats.two_proportion(0, 10, 0, 10) == (0.0, 1.0)  # no variation at all


# Covers: REQ-LRN-011
def test_bayesian_comparison_is_deterministic_and_sensible():
    p = stats.prob_b_beats_a(45, 100, 60, 100)
    assert p == stats.prob_b_beats_a(45, 100, 60, 100)  # same data, same answer
    assert 0.97 < p < 0.99
    assert stats.prob_b_beats_a(50, 100, 50, 100) == pytest.approx(0.5, abs=0.02)
    assert stats.prob_b_beats_a(60, 100, 45, 100) < 0.03


# Covers: REQ-LRN-011
def test_minimum_sample_size():
    assert stats.sample_size(0.5, 0.10) == 388  # 50% → 60%, alpha 0.05, power 0.8
    assert stats.sample_size(0.3, 0.05) == 1377
    assert stats.sample_size(0.3, 0.05, power=0.9) > stats.sample_size(0.3, 0.05)
    with pytest.raises(ValueError):
        stats.sample_size(0.95, 0.10)


# Covers: REQ-LRN-011
def test_compare_needs_enough_data_and_agreement():
    small = stats.compare(4, 10, 9, 10)
    assert small.verdict == "not_enough_data" and "at least 30" in small.reason
    assert stats.compare(45, 100, 60, 100).verdict == "b_better"
    assert stats.compare(60, 100, 45, 100).verdict == "b_worse"
    assert stats.compare(50, 100, 53, 100).verdict == "no_clear_difference"
    d = stats.compare(45, 100, 60, 100).as_dict()
    assert d["ci_b"][0] < 0.6 < d["ci_b"][1] and d["p_value"] == pytest.approx(0.0337, abs=1e-4)


# Covers: REQ-LRN-011
def test_guard_metric_stops_a_rollout_only_on_a_real_rise():
    breached, why = stats.guard_breached(base_bad=10, base_n=200, new_bad=30, new_n=200, max_rise=0.03)
    assert breached and "5% to 15%" in why
    assert not stats.guard_breached(10, 200, 13, 200, max_rise=0.03)[0]  # within the allowed rise
    ok, why = stats.guard_breached(10, 200, 5, 10, max_rise=0.03)
    assert not ok and "Not enough data" in why  # too few people to judge


# Covers: REQ-LRN-008 REQ-LRN-011
def test_platform_aggregates_need_enough_agencies():
    assert metrics.k_anonymous([0.4, 0.5, 0.6, 0.7]) is None
    agg = metrics.k_anonymous([0.4, 0.5, 0.6, 0.7, 0.8])
    assert agg == {"agencies": 5, "mean": 0.6, "median": 0.6}


# Covers: REQ-LRN-011
def test_metric_definitions_are_named_and_versioned():
    names = set(metrics.METRICS)
    assert {"reply_rate", "acceptance_rate", "attendance_rate", "no_show_rate", "time_to_fill_hours",
            "suggestion_accept_rate", "steward_denials", "duplicate_effects", "cost_per_filled_seat_inr"} <= names
    assert all(m.version >= 1 and m.better in ("higher", "lower") for m in metrics.METRICS.values())
    assert {m.name for m in metrics.METRICS.values() if m.guard} >= {"no_show_rate", "duplicate_effects"}
