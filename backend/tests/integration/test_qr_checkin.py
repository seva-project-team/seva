"""Integration: QR check-in on real PostgreSQL with row-level security (REQ-PAS-004, issue #46)."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.clock import advance, now
from app.db import session_scope
from app.domain import placement as P
from app.domain.checkin import CODE_TTL, CheckinError
from app.engine import checkin
from app.models import Application, Checkin, Commitment, Opportunity, ServiceRecord, Shift

from ..helpers import ids

BASE = "http://seva.test"
VENUE = (13.9299, 75.5681)


def _shift(a, staff, title, starts_in=timedelta(minutes=10)):
    with session_scope(agency_id=a, user_id=staff) as s:
        start = now(s) + starts_in
        o = Opportunity(agency_id=a, title=title, cause="education", skills=["maths"], languages=["kn"],
                        mode="onsite", area="Shivamogga", visibility="public", offer_policy="manual")
        s.add(o)
        s.flush()
        sh = Shift(agency_id=a, opportunity_id=o.id, starts_at=start, ends_at=start + timedelta(hours=2), capacity=3)
        s.add(sh)
        s.flush()
        P.publish(s, o.id, P.Actor(f"user:{staff}", staff))
        return sh.id


def _place(a, staff, u, shift_id):
    actor = P.Actor(f"user:{staff}", staff)
    with session_scope(agency_id=a, user_id=staff) as s:
        app = Application(agency_id=a, shift_id=shift_id, user_id=u, status="submitted", source="self",
                          shared_profile={"display_name": "Test Volunteer"}, match_reason="test")
        s.add(app)
        s.flush()
        offer_id = P.make_offer(s, app.id, actor).id
    with session_scope(agency_id=a, user_id=u) as s:
        P.accept_offer(s, u, offer_id)


def _code(a, shift_id, lat=None, lng=None):
    with session_scope(agency_id=a) as s:
        made = checkin.issue_code(s, shift_id, "Coordinator", BASE, lat, lng)
    return made["link"].rsplit("/", 1)[1], made


def _scan(u, token, lat=None, lng=None):
    with session_scope(bypass_rls=True) as s:
        return checkin.check_in(s, u, token, lat, lng)


@pytest.fixture(scope="module")
def world(fresh_db):
    users, ag, _ = ids()
    a, lakshmi = ag["malnad-learning"], users["lakshmi"]
    shift = _shift(a, lakshmi, "QR test: reading circle")
    other = _shift(a, lakshmi, "QR test: another activity")
    _place(a, lakshmi, users["sana"], shift)
    _place(a, lakshmi, users["tejas"], other)
    return users, ag, shift, other


# Covers: REQ-PAS-004
def test_a_valid_scan_checks_in_once_and_a_second_scan_says_already(world):
    users, ag, shift, _ = world
    token, made = _code(ag["malnad-learning"], shift, *VENUE)
    assert made["qr_svg"].startswith("<svg") and made["proximity"] is True
    first = _scan(users["sana"], token, VENUE[0] + 0.001, VENUE[1])
    assert first["status"] == "checked_in" and first["near_venue"] is True
    again = _scan(users["sana"], token)
    assert again["status"] == "already" and again["at"] == first["at"]
    with session_scope(bypass_rls=True) as s:
        assert s.execute(select(func.count()).select_from(Checkin).where(Checkin.shift_id == shift)).scalar() == 1
        row = s.execute(select(Checkin).where(Checkin.shift_id == shift)).scalar_one()
        assert {c for c in row.__table__.columns.keys()} >= {"near_venue"}
        assert not {"lat", "lng", "latitude", "longitude"} & set(row.__table__.columns.keys())  # never stored


# Covers: REQ-PAS-004
def test_a_check_in_alone_credits_no_hours(world):
    users, ag, shift, _ = world
    with session_scope(bypass_rls=True) as s:
        c = s.execute(select(Commitment).where(Commitment.shift_id == shift)).scalar_one()
        assert s.execute(select(ServiceRecord).where(ServiceRecord.user_id == c.user_id,
                                                     ServiceRecord.title == "QR test: reading circle")).first() is None
    with session_scope(agency_id=ag["malnad-learning"]) as s:
        assert checkin.for_shift(s, shift)[c.id]["method"] == "qr"


# Covers: REQ-PAS-004 REQ-PRV-001
def test_a_code_for_one_activity_never_checks_anyone_into_another(world):
    users, ag, shift, other = world
    token, _ = _code(ag["malnad-learning"], shift)
    with pytest.raises(CheckinError) as e:
        _scan(users["tejas"], token)  # Tejas is confirmed on the *other* activity, not this one
    assert e.value.status == 403
    with session_scope(bypass_rls=True) as s:
        assert s.execute(select(Checkin).where(Checkin.user_id == users["tejas"])).first() is None


# Covers: REQ-PAS-004
def test_invalid_and_expired_codes_are_refused(world):
    users, ag, _, other = world
    with pytest.raises(CheckinError) as e:
        _scan(users["tejas"], "not-a-real-code-at-all-xyz")
    assert e.value.status == 404
    token, _ = _code(ag["malnad-learning"], other)
    with session_scope(bypass_rls=True) as s:
        advance(s, int(CODE_TTL.total_seconds()) + 1)
    try:
        with pytest.raises(CheckinError) as e:
            _scan(users["tejas"], token)
        assert e.value.status == 410
    finally:
        with session_scope(bypass_rls=True) as s:
            advance(s, -(int(CODE_TTL.total_seconds()) + 1))


# Covers: REQ-PAS-004 REQ-PRV-001
def test_ngo_b_cannot_make_codes_for_ngo_a_and_codes_wait_for_the_window(world):
    users, ag, shift, _ = world
    with session_scope(agency_id=ag["tunga-digital"]) as s, pytest.raises(CheckinError) as e:
        checkin.issue_code(s, shift, "Farah", BASE)
    assert e.value.status == 404
    later = _shift(ag["malnad-learning"], users["lakshmi"], "QR test: next week", starts_in=timedelta(days=7))
    with session_scope(agency_id=ag["malnad-learning"]) as s, pytest.raises(CheckinError) as e:
        checkin.issue_code(s, later, "Lakshmi", BASE)
    assert e.value.status == 409


# Covers: REQ-PAS-004 REQ-PRV-001
def test_check_ins_are_visible_to_the_ngo_and_the_volunteer_only(world):
    users, ag, shift, _ = world
    with session_scope(agency_id=ag["tunga-digital"]) as s:
        assert s.execute(select(Checkin)).scalars().all() == []
    with session_scope(user_id=users["sana"]) as s:
        assert len(s.execute(select(Checkin)).scalars().all()) == 1
    with session_scope(user_id=users["meena"]) as s:
        assert s.execute(select(Checkin)).scalars().all() == []
