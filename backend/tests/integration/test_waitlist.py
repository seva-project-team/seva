"""Integration: full shifts waitlist new applicants; a cancellation offers the seat to the next person."""

from sqlalchemy import func, select

from app.domain import placement as P
from app.models import Application, Commitment, Offer

from ..helpers import ids
from .test_placement import accept, acting_on, offer_for, personal
from .test_workflow import publish_reading_club


def apply(user, shift):
    with personal(user) as s:
        return P.apply(s, user, shift, {"display_name": "Volunteer"}).status


def status_of(user, shift):
    with personal(user) as s:
        return s.execute(select(Application.status).where(Application.user_id == user,
                                                          Application.shift_id == shift)).scalar_one()


# Covers: REQ-MKT-006 REQ-SCH-007
def test_cancellation_offers_the_seat_to_the_first_waitlisted_person_only():
    users, ag, _ = ids()
    a, lakshmi = ag["malnad-learning"], users["lakshmi"]
    shift = publish_reading_club(a, lakshmi, capacity=1, title="One seat circle")
    first = accept(users["divya"], offer_for(users["divya"], shift, a, lakshmi))

    assert apply(users["kiran"], shift) == "waitlisted"  # full: joins the waitlist
    assert apply(users["sana"], shift) == "waitlisted"

    with acting_on(a, users["divya"]) as s:  # Divya can't make it any more
        P.cancel_commitment(s, first, P.Actor(f"user:{users['divya']}", users["divya"]))

    assert status_of(users["kiran"], shift) == "offered"  # first in line gets the offer
    assert status_of(users["sana"], shift) == "waitlisted"  # nobody else is promised the same seat
    with personal(users["kiran"]) as s:
        kiran_offer = s.execute(select(Offer.id).where(Offer.user_id == users["kiran"],
                                                       Offer.shift_id == shift)).scalar_one()
    accept(users["kiran"], kiran_offer)
    with acting_on(a) as s:
        confirmed = s.execute(select(func.count()).select_from(Commitment).where(
            Commitment.shift_id == shift, Commitment.status == "confirmed")).scalar()
        assert confirmed == 1  # never above capacity
        sana_app = s.execute(select(Application.id).where(Application.user_id == users["sana"],
                                                          Application.shift_id == shift)).scalar_one()
        try:
            P.make_offer(s, sana_app, P.Actor(f"user:{lakshmi}", lakshmi))
            raise AssertionError("a full shift must not make another offer")
        except P.DomainError as e:
            assert e.code == "shift_full"


# Covers: REQ-SCH-007
def test_no_promotion_while_an_offer_is_still_open():
    users, ag, _ = ids()
    a, lakshmi = ag["malnad-learning"], users["lakshmi"]
    shift = publish_reading_club(a, lakshmi, capacity=2, title="Two seat circle")
    c1 = accept(users["meena"], offer_for(users["meena"], shift, a, lakshmi))
    offer_for(users["arjun"], shift, a, lakshmi)  # second seat promised, not yet accepted
    with acting_on(a) as s:
        assert P.promote_from_waitlist(s, shift) is None  # open offer already covers the free seat
    with acting_on(a, users["meena"]) as s:
        P.cancel_commitment(s, c1, P.Actor(f"user:{users['meena']}", users["meena"]))
    # one seat freed, one open offer outstanding: still nothing to promote (no one is waitlisted either)
    with acting_on(a) as s:
        assert P.promote_from_waitlist(s, shift) is None
