"""Unit: certificate and share-link rules (ADR-018). Pure functions, no database."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as R

import pytest

from app.domain import sharing as D

A, B = uuid.uuid4(), uuid.uuid4()
T0 = datetime(2026, 12, 1, 10, tzinfo=UTC)


def rec(agency, minutes, status="verified", days=0, org=None):
    return R(id=uuid.uuid4(), agency_id=agency, issuer_name=org or ("NGO A" if agency == A else "NGO B"),
             title="Reading", service_date=T0 - timedelta(days=days), verified_minutes=minutes, status=status,
             phone="+91 98450 00000", email="priya@example.org", revoked_reason="")


# Covers: REQ-PAS-003
def test_a_link_limited_to_ngo_a_shows_only_a_and_counts_only_verified():
    recs = [rec(A, 120), rec(A, 60, status="superseded"), rec(A, 30, status="revoked"), rec(B, 90)]
    v = D.shared_view(recs, [A], "Priya")
    assert v["organizations"] == ["NGO A"] and v["total_minutes"] == 120 and len(v["records"]) == 1
    assert D.shared_view(recs, [], "Priya")["total_minutes"] == 210  # no choice means every NGO


# Covers: REQ-PAS-003
def test_the_view_holds_only_the_allowlisted_fields_never_contact_details():
    v = D.shared_view([rec(A, 60)], [], "Priya")
    assert set(v["records"][0]) == set(D.SHARED_FIELDS)
    assert "98450" not in str(v) and "@" not in str(v)


# Covers: REQ-PAS-003
def test_link_status_revoked_beats_expired():
    exp = T0 + timedelta(days=7)
    assert D.link_status(exp, None, T0) == "active"
    assert D.link_status(exp, None, exp) == "expired"
    assert D.link_status(exp, T0, T0 + timedelta(days=30)) == "revoked"
    assert D.link_status(exp, T0 + timedelta(hours=1), T0) == "active"  # switched off later than "now"


# Covers: REQ-PAS-003
def test_expiry_must_be_one_of_the_offered_choices():
    assert [D.check_expiry(d) for d in D.EXPIRY_DAYS] == list(D.EXPIRY_DAYS)
    for bad in (0, 1, 31, 10_000):
        with pytest.raises(D.SharingError):
            D.check_expiry(bad)


# Covers: REQ-PAS-002
def test_revoke_reason_is_required_trimmed_and_bounded():
    assert D.check_revoke_reason("  Hours  entered twice ") == "Hours entered twice"
    for bad in ("", "  ", "no", "x" * 301):
        with pytest.raises(D.SharingError):
            D.check_revoke_reason(bad)


# Covers: REQ-PAS-002
def test_certificate_number_is_short_stable_and_readable():
    rid = uuid.UUID("12345678-9abc-def0-1234-56789abcdef0")
    assert D.certificate_number(rid) == D.certificate_number(str(rid)) == "SEVA-12345678"


# Covers: REQ-PAS-003
def test_records_are_newest_first():
    v = D.shared_view([rec(A, 10, days=5), rec(A, 20, days=1), rec(A, 30, days=3)], [], "Priya")
    assert [r["minutes"] for r in v["records"]] == [20, 30, 10]
