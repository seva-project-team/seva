"""Functional: several accounts per provider, routing, owner, capabilities and disconnect effects."""

from ..helpers import ids
from .test_api import H, staff


def email_card(c):
    return next(x for x in c.get("/api/agency/settings/connectors").json() if x["manifest"]["id"] == "sim-mail")


# Covers: REQ-CON-002
def test_second_mail_account_routing_and_disconnect_effect():
    _, ag, _ = ids()
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    r = farah.post("/api/agency/settings/connectors", headers=H, json={
        "connector_id": "sim-mail", "config": {"label": "Coordinators (fictional)"}, "secret": "sim-key-2"})
    assert r.status_code == 200, r.text
    new_id = r.json()["id"]
    card = email_card(farah)
    assert {o["route"] for o in card["routes"]} >= {"communications.send_message", "manager.send_message"}
    new = next(a for a in card["accounts"] if a["id"] == new_id)
    main = next(a for a in card["accounts"] if a["id"] != new_id)
    assert new["is_default"] is False and main["is_default"] is True  # adding never steals the default
    assert new["owner"] and "send_message" in [c["id"] for c in new["capabilities"]]
    assert new["grant_expires_at"] is None

    ok = farah.post(f"/api/agency/settings/connectors/{new_id}", headers=H,
                    json={"action": "route", "routes": ["manager.send_message"]})
    assert ok.status_code == 200 and ok.json()["routes"] == ["manager.send_message"]
    card = email_card(farah)
    new = next(a for a in card["accounts"] if a["id"] == new_id)
    eff = new["disconnect_effect"]["routes"]
    assert eff == [{"route": "manager.send_message", "purpose": "Notes to coordinators", "falls_back_to": main["id"],
                    "falls_back_to_label": main["label"]}]
    # moving a route takes it away from the other account (one account per route)
    farah.post(f"/api/agency/settings/connectors/{main['id']}", headers=H,
               json={"action": "route", "routes": ["manager.send_message"]}).raise_for_status()
    assert next(a for a in email_card(farah)["accounts"] if a["id"] == new_id)["routes"] == []

    assert farah.post(f"/api/agency/settings/connectors/{new_id}", headers=H,
                      json={"action": "route", "routes": ["scheduling.create_event"]}).status_code == 400
    farah.post(f"/api/agency/settings/connectors/{new_id}", headers=H, json={"action": "disable"}).raise_for_status()
    assert farah.post(f"/api/agency/settings/connectors/{new_id}", headers=H,
                      json={"action": "route", "routes": ["manager.send_message"]}).status_code == 409


# Covers: REQ-CON-002
def test_only_admins_route_and_other_ngos_cannot_touch_accounts():
    _, ag, _ = ids()
    ravi = staff("ravi@seva.demo", ag["tunga-digital"])  # coordinator, not admin
    acc = email_card(ravi)["accounts"][0]["id"]
    assert ravi.post(f"/api/agency/settings/connectors/{acc}", headers=H,
                     json={"action": "route", "routes": []}).status_code == 403
    lak = staff("lakshmi@seva.demo", ag["malnad-learning"])
    assert lak.post(f"/api/agency/settings/connectors/{acc}", headers=H,
                    json={"action": "route", "routes": []}).status_code == 404
