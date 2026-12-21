"""Functional: social share cards through the HTTP API (REQ-INS-004, REQ-INS-003)."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_scope
from app.main import app
from app.models import Opportunity

from ..helpers import ids
from .test_api import H, client_for, staff


def _oid(title):
    with session_scope(bypass_rls=True) as s:
        return s.execute(select(Opportunity.id).where(Opportunity.title == title)).scalar_one()


# Covers: REQ-INS-004
def test_anyone_can_open_a_shared_activity_without_signing_in():
    anon = TestClient(app)
    r = anon.get(f"/api/public/opportunities/{_oid('Saturday maths tutoring')}", headers=H)
    assert r.status_code == 200
    card = r.json()
    assert card["title"] == "Saturday maths tutoring" and card["area"] == "Shivamogga"
    assert not {"venue_private", "meeting_url_private", "agency_id"} & set(card)
    assert anon.get("/api/public/opportunities/00000000-0000-0000-0000-000000000000", headers=H).status_code == 404


# Covers: REQ-INS-004, REQ-INS-003
def test_impact_card_is_staff_only_and_hides_small_counts():
    _, ag, _ = ids()
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    card = lakshmi.get("/api/agency/share-card").json()
    assert card["kind"] == "impact" and card["organization"].startswith("Malnad")
    v = card["volunteers"]
    assert (v["count"] is None and v["fewer_than"] == 10) or v["count"] >= 10
    assert lakshmi.get("/api/agency/share-card?month=2026-13").status_code == 422
    assert client_for("nikhil@seva.demo").get("/api/agency/share-card").status_code in (401, 403, 409)
