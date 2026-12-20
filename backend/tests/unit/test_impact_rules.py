"""Unit: the arithmetic behind the activity and impact charts."""

from datetime import UTC, datetime

from app.clock import IST
from app.engine.impact import last_months, month_key, rate


# Covers: REQ-INS-001
def test_fill_rate_from_counts():
    assert rate(48, 50) == 0.96  # the requirement's example
    assert rate(0, 0) is None  # no seats: no rate, never a made-up 0%
    assert rate(3, 3) == 1.0


# Covers: REQ-INS-001
def test_months_are_counted_in_india_time_and_wrap_years():
    assert month_key(datetime(2026, 11, 30, 20, 0, tzinfo=UTC)) == "2026-12"  # 1:30 am IST, 1 Dec
    assert last_months(datetime(2027, 2, 10, tzinfo=IST), 4) == ["2026-11", "2026-12", "2027-01", "2027-02"]
