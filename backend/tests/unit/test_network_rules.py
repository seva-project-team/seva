"""Unit: who may connect, answer and end in the NGO network (REQ-NGO-009). Pure, no database."""

import uuid
from types import SimpleNamespace as NS

import pytest

from app.domain import network as N

A, B, C = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def _agency(i, state="active", verification="simulated"):
    return NS(id=i, name=str(i), agency_type="ngo", region="Shivamogga", causes=["education"], state=state,
              verification=verification)


# Covers: REQ-NGO-009
@pytest.mark.parametrize("target,why", [(_agency(B, state="suspended"), "Only active"),
                                        (_agency(B, verification="none"), "Only verified"), (None, "No such")])
def test_only_active_verified_organizations_connect(target, why):
    with pytest.raises(N.NetworkError, match=why):
        N.check_request(_agency(A), target, set())


# Covers: REQ-NGO-009
def test_no_self_or_duplicate_connections():
    with pytest.raises(N.NetworkError, match="itself"):
        N.check_request(_agency(A), _agency(A), set())
    with pytest.raises(N.NetworkError, match="already"):
        N.check_request(_agency(A), _agency(B), {frozenset((B, A))})
    N.check_request(_agency(A), _agency(B), {frozenset((A, C))})  # another pair is fine


# Covers: REQ-NGO-009
def test_only_the_invited_side_answers_and_either_side_ends():
    conn = NS(requester_id=A, target_id=B, status="pending")
    with pytest.raises(N.NetworkError, match="Only the invited"):
        N.check_decision(conn, A, "accept")
    N.check_decision(conn, B, "accept")
    N.check_decision(conn, A, "end")  # withdrawing a request
    with pytest.raises(N.NetworkError) as e:
        N.check_decision(conn, C, "end")
    assert e.value.status == 404  # a third NGO learns nothing
    with pytest.raises(N.NetworkError, match="already ended"):
        N.check_decision(NS(requester_id=A, target_id=B, status="ended"), B, "end")


# Covers: REQ-NGO-009
def test_a_partner_profile_holds_public_fields_only():
    p = N.profile(_agency(A))
    assert set(p) == set(N.PROFILE_FIELDS)
    conn = NS(requester_id=A, target_id=B)
    assert N.direction(conn, A) == "outgoing" and N.direction(conn, B) == "incoming" and N.other(conn, A) == B
