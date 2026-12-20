"""Unit: how many seats a shift may still offer."""

from app.domain.placement import seats_to_offer


# Covers: REQ-SCH-007 REQ-SCH-002
def test_open_offers_count_as_promised_seats():
    assert seats_to_offer(capacity=4, confirmed=3, open_offers=1) == 0
    assert seats_to_offer(capacity=4, confirmed=2, open_offers=1) == 1


# Covers: REQ-SCH-007
def test_never_negative_even_if_data_is_inconsistent():
    assert seats_to_offer(capacity=1, confirmed=2, open_offers=0) == 0
