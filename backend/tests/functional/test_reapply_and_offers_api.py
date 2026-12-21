"""Functional: a volunteer withdraws and applies again for the same shift (issue #59), and answers an offer that
waits as "open" (issue #58), over HTTP."""

from ..helpers import ids
from .test_api import H, client_for, staff


def _discover(c, shift_id):
    return next(r for r in c.get("/api/me/discover").json() if r["shift_id"] == str(shift_id))


# Covers: REQ-SCH-001 REQ-MKT-002
def test_withdraw_then_apply_again_keeps_history_and_one_active_application():
    _, ag, shifts = ids()
    shift = shifts["Smartphone help desk"][0]
    nikhil = client_for("nikhil@seva.demo")
    first = nikhil.post(f"/api/shifts/{shift}/apply", headers=H, json={}).json()["application_id"]
    assert _discover(nikhil, shift)["my_status"] == "submitted"
    assert nikhil.post(f"/api/shifts/{shift}/apply", headers=H, json={}).status_code == 409  # one active only

    nikhil.post(f"/api/me/applications/{first}/withdraw", headers=H).raise_for_status()
    assert _discover(nikhil, shift)["my_status"] == "withdrawn"  # Discover offers Apply again for this status

    second = nikhil.post(f"/api/shifts/{shift}/apply", headers=H, json={})
    assert second.status_code == 200, second.text
    assert _discover(nikhil, shift)["my_status"] == "submitted"  # the new application wins over the old one
    mine = [a for a in nikhil.get("/api/me/applications").json() if a["shift_id"] == str(shift)]
    assert sorted(a["status"] for a in mine) == ["submitted", "withdrawn"]  # the withdrawn one stays in history
    assert nikhil.post(f"/api/shifts/{shift}/apply", headers=H, json={}).status_code == 409


# Covers: REQ-SCH-001 REQ-SCH-002
def test_an_open_offer_can_be_accepted_from_my_applications():
    _, ag, shifts = ids()
    shift = shifts["Smartphone help desk"][0]
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    kiran = client_for("kiran@seva.demo")
    app_id = kiran.post(f"/api/shifts/{shift}/apply", headers=H, json={}).json()["application_id"]
    farah.post(f"/api/agency/applications/{app_id}/offer", headers=H).raise_for_status()
    mine = next(a for a in kiran.get("/api/me/applications").json() if a["id"] == app_id)
    assert mine["status"] == "offered" and mine["offer"]["status"] == "open"  # what the page shows buttons for
    r = kiran.post(f"/api/me/offers/{mine['offer']['id']}/accept", headers=H, json={})
    assert r.status_code == 200, r.text
    mine = next(a for a in kiran.get("/api/me/applications").json() if a["id"] == app_id)
    assert mine["offer"]["status"] == "consumed"
