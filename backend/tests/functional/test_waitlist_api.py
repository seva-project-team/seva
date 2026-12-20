"""Functional: a volunteer joins a waitlist over HTTP and gets the seat when someone cancels."""

from ..helpers import ids
from .test_api import H, client_for, staff


# Covers: REQ-MKT-006 REQ-SCH-007
def test_waitlist_then_offer_after_cancellation_over_http():
    users, ag, shifts = ids()
    b = ag["tunga-digital"]
    farah = staff("farah@seva.demo", b)
    late = shifts["Computer basics workshop"][1]  # capacity 4
    people = ["divya", "kiran", "sana", "tejas"]
    clients = {p: client_for(f"{p}@seva.demo") for p in people}
    commitments = {}
    for p in people:  # fill all four seats
        app_id = clients[p].post(f"/api/shifts/{late}/apply", headers=H, json={}).json()["application_id"]
        farah.post(f"/api/agency/applications/{app_id}/offer", headers=H).raise_for_status()
        offer = next(a for a in clients[p].get("/api/me/applications").json() if a["shift_id"] == str(late))["offer"]
        commitments[p] = clients[p].post(f"/api/me/offers/{offer['id']}/accept", headers=H, json={}).json()
    nikhil = client_for("nikhil@seva.demo")
    r = nikhil.post(f"/api/shifts/{late}/apply", headers=H, json={})
    assert r.status_code == 200 and r.json()["status"] == "waitlisted"

    clients["sana"].post(f"/api/me/commitments/{commitments['sana']['commitment_id']}/cancel",
                         headers=H).raise_for_status()
    mine = next(a for a in nikhil.get("/api/me/applications").json() if a["shift_id"] == str(late))
    assert mine["status"] == "offered" and mine["offer"]["status"] == "open"
    roster = farah.get(f"/api/agency/shifts/{late}").json()
    assert sum(1 for p in roster["people"] if p["commitment_status"] == "confirmed") == 3
