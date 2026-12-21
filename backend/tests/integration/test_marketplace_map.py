"""Integration: the map reads real PostgreSQL but shows only public activities (REQ-MKT-007)."""

import pytest
from sqlalchemy import select

from app.api.geo import map_data
from app.db import session_scope
from app.domain.social import people_band
from app.models import Opportunity, VolunteerProfile


@pytest.fixture(scope="module")
def world(fresh_db):
    return map_data()


def _titles(d):
    return {c["title"] for p in d["places"] for c in p["activities"]} | {c["title"] for c in d["elsewhere"]}


# Covers: REQ-MKT-007
def test_members_only_activities_and_undiscoverable_volunteers_stay_off_the_map(world):
    assert "Riverbank tree planting" in _titles(world)
    with session_scope(bypass_rls=True) as s:
        o = s.execute(select(Opportunity).where(Opportunity.title == "Riverbank tree planting")).scalar_one()
        o.visibility = "members"
        for p in s.execute(select(VolunteerProfile)).scalars():
            p.discoverable = False
    try:
        d = map_data()
        assert "Riverbank tree planting" not in _titles(d)
        assert all(p["volunteers"] == {"count": None, "fewer_than": 10} for p in d["places"])
    finally:
        with session_scope(bypass_rls=True) as s:
            s.execute(select(Opportunity).where(Opportunity.title == "Riverbank tree planting")).scalar_one() \
                .visibility = "public"


# Covers: REQ-MKT-007, REQ-INS-003
def test_volunteers_are_counted_where_they_say_they_live(world):
    with session_scope(bypass_rls=True) as s:
        profiles = s.execute(select(VolunteerProfile)).scalars().all()
        for p in profiles:
            p.discoverable, p.locality = True, "Sagara"
    d = map_data()
    sagara = next((p for p in d["places"] if p["taluk"] == "Sagara"), None)
    assert sagara["volunteers"] == people_band(len(profiles))  # every discoverable profile, counted only as a band
