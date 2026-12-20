"""The signup → two NGOs → private conflict → later slot path (V2 §2 items 2–3, scenario D core)."""

import threading

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import ProgrammingError

from app.clock import now
from app.db import session_scope
from app.domain import placement as P
from app.models import Commitment, Offer, VolunteerProfile

from ..helpers import ids


def personal(user):
    return session_scope(user_id=user)


def acting_on(agency, user=None):
    return session_scope(agency_id=agency, user_id=user)


def offer_for(user, shift, agency, staff):
    with personal(user) as s:
        prof = s.get(VolunteerProfile, user)
        app = P.apply(s, user, shift, P.share_preview(prof))
        app_id = app.id
    with acting_on(agency, staff) as s:
        return P.make_offer(s, app_id, P.Actor(f"user:{staff}", staff)).id


def accept(user, offer_id, replaces=None):
    with personal(user) as s:
        o = s.get(Offer, offer_id)
        agency = o.agency_id
    with acting_on(agency, user) as s:
        return P.accept_offer(s, user, offer_id, replaces=replaces).id


# Covers: REQ-IDN-001 REQ-SCH-003 REQ-SCH-004 REQ-SCH-006 REQ-PRV-002
def test_one_account_two_ngos_private_conflict_and_later_slot():
    users, ag, shifts = ids()
    asha, a, b = users["asha"], ag["malnad-learning"], ag["tunga-digital"]
    tutoring = shifts["Saturday maths tutoring"][0]
    morning_b, afternoon_b = shifts["Computer basics workshop"]

    # Asha joins B with the same account (B has open membership)
    with acting_on(b, asha) as s:
        prof = s.get(VolunteerProfile, asha)
        m = P.request_membership(s, asha, b, P.share_preview(prof))
        assert m.status == "active"

    # accept A 9-11
    c_a = accept(asha, offer_for(asha, tutoring, a, users["lakshmi"]))

    # B offers 10-12; accepting is refused privately
    o_b = offer_for(asha, morning_b, b, users["farah"])
    with pytest.raises(P.DomainError) as e:
        accept(asha, o_b)
    assert e.value.code == "time_conflict"
    assert e.value.private["overlaps"][0]["organization"].startswith("Malnad")  # only Asha sees this

    # B's view: the offer is still just "open"; nothing about A is visible to B
    with acting_on(b, users["farah"]) as s:
        assert s.get(Offer, o_b).status == "open"
        assert s.execute(select(Commitment).where(Commitment.user_id == asha)).scalars().all() == []
        with pytest.raises(ProgrammingError):  # app role has no access to schedule_blocks at all
            s.execute(text("select * from schedule_blocks")).all()

    with personal(asha) as s:
        P.decline_offer(s, asha, o_b)
    with acting_on(b, users["farah"]) as s:
        assert s.get(Offer, o_b).status == "declined"  # no reason stored anywhere B can read

    # later B slot 2-4 pm works
    c_b = accept(asha, offer_for(asha, afternoon_b, b, users["farah"]))

    # Asha sees both commitments in one calendar; each NGO sees only its own
    with personal(asha) as s:
        cal = s.execute(text("select * from my_calendar()")).mappings().all()
        c_now = now(s)
        upcoming = {r["commitment_id"] for r in cal if r["starts_at"] > c_now}
        assert upcoming == {c_a, c_b}  # the seed's past (completed) service is history, not upcoming
    with acting_on(a, users["lakshmi"]) as s:
        seen = {c.id for c in s.execute(select(Commitment)).scalars()}  # the seed adds A's other commitments
        assert c_a in seen and c_b not in seen
    with acting_on(b, users["farah"]) as s:
        seen = {c.id for c in s.execute(select(Commitment)).scalars()}
        assert c_b in seen and c_a not in seen


# Covers: REQ-SCH-001 REQ-SCH-002
def test_duplicate_application_rejected():
    users, ag, shifts = ids()
    nikhil = users["nikhil"]
    sh = shifts["Computer basics workshop"][0]
    with personal(nikhil) as s:
        P.apply(s, nikhil, sh, {"display_name": "Nikhil"})
    with personal(nikhil) as s, pytest.raises(P.DomainError) as e:
        P.apply(s, nikhil, sh, {"display_name": "Nikhil"})
    assert e.value.code == "duplicate"


# Covers: REQ-SCH-002 REQ-SCH-003
def test_simultaneous_overlapping_acceptances_only_one_wins():
    users, ag, shifts = ids()
    meena = users["meena"]
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    o1 = offer_for(meena, shifts["Saturday maths tutoring"][0], a, users["lakshmi"])
    o2 = offer_for(meena, shifts["Computer basics workshop"][0], b, users["farah"])
    results, barrier = [], threading.Barrier(2)

    def go(oid):
        barrier.wait()
        try:
            accept(meena, oid)
            results.append("ok")
        except P.DomainError as e:
            results.append(e.code)

    ts = [threading.Thread(target=go, args=(o,)) for o in (o1, o2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(results) == ["ok", "time_conflict"]


# Covers: REQ-SCH-002
def test_last_seat_race():
    users, ag, shifts = ids()
    b = ag["tunga-digital"]
    sh = shifts["Computer basics workshop"][1]  # afternoon, capacity 4, Asha already holds one seat
    people = ["divya", "kiran", "sana", "tejas"]
    offers = [offer_for(users[p], sh, b, users["farah"]) for p in people]
    results, barrier = [], threading.Barrier(len(people))

    def go(p, oid):
        barrier.wait()
        try:
            accept(users[p], oid)
            results.append("ok")
        except P.DomainError as e:
            results.append(e.code)

    ts = [threading.Thread(target=go, args=(p, o)) for p, o in zip(people, offers, strict=True)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results.count("ok") == 3 and results.count("shift_full") == 1


# Covers: REQ-SCH-002
def test_offer_consumed_once():
    users, ag, shifts = ids()
    with personal(users["asha"]) as s:
        o = s.execute(select(Offer).where(Offer.user_id == users["asha"], Offer.status == "consumed")).scalars().first()
    with pytest.raises(P.DomainError) as e:
        accept(users["asha"], o.id)
    assert e.value.code == "offer_used"


# Covers: REQ-SCH-006
def test_reschedule_keeps_old_booking_on_failure():
    users, ag, shifts = ids()
    asha, b = users["asha"], ag["tunga-digital"]
    with personal(asha) as s:
        cal = s.execute(text("select * from my_calendar() where status='confirmed'")).mappings().all()
    afternoon = next(r for r in cal if r["agency_name"].startswith("Tunga"))
    tutoring = next(r for r in cal if r["agency_name"].startswith("Malnad"))
    # try to move the B afternoon commitment to B morning (10-12) -> overlaps A, must fail and keep afternoon
    oid = offer_for(asha, shifts["Computer basics workshop"][0], b, users["farah"])
    with pytest.raises(P.DomainError):
        accept(asha, oid, replaces=afternoon["commitment_id"])
    with personal(asha) as s:
        still = s.execute(text("select commitment_id from my_calendar() where status='confirmed'")).scalars().all()
    assert set(still) == {afternoon["commitment_id"], tutoring["commitment_id"]}
