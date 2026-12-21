"""Integration: share cards read real PostgreSQL (REQ-INS-004). The public card reads past row-level security,
so these tests check it still hands out only public activities and only public fields."""

import uuid

import pytest
from sqlalchemy import select

from app.api import social as api
from app.db import session_scope
from app.domain import social
from app.models import Commitment, Opportunity, Shift

from ..helpers import ids

PAGE = "<html><head><title>Seva</title></head><body><div id=root></div></body></html>"


def _opp(title):
    with session_scope(bypass_rls=True) as s:
        return s.execute(select(Opportunity).where(Opportunity.title == title)).scalar_one()


@pytest.fixture(scope="module")
def world(fresh_db):
    return ids()


# Covers: REQ-INS-004
def test_public_card_counts_places_from_confirmed_commitments(world):
    o = _opp("Sunday story reading for children")
    card = api.public_card(o.id)
    with session_scope(bypass_rls=True) as s:
        sh = s.execute(select(Shift).where(Shift.opportunity_id == o.id)).scalar_one()
        confirmed = len(s.execute(select(Commitment).where(Commitment.shift_id == sh.id,
                                                           Commitment.status == "confirmed")).all())
    assert card["next"][0]["places_left"] == sh.capacity - confirmed
    assert "Reading room" not in repr(card) and "Meena" not in repr(card)


# Covers: REQ-INS-004
def test_members_only_and_unknown_activities_have_no_card(world):
    o = _opp("Saturday maths tutoring")
    with session_scope(bypass_rls=True) as s:
        s.get(Opportunity, o.id).visibility = "members"
    try:
        with pytest.raises(social.SocialError):
            api.public_card(o.id)
        assert api.preview_html(str(o.id), PAGE, "http://seva.test") is None
    finally:
        with session_scope(bypass_rls=True) as s:
            s.get(Opportunity, o.id).visibility = "public"
    with pytest.raises(social.SocialError):
        api.public_card(uuid.uuid4())
    assert api.preview_html("not-a-uuid", PAGE, "http://seva.test") is None


# Covers: REQ-INS-004
def test_preview_page_carries_the_activity_title(world):
    o = _opp("Computer basics workshop")
    out = api.preview_html(str(o.id), PAGE, "http://seva.test/")
    assert 'property="og:title" content="Computer basics workshop"' in out
    assert f'content="http://seva.test/o/{o.id}"' in out and "B library" not in out
