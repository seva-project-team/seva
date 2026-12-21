"""Functional: the NGO network through HTTP, as NGO admins and a coordinator use it (REQ-NGO-009)."""

from ..helpers import ids
from .test_api import H, staff


# Covers: REQ-NGO-009
def test_admins_connect_cohost_and_disconnect_while_coordinators_only_read():
    _, ag, _ = ids()
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    o = lakshmi.get("/api/agency/network").json()
    seeded = next(c for c in o["connections"] if c["partner"]["name"].startswith("Sahyadri"))
    assert seeded["status"] == "pending" and seeded["direction"] == "incoming" and "work with" in seeded["message"]
    tunga = next(d for d in o["directory"] if d["name"].startswith("Tunga"))
    bad = lakshmi.post("/api/agency/network/requests", headers=H, json={"agency_id": tunga["id"],
                                                                        "message": "Call me on 98450 12345"})
    assert bad.status_code == 422  # contact details never go in a request
    r = lakshmi.post("/api/agency/network/requests", headers=H, json={"agency_id": tunga["id"]})
    assert r.status_code == 200
    again = lakshmi.post("/api/agency/network/requests", headers=H, json={"agency_id": tunga["id"]})
    assert again.status_code == 409
    ravi = staff("ravi@seva.demo", ag["tunga-digital"])  # coordinator at Tunga
    incoming = next(c for c in ravi.get("/api/agency/network").json()["connections"]
                    if c["partner"]["name"].startswith("Malnad"))
    assert ravi.post(f"/api/agency/network/{incoming['id']}/decide", headers=H,
                     json={"choice": "accept"}).status_code == 403
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    done = farah.post(f"/api/agency/network/{incoming['id']}/decide", headers=H, json={"choice": "accept"}).json()
    partner = next(c for c in done["connections"] if c["id"] == incoming["id"])
    assert partner["status"] == "connected"
    assert {a["title"] for a in partner["activities"]} >= {"Saturday maths tutoring"}
    mine = lakshmi.get("/api/agency/network").json()["my_activities"][0]
    assert lakshmi.post("/api/agency/network/cohosts", headers=H, json={
        "connection_id": incoming["id"], "opportunity_id": mine["id"]}).status_code == 200
    invite = next(c for c in farah.get("/api/agency/network").json()["cohosts"] if c["role"] == "partner")
    assert farah.post(f"/api/agency/network/cohosts/{invite['id']}/decide", headers=H,
                      json={"choice": "accept"}).json()["cohosts"][0]["status"] == "accepted"
    assert lakshmi.get(f"/api/public/opportunities/{mine['id']}", headers=H).json()["cohosts"] == [
        "Tunga Digital Seva Foundation (fictional)"]
    ended = lakshmi.post(f"/api/agency/network/{incoming['id']}/decide", headers=H, json={"choice": "end"}).json()
    assert next(c for c in ended["connections"] if c["id"] == incoming["id"])["status"] == "ended"
    assert all(c["status"] != "accepted" for c in farah.get("/api/agency/network").json()["cohosts"])
