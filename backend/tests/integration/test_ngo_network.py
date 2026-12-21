"""Integration: the NGO network on real PostgreSQL with row-level security (REQ-NGO-009).
Only the two NGOs in a connection see it, and a connection never opens up volunteers or records."""

import pytest
from sqlalchemy import select

from app.api.social import public_card
from app.db import session_scope
from app.domain.network import NetworkError
from app.engine import network
from app.models import AgencyConnection, Application, CohostInvite, Commitment, Opportunity

from ..helpers import ids


@pytest.fixture(scope="module")
def world(fresh_db):
    _, ag, _ = ids()
    return ag["malnad-learning"], ag["tunga-digital"], ag["sahyadri-green"]


def _as(agency_id):
    return session_scope(agency_id=agency_id)


# Covers: REQ-NGO-009
def test_a_pending_request_shows_nothing_beyond_the_marketplace(world):
    malnad, tunga, sahyadri = world
    with _as(tunga) as s:
        o = network.request(s, tunga, malnad, "", "user:Farah")
    assert [c["status"] for c in o["connections"] if c["partner"]["id"] == str(malnad)] == ["pending"]
    with _as(malnad) as s:
        incoming = [c for c in network.overview(s, malnad)["connections"] if c["partner"]["id"] == str(tunga)][0]
    assert incoming["direction"] == "incoming" and "activities" not in incoming  # nothing until accepted
    with _as(sahyadri) as s:  # a third NGO sees no row of this pair
        assert not [c for c in network.overview(s, sahyadri)["connections"] if c["partner"]["id"] == str(tunga)]
        assert s.execute(select(AgencyConnection).where(AgencyConnection.requester_id == tunga)).first() is None


# Covers: REQ-NGO-009
def test_connected_partners_see_public_activities_but_no_volunteers(world):
    malnad, tunga, _ = world
    with _as(malnad) as s:
        cid = next(c["id"] for c in network.overview(s, malnad)["connections"] if c["partner"]["id"] == str(tunga))
        with pytest.raises(NetworkError, match="Only the invited"):
            with _as(tunga) as s2:
                network.decide(s2, tunga, cid, "accept", "user:Farah")
        o = network.decide(s, malnad, cid, "accept", "user:Lakshmi")
    tunga_view = next(c for c in o["connections"] if c["id"] == cid)
    assert tunga_view["status"] == "connected" and tunga_view["activities"]
    text = repr(tunga_view)
    assert "venue_private" not in text and "library, Gopala" not in text
    with _as(malnad) as s:  # Malnad's session still can't read Tunga's applications, commitments or activities
        tunga_ids = [o.id for o in s.execute(select(Opportunity).where(Opportunity.agency_id == tunga)).scalars()]
        assert tunga_ids == []
        assert s.execute(select(Application).where(Application.agency_id == tunga)).first() is None
        assert s.execute(select(Commitment).where(Commitment.agency_id == tunga)).first() is None


# Covers: REQ-NGO-009
def test_cohosting_then_disconnect_withdraws_everything(world):
    malnad, tunga, _ = world
    with session_scope(bypass_rls=True) as s:
        def opp(title):
            return s.execute(select(Opportunity).where(Opportunity.title == title)).scalar_one()
        story, tutoring = opp("Sunday story reading for children"), opp("Saturday maths tutoring")
        workshop = opp("Computer basics workshop")
    with _as(malnad) as s:
        cid = next(c["id"] for c in network.overview(s, malnad)["connections"] if c["status"] == "connected")
        with pytest.raises(NetworkError, match="your own"):
            network.invite_cohost(s, malnad, cid, workshop.id, "user:Lakshmi")  # Tunga's activity
        network.invite_cohost(s, malnad, cid, story.id, "user:Lakshmi")
        network.invite_cohost(s, malnad, cid, tutoring.id, "user:Lakshmi")
    with _as(tunga) as s:
        o = network.overview(s, tunga)
        pending = [c for c in o["cohosts"] if c["role"] == "partner" and c["status"] == "pending"]
        assert {c["title"] for c in pending} == {"Sunday story reading for children", "Saturday maths tutoring"}
        accept = next(c for c in pending if c["title"] == "Sunday story reading for children")
        network.decide_cohost(s, tunga, accept["id"], "accept", "user:Farah")
    assert public_card(story.id)["cohosts"] == ["Tunga Digital Seva Foundation (fictional)"]
    with _as(tunga) as s:
        network.decide(s, tunga, cid, "end", "user:Farah")
    with session_scope(bypass_rls=True) as s:
        states = {i.status for i in s.execute(select(CohostInvite).where(CohostInvite.connection_id == cid)).scalars()}
    assert states == {"withdrawn", "ended"}
    assert public_card(story.id)["cohosts"] == []
    with _as(malnad) as s:
        assert not [c for c in network.overview(s, malnad)["connections"]
                    if c["partner"]["id"] == str(tunga) and c["status"] in ("pending", "connected")]
