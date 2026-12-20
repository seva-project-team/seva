"""Unit: a proposed time is confirmed only with booking evidence (provider accepted AND a receipt)."""

from app.engine import booking, lifecycle


# Covers: REQ-AGT-011
def test_confirmed_needs_a_sent_row_and_a_receipt():
    assert booking.classify(None, False) == "not_booked"
    for pending in ("pending", "sending", "uncertain", "draft"):
        assert booking.classify(pending, False) == "proposed"
    assert booking.classify("sent", False) == "proposed"  # accepted, but no evidence seen yet
    assert booking.classify("sent", True) == "confirmed"
    for bad in ("dead", "cancelled", "blocked"):
        assert booking.classify(bad, True) == "failed"


# Covers: REQ-AGT-011 REQ-AGT-003
def test_scheduling_lane_declares_the_full_lifecycle():
    assert lifecycle.LANE_STEPS["schedule"] == lifecycle.STEPS
