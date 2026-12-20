"""Unit: QR check-in rules (REQ-PAS-004, issue #46). Pure functions, no database."""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain import checkin as D

START = datetime(2026, 12, 27, 4, 30, tzinfo=UTC)  # 10:00 IST
END = START + timedelta(hours=2)
SHIVAMOGGA = (13.9299, 75.5681)


# Covers: REQ-PAS-004
def test_codes_work_from_half_an_hour_before_until_the_end():
    D.window_check(START, END, START - timedelta(minutes=30))
    D.window_check(START, END, END - timedelta(seconds=1))
    for at in (START - timedelta(minutes=31), END, END + timedelta(hours=1)):
        with pytest.raises(D.CheckinError) as e:
            D.window_check(START, END, at)
        assert e.value.status == 409


# Covers: REQ-PAS-004
def test_a_code_expires_after_its_ttl_and_refreshes_well_before():
    made = START
    assert D.code_status(made + D.CODE_TTL, made + D.CODE_TTL - timedelta(seconds=1)) == "valid"
    assert D.code_status(made + D.CODE_TTL, made + D.CODE_TTL) == "expired"
    assert D.REFRESH_EVERY < D.CODE_TTL  # the screen shows a new code before people's scans can go stale


# Covers: REQ-PAS-004
def test_proximity_is_near_far_or_unknown_never_a_failure():
    next_door = (SHIVAMOGGA[0] + 0.001, SHIVAMOGGA[1])  # about 110 m north
    across_town = (SHIVAMOGGA[0] + 0.02, SHIVAMOGGA[1])  # about 2.2 km
    assert D.near_venue(SHIVAMOGGA, next_door) is True
    assert D.near_venue(SHIVAMOGGA, across_town) is False
    assert D.near_venue(SHIVAMOGGA, (None, None)) is None
    assert D.near_venue((None, None), next_door) is None
    assert D.near_venue(SHIVAMOGGA, (200.0, 0.0)) is None  # nonsense readings are ignored, not trusted


# Covers: REQ-PAS-004
def test_distance_is_sane():
    assert D.distance_m(SHIVAMOGGA, SHIVAMOGGA) == 0
    assert 100 < D.distance_m(SHIVAMOGGA, (SHIVAMOGGA[0] + 0.001, SHIVAMOGGA[1])) < 120
