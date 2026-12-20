"""Unit tests: password hashing, credential encryption, masking, production config guard."""

import pytest

from app.config import Settings
from app.security import decrypt_secret, encrypt_secret, hash_password, mask, verify_password


# Covers: REQ-IDN-004
def test_password_hash_verifies_and_rejects():
    h = hash_password("seva-demo-123")
    assert h != "seva-demo-123"
    assert verify_password("seva-demo-123", h) and not verify_password("wrong", h)


# Covers: REQ-CON-005
def test_secret_round_trip_and_ciphertext_differs():
    token = encrypt_secret("sim-abc-1234")
    assert "sim-abc" not in token and decrypt_secret(token) == "sim-abc-1234"


# Covers: REQ-CON-005
def test_mask_shows_only_prefix_and_last_four():
    assert mask("sim-abcdefgh1234") == "sim-…1234"


# Covers: REQ-CON-005
def test_production_refuses_default_secret():
    with pytest.raises(RuntimeError):
        Settings(env="production").check()
    Settings(env="production", secret_key="x" * 40).check()


# Covers: REQ-IDN-005
def test_demo_features_off_in_production():
    assert Settings(env="demo").demo_enabled and not Settings(env="production").demo_enabled
