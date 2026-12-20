"""Functional: staff see the dead-letter queue; only admins replay or discard (REQ-REL-002)."""

from sqlalchemy import select

from app.db import session_scope
from app.models import Outbox

from ..helpers import ids
from ..integration.test_dead_letter import force_dead, queue
from .test_api import H, staff


# Covers: REQ-REL-002
def test_admin_replays_and_discards_from_the_queue_and_coordinators_only_look():
    users, ag, _ = ids()
    t = ag["tunga-digital"]
    queue(t, users["asha"], "dl:api:1")
    queue(t, users["asha"], "dl:api:2")
    one, two = force_dead(t, "dl:api:1"), force_dead(t, "dl:api:2")

    ravi = staff("ravi@seva.demo", t)  # coordinator: sees the queue, cannot act on it
    listed = {i["id"]: i for i in ravi.get("/api/agency/dead-letter", headers=H).json()}
    assert str(one) in listed and listed[str(one)]["kind"] == "outbox"
    assert ravi.post(f"/api/agency/dead-letter/outbox/{one}/replay", headers=H).status_code == 403
    assert ravi.get("/api/agency/overview", headers=H).json()["needs_input"]["dead_letter"] >= 2

    admin = staff("farah@seva.demo", t)
    assert admin.post(f"/api/agency/dead-letter/outbox/{one}/replay", headers=H).json()["replays"] == 1
    r = admin.post(f"/api/agency/dead-letter/outbox/{two}/discard", json={"reason": "duplicate"}, headers=H)
    assert r.json()["status"] == "cancelled"
    again = admin.post(f"/api/agency/dead-letter/outbox/{two}/discard", json={}, headers=H)
    assert again.status_code == 409 and "not waiting" in again.json()["detail"]
    assert admin.post(f"/api/agency/dead-letter/bogus/{two}/replay", headers=H).status_code == 409
    with session_scope(agency_id=t) as s:
        assert s.execute(select(Outbox.status).where(Outbox.id == one)).scalar() == "uncertain"
    ids_now = {i["id"] for i in admin.get("/api/agency/dead-letter", headers=H).json()}
    assert str(one) not in ids_now and str(two) not in ids_now
