"""Integration: certificates and share links on real PostgreSQL with row-level security (ADR-018)."""

import pytest
from sqlalchemy import select, text

from app.clock import advance
from app.db import session_scope
from app.domain.passport import summarise
from app.domain.sharing import SharingError
from app.engine import broker, datarights, sharing
from app.models import Notification, ServiceRecord, ShareLink, User

from ..helpers import ids

BASE = "http://seva.test"


@pytest.fixture(scope="module")
def world(fresh_db):
    users, ag, _ = ids()
    return users, ag


def _asha_records(asha, agency):
    with session_scope(bypass_rls=True) as s:
        return s.execute(select(ServiceRecord.id).where(
            ServiceRecord.user_id == asha, ServiceRecord.agency_id == agency, ServiceRecord.status == "verified")
        ).scalars().all()


def _total(asha):
    with session_scope(user_id=asha) as s:
        return summarise(s.execute(select(ServiceRecord).where(ServiceRecord.user_id == asha)).scalars().all())[
            "total_minutes"]


# Covers: REQ-PAS-002 REQ-PRV-001
def test_ngo_b_cannot_revoke_an_ngo_a_certificate(world):
    users, ag = world
    rid = _asha_records(users["asha"], ag["malnad-learning"])[0]
    with session_scope(agency_id=ag["tunga-digital"]) as s, pytest.raises(SharingError) as e:
        sharing.revoke_certificate(s, rid, "Farah", "Not ours to withdraw")
    assert e.value.status == 404
    with session_scope(bypass_rls=True) as s:
        assert s.get(ServiceRecord, rid).status == "verified"


# Covers: REQ-PAS-002 REQ-PAS-001
def test_revoking_removes_the_hours_everywhere_and_tells_the_volunteer_why(world):
    users, ag = world
    asha, a = users["asha"], ag["malnad-learning"]
    rid = _asha_records(asha, a)[0]
    before = _total(asha)
    with session_scope(agency_id=a) as s:
        minutes = s.get(ServiceRecord, rid).verified_minutes
        sharing.revoke_certificate(s, rid, "Lakshmi", "Recorded for the wrong day")
    with session_scope(agency_id=a) as s, pytest.raises(SharingError) as e:
        sharing.revoke_certificate(s, rid, "Lakshmi", "Again please")
    assert e.value.status == 409
    assert _total(asha) == before - minutes
    broker.route_pending()
    with session_scope(user_id=asha) as s:
        cert = sharing.certificate(s, s.get(User, asha), rid)
        assert cert["status"] == "revoked" and cert["revoked_reason"] == "Recorded for the wrong day"
        assert s.execute(select(Notification).where(Notification.user_id == asha,
                                                    Notification.title.like("Certificate withdrawn%"))).first()
    with session_scope(agency_id=a) as s:
        listed = {c["id"]: c for c in sharing.agency_records(s)}
        assert listed[str(rid)]["status"] == "revoked" and listed[str(rid)]["revoked_by"] == "Lakshmi"


# Covers: REQ-PAS-003 REQ-PRV-001
def test_a_link_for_one_ngo_shows_only_that_ngo_then_shows_revoked(world):
    users, ag = world
    asha, a = users["asha"], ag["malnad-learning"]
    with session_scope(user_id=asha) as s:
        made = sharing.create_link(s, s.get(User, asha), "For my college", [a], 30, BASE)
    token = made["link"].rsplit("/", 1)[1]
    assert made["qr_svg"].startswith("<svg") and made["status"] == "active"
    assert 'xmlns="http://www.w3.org/2000/svg"' in made["qr_svg"]  # needed to show it as an <img>
    with session_scope(bypass_rls=True) as s:
        row = s.get(ShareLink, made["id"])
        assert token not in row.token_hash and len(row.token_hash) == 64
        stored = s.execute(text("select string_agg(t::text, ' ') from share_links t")).scalar()
        assert token not in stored
        view = sharing.open_link(s, token)
    assert view["status"] == "active" and view["organizations"] == ["Malnad Learning Trust (fictional)"]
    assert view["total_minutes"] == sum(r["minutes"] for r in view["records"]) > 0
    assert "@" not in str(view) and "phone" not in str(view)
    with session_scope(user_id=asha) as s:
        assert sharing.revoke_link(s, s.get(User, asha), row.id)["status"] == "revoked"
    with session_scope(bypass_rls=True) as s:
        assert sharing.open_link(s, token) == {"status": "revoked"}
        assert s.get(ShareLink, made["id"]).views == 1


# Covers: REQ-PAS-003
def test_links_expire_and_only_issuing_ngos_can_be_chosen(world):
    users, ag = world
    asha = users["asha"]
    with session_scope(user_id=asha) as s, pytest.raises(SharingError):
        sharing.create_link(s, s.get(User, asha), "", [ag["tunga-digital"]], 7, BASE)  # Tunga issued her nothing
    with session_scope(user_id=asha) as s:
        token = sharing.create_link(s, s.get(User, asha), "", [], 7, BASE)["link"].rsplit("/", 1)[1]
    with session_scope(bypass_rls=True) as s:
        assert sharing.open_link(s, token)["status"] == "active"
        advance(s, 8 * 24 * 3600)
    try:
        with session_scope(bypass_rls=True) as s:
            assert sharing.open_link(s, token) == {"status": "expired"}
    finally:
        with session_scope(bypass_rls=True) as s:
            advance(s, -8 * 24 * 3600)


# Covers: REQ-PAS-003 REQ-PRV-001
def test_share_links_are_private_to_their_owner(world):
    users, _ = world
    with session_scope(user_id=users["meena"]) as s:
        assert s.execute(select(ShareLink)).scalars().all() == []
        assert sharing.list_links(s, s.get(User, users["meena"]))["links"] == []
    with session_scope(user_id=users["asha"]) as s:
        assert len(sharing.list_links(s, s.get(User, users["asha"]))["links"]) >= 2


# Covers: REQ-PAS-003 REQ-PRV-007
def test_the_data_export_lists_share_links_without_their_token(world):
    import json

    users, _ = world
    asha = users["asha"]
    with session_scope(user_id=asha) as s:
        out = datarights.export(s, s.get(User, asha))
    json.dumps(out)  # serialisable, including the list of NGO ids on a link
    assert out["share_links"] and all("token_hash" not in x for x in out["share_links"])


# Covers: REQ-PAS-003 REQ-PRV-007
def test_asking_to_delete_the_account_switches_every_link_off(world):
    users, _ = world
    asha = users["asha"]
    with session_scope(user_id=asha) as s:
        token = sharing.create_link(s, s.get(User, asha), "", [], 90, BASE)["link"].rsplit("/", 1)[1]
        datarights.request_deletion(s, s.get(User, asha))
    with session_scope(bypass_rls=True) as s:
        assert sharing.open_link(s, token) == {"status": "revoked"}
        assert all(x.revoked_at for x in s.execute(select(ShareLink).where(ShareLink.user_id == asha)).scalars())
    with session_scope(user_id=asha) as s:
        datarights.cancel_deletion(s, s.get(User, asha))
