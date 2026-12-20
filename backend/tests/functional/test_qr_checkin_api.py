"""Functional: QR check-in over HTTP, then the coordinator verifies as before (REQ-PAS-004, issue #46)."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.clock import advance
from app.db import session_scope
from app.main import app
from app.models import Commitment, ServiceRecord

from ..helpers import ids
from ..integration.test_qr_checkin import _place, _shift
from .test_api import H, client_for, staff


# Covers: REQ-PAS-004
def test_scan_then_coordinator_verifies_and_only_then_hours_count():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    sid = _shift(a, users["lakshmi"], "QR API: library help")  # starts in 10 minutes: check-in is open
    _place(a, users["lakshmi"], users["divya"], sid)
    lakshmi = staff("lakshmi@seva.demo", a)
    made = lakshmi.post(f"/api/agency/shifts/{sid}/checkin-code", headers=H, json={}).json()
    token = made["link"].rsplit("/", 1)[1]
    assert made["refresh_after_seconds"] > 0 and made["proximity"] is False

    assert TestClient(app).post(f"/api/check-in/{token}", headers=H, json={}).status_code == 401  # signed out
    divya = client_for("divya@seva.demo")
    r = divya.post(f"/api/check-in/{token}", headers=H, json={"lat": 13.93, "lng": 75.57})
    assert r.status_code == 200 and r.json()["status"] == "checked_in" and r.json()["near_venue"] is None
    assert divya.post(f"/api/check-in/{token}", headers=H, json={}).json()["status"] == "already"
    assert client_for("asha@seva.demo").post(f"/api/check-in/{token}", headers=H, json={}).status_code == 403
    assert divya.post("/api/check-in/short", headers=H, json={}).status_code == 404

    person = next(p for p in lakshmi.get(f"/api/agency/shifts/{sid}").json()["people"] if p["commitment_id"])
    assert person["checkin"]["method"] == "qr" and person["attendance"] is None
    with session_scope(bypass_rls=True) as s:
        assert s.execute(select(ServiceRecord).where(ServiceRecord.title == "QR API: library help")).first() is None
        cid = s.execute(select(Commitment.id).where(Commitment.shift_id == sid)).scalar_one()
    with session_scope(bypass_rls=True) as s:
        advance(s, 15 * 60)  # attendance can be verified once the activity has started
    try:
        ok = lakshmi.post(f"/api/agency/commitments/{cid}/attendance", headers=H,
                          json={"present": True, "minutes": 60})
        assert ok.status_code == 200, ok.text
    finally:
        with session_scope(bypass_rls=True) as s:
            advance(s, -15 * 60)
    with session_scope(bypass_rls=True) as s:
        assert s.execute(select(ServiceRecord.verified_minutes).where(
            ServiceRecord.title == "QR API: library help")).scalar_one() == 60


# Covers: REQ-PAS-004 REQ-PRV-001
def test_another_ngo_cannot_make_a_code_for_this_shift():
    users, ag, _ = ids()
    sid = _shift(ag["malnad-learning"], users["lakshmi"], "QR API: other NGO check")
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    assert farah.post(f"/api/agency/shifts/{sid}/checkin-code", headers=H, json={}).status_code == 404
