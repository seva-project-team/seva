"""Unit: what a social share card may contain (REQ-INS-004, REQ-INS-003). Pure functions, no database."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS

import pytest

from app.domain import social

AT = datetime(2026, 12, 21, 4, 0, tzinfo=UTC)


def _opp(**kw):
    base = dict(id="11111111-2222-3333-4444-555555555555", title="Saturday maths tutoring", cause="education",
                description="Help Class 7 students.", skills=["maths"], languages=["kn"], mode="onsite",
                area="Shivamogga", venue_private="Community hall (fictional)", meeting_url_private="https://x",
                visibility="public", status="published")
    return NS(**{**base, **kw})


AGENCY = NS(name="Malnad Learning Trust (fictional)", state="active", verification="simulated")


def _shift(hours_from_now, capacity=3, status="open"):
    start = AT + timedelta(hours=hours_from_now)
    return NS(starts_at=start, ends_at=start + timedelta(hours=2), capacity=capacity, status=status)


# Covers: REQ-INS-004
def test_opportunity_card_holds_only_public_fields():
    card = social.opportunity_card(_opp(), AGENCY, [(_shift(5), 1), (_shift(-30), 0)], AT)
    text = repr(card)
    assert "Community hall" not in text and "https://x" not in text
    assert card["organization"] == AGENCY.name and card["area"] == "Shivamogga"
    assert len(card["next"]) == 1 and card["next"][0]["places_left"] == 2  # past shift dropped
    assert card["url"] == "/o/11111111-2222-3333-4444-555555555555"


# Covers: REQ-INS-004
def test_remote_activity_shows_no_area_and_long_text_is_cut():
    card = social.opportunity_card(_opp(mode="remote", description="x" * 500), AGENCY, [], AT)
    assert card["area"] == "" and len(card["description"]) == 280 and card["next"] == []


# Covers: REQ-INS-004
@pytest.mark.parametrize("opp,agency", [
    (_opp(visibility="members"), AGENCY), (_opp(status="draft"), AGENCY), (_opp(status="cancelled"), AGENCY),
    (_opp(), NS(name="X", state="suspended", verification="none")), (None, AGENCY)])
def test_non_public_activities_have_no_card(opp, agency):
    with pytest.raises(social.SocialError) as e:
        social.opportunity_card(opp, agency, [], AT)
    assert e.value.status == 404


# Covers: REQ-INS-004, REQ-INS-003
@pytest.mark.parametrize("n,count,fewer", [(0, None, 10), (9, None, 10), (10, 10, None), (42, 42, None)])
def test_small_groups_are_never_counted_exactly(n, count, fewer):
    assert social.people_band(n) == {"count": count, "fewer_than": fewer}


# Covers: REQ-INS-004
def test_impact_card_rounds_hours():
    card = social.impact_card("Tunga", "2026-12", 125, 3, 2)
    assert card["hours"] == 2.1 and card["volunteers"] == {"count": None, "fewer_than": 10}


# Covers: REQ-INS-004
def test_preview_tags_are_escaped_and_absolute():
    card = social.opportunity_card(_opp(title='Tea <script>alert(1)</script> & "talk"'), AGENCY,
                                   [(_shift(5), 0)], AT)
    page = "<html><head><title>Seva</title></head><body></body></html>"
    out = social.inject_head(page, card, "https://seva.example/")
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert 'content="https://seva.example/o/11111111-2222-3333-4444-555555555555"' in out
    assert out.count("<title>") == 1 and "Malnad Learning Trust" in out.split("<title>")[1]
