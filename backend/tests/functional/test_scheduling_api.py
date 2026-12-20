"""Functional: the roster and overview show a shift's calendar booking, confirmed only with evidence."""

from app import worker

from ..helpers import ids
from .test_api import H, staff


# Covers: REQ-AGT-011
def test_roster_shows_booking_state_and_evidence():
    _, ag, _ = ids()
    lak = staff("lakshmi@seva.demo", ag["malnad-learning"])
    shift_id = lak.get("/api/agency/overview").json()["upcoming"][0]["shift_id"]
    before = lak.get(f"/api/agency/shifts/{shift_id}").json()["shift"]["booking"]
    assert before["state"] in ("not_booked", "proposed", "confirmed")
    assert "provider_ref" not in before or before["state"] == "confirmed"
    lak.post(f"/api/agency/shifts/{shift_id}/agent", headers=H).raise_for_status()
    worker.drain()
    after = lak.get(f"/api/agency/shifts/{shift_id}").json()["shift"]["booking"]
    assert after["state"] == "confirmed" and after["provider_ref"] and after["verified_by"]
    row = next(u for u in lak.get("/api/agency/overview").json()["upcoming"] if u["shift_id"] == shift_id)
    assert row["booking"] == "confirmed"
    # the other NGO cannot read this shift at all
    far = staff("farah@seva.demo", ag["tunga-digital"])
    assert far.get(f"/api/agency/shifts/{shift_id}").status_code == 404
