"""Integration: an NGO invitation links to an account only after the invited phone or email is verified by
its owner (REQ-IDN-003)."""

import uuid

import pytest
from sqlalchemy import select, text

from app.db import session_scope
from app.engine import invitations as I
from app.models import AgencyInvitation, Membership, User
from app.security import hash_password

from ..helpers import ids


def _person(phone, verified):
    with session_scope(bypass_rls=True) as s:
        u = User(email=f"p-{uuid.uuid4().hex[:6]}@seva.demo", name="Pavan Test", password_hash=hash_password("x"),
                 email_verified=False, is_demo=True, phone=phone, phone_verified=verified)
        s.add(u)
        s.flush()
        return u.id


def _invite(agency, target, channel="phone", roles=("volunteer",)):
    with session_scope(agency_id=agency) as s:
        return I.create(s, agency, channel, target, list(roles), "Farah Khan")


def _members(uid, agency):
    with session_scope(bypass_rls=True) as s:
        return s.execute(select(Membership).where(Membership.user_id == uid, Membership.agency_id == agency)
                         ).scalars().all()


# Covers: REQ-IDN-003
def test_unverified_number_creates_no_membership_and_owner_links_existing_account():
    _, ag, _ = ids()
    b = ag["tunga-digital"]
    phone = f"+9187{uuid.uuid4().int % 10**8:08d}"
    owner = _person(phone, verified=False)
    stranger = _person(f"+9186{uuid.uuid4().int % 10**8:08d}", verified=True)
    inv = _invite(b, phone[3:])  # typed as a plain 10-digit number
    assert inv["hint"].endswith(phone[-4:]) and phone not in str(inv) and inv["link"].startswith("/join/")
    with session_scope(bypass_rls=True) as s:
        row = s.get(AgencyInvitation, uuid.UUID(inv["id"]))
        assert phone not in row.target_hash and inv["token"] not in row.token_hash  # only hashes are stored
    for uid in (stranger, owner):  # someone else, and the owner before verifying: nothing happens
        with session_scope(bypass_rls=True) as s:
            assert not I.preview(s, inv["token"], s.get(User, uid))["can_accept"]
            with pytest.raises(I.InvitationError) as e:
                I.accept(s, inv["token"], s.get(User, uid))
            assert e.value.status == 403
        assert _members(uid, b) == []
    with session_scope(bypass_rls=True) as s:  # the owner verifies the number (one-time code sign-in)
        s.get(User, owner).phone_verified = True
    users_before = _count_users()
    with session_scope(bypass_rls=True) as s:
        assert I.preview(s, inv["token"], s.get(User, owner))["can_accept"]
        r = I.accept(s, inv["token"], s.get(User, owner))
    assert r["roles"] == ["volunteer"] and r["status"] == "active"
    assert len(_members(owner, b)) == 1 and _count_users() == users_before  # linked, not a new account
    with session_scope(bypass_rls=True) as s:
        with pytest.raises(I.InvitationError, match="accepted"):
            I.accept(s, inv["token"], s.get(User, owner))  # single use


def _count_users():
    with session_scope(bypass_rls=True) as s:
        return s.execute(text("select count(*) from users")).scalar()


# Covers: REQ-IDN-003
def test_email_invitation_extends_an_existing_membership_with_the_role():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    inv = _invite(a, " Asha@Seva.Demo ", channel="email", roles=["coordinator"])
    assert inv["hint"] == "a•••@seva.demo"
    with session_scope(bypass_rls=True) as s:
        r = I.accept(s, inv["token"], s.get(User, users["asha"]))
    assert r["roles"] == ["coordinator", "volunteer"]


# Covers: REQ-IDN-003 REQ-PRV-001
def test_rules_revoke_expiry_duplicates_and_isolation():
    _, ag, _ = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    with pytest.raises(I.InvitationError, match="admins are added by hand"):
        _invite(b, "9123400001", roles=["admin"])
    with pytest.raises(I.InvitationError, match="10-digit"):
        _invite(b, "12345")
    first = _invite(b, "9123400002")
    with pytest.raises(I.InvitationError) as e:
        _invite(b, "+91 91234 00002")
    assert e.value.status == 409
    with session_scope(agency_id=a) as s:  # NGO A cannot see or revoke NGO B's invitations
        assert all(x["id"] != first["id"] for x in I.listing(s))
        with pytest.raises(I.InvitationError):
            I.revoke(s, uuid.UUID(first["id"]), "Lakshmi")
    with session_scope(agency_id=b) as s:
        assert I.revoke(s, uuid.UUID(first["id"]), "Farah")["status"] == "revoked"
    second = _invite(b, "9123400003")
    with session_scope(bypass_rls=True) as s:
        s.execute(text("update agency_invitations set expires_at = now() - interval '1 minute' where id = :i"),
                  {"i": second["id"]})
    with session_scope(bypass_rls=True) as s:
        assert I.preview(s, second["token"], None)["status"] == "expired"
        with pytest.raises(I.InvitationError, match="not valid"):
            I.preview(s, "made-up-token", None)
