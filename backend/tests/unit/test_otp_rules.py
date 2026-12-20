"""Pure rules for phone numbers and one-time codes (app/domain/otp.py)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain import otp

T0 = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)


# Covers: REQ-IDN-004
@pytest.mark.parametrize("raw", ["9876543210", "+91 98765 43210", "098765-43210", "919876543210", "(98765) 43210"])
def test_indian_mobiles_normalise_to_e164(raw):
    assert otp.normalise_phone(raw) == "+919876543210"


# Covers: REQ-IDN-004
@pytest.mark.parametrize("raw", ["", "12345", "5876543210", "+1 415 555 0100", "98765432101", "abcdefghij"])
def test_invalid_numbers_are_rejected(raw):
    assert otp.normalise_phone(raw) is None


# Covers: REQ-IDN-004
def test_mask_shows_last_four_digits_only():
    assert otp.mask_phone("+919876543210") == "+91 ••••••3210"


# Covers: REQ-IDN-004
def test_codes_are_six_digits_and_hash_is_bound_to_phone_and_secret():
    code = otp.new_code()
    assert len(code) == 6 and code.isdigit()
    h = otp.hash_code(code, "+919876543210", "s" * 32)
    assert code not in h
    assert otp.code_matches(code, "+919876543210", "s" * 32, h)
    assert not otp.code_matches(code, "+919876543211", "s" * 32, h)  # another phone
    assert not otp.code_matches(code, "+919876543210", "t" * 32, h)  # another server secret


# Covers: REQ-IDN-004
def test_at_most_three_codes_per_window():
    two = [T0, T0 + timedelta(minutes=1)]
    assert otp.can_request(two, T0 + timedelta(minutes=2))
    three = two + [T0 + timedelta(minutes=2)]
    assert not otp.can_request(three, T0 + timedelta(minutes=3))
    # once the first request is older than 15 minutes, a new one is allowed
    assert otp.can_request(three, T0 + timedelta(minutes=15, seconds=1))


# Covers: REQ-IDN-004
def test_verify_refusals():
    exp = T0 + otp.CODE_TTL
    assert otp.verify_refusal(0, exp, False, T0) is None
    assert otp.verify_refusal(otp.MAX_ATTEMPTS - 1, exp, False, T0) is None
    assert otp.verify_refusal(otp.MAX_ATTEMPTS, exp, False, T0) == "locked"
    assert otp.verify_refusal(0, exp, False, exp) == "expired"
    assert otp.verify_refusal(0, exp, True, T0) == "used"
