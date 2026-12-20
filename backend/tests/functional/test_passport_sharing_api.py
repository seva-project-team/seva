"""Functional: certificates and share links over HTTP (ADR-018)."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import session_scope
from app.main import app
from app.models import ServiceRecord

from ..helpers import ids
from .test_api import H, client_for, staff


def _a_record(user, agency):
    with session_scope(bypass_rls=True) as s:
        return str(s.execute(select(ServiceRecord.id).where(ServiceRecord.user_id == user,
                                                            ServiceRecord.agency_id == agency,
                                                            ServiceRecord.status == "verified")).scalars().first())


# Covers: REQ-PAS-002
def test_certificate_print_view_and_who_may_withdraw_it():
    users, ag, _ = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    rid = _a_record(users["asha"], a)
    asha = client_for("asha@seva.demo")
    cert = asha.get(f"/api/me/passport/records/{rid}/certificate").json()
    assert cert["certificate"].startswith("SEVA-") and cert["organization"].startswith("Malnad")
    assert cert["status"] == "verified" and cert["minutes"] > 0 and "email" not in cert
    assert not cert["verified_by"].startswith("user:")  # the coordinator's name, never an internal id
    assert client_for("meena@seva.demo").get(f"/api/me/passport/records/{rid}/certificate").status_code == 404
    farah = staff("farah@seva.demo", b)
    assert farah.post(f"/api/agency/certificates/{rid}/revoke", headers=H,
                      json={"reason": "Not ours"}).status_code == 404  # another NGO's certificate
    lakshmi = staff("lakshmi@seva.demo", a)
    listed = lakshmi.get("/api/agency/certificates").json()["certificates"]
    assert rid in {c["id"] for c in listed} and "Sahyadri" not in str(listed)
    assert lakshmi.post(f"/api/agency/certificates/{rid}/revoke", headers=H,
                        json={"reason": "no"}).status_code == 400  # a reason the volunteer can understand
    r = lakshmi.post(f"/api/agency/certificates/{rid}/revoke", headers=H, json={"reason": "Entered twice"})
    assert r.status_code == 200 and r.json()["status"] == "revoked"
    rec = next(x for x in asha.get("/api/me/passport").json()["records"] if x["id"] == rid)
    assert rec["status"] == "revoked" and rec["revoked_reason"] == "Entered twice"


# Covers: REQ-PAS-002
def test_a_coordinator_who_is_not_an_admin_cannot_withdraw():
    users, ag, _ = ids()
    b = ag["tunga-digital"]
    ravi = staff("ravi@seva.demo", b)
    assert ravi.get("/api/agency/certificates").status_code == 200
    assert ravi.post("/api/agency/certificates/00000000-0000-0000-0000-000000000000/revoke", headers=H,
                     json={"reason": "Trying"}).status_code == 403


# Covers: REQ-PAS-003
def test_share_link_round_trip_signed_out():
    users, ag, _ = ids()
    asha = client_for("asha@seva.demo")
    orgs = asha.get("/api/me/share-links").json()["organizations"]
    sahyadri = next(o for o in orgs if o["name"].startswith("Sahyadri"))
    made = asha.post("/api/me/share-links", headers=H,
                     json={"label": "Internship", "organizations": [sahyadri["id"]], "days": 7})
    assert made.status_code == 200, made.text
    link = made.json()["link"]
    assert made.json()["qr_svg"].startswith("<svg")
    assert asha.post("/api/me/share-links", headers=H, json={"days": 2}).status_code == 400
    listed = asha.get("/api/me/share-links").json()["links"]
    assert listed[0]["label"] == "Internship" and "link" not in listed[0] and "token" not in str(listed)
    anyone = TestClient(app)  # signed out
    view = anyone.get(f"/api{link.replace('/verify/', '/share/')}").json()
    assert view["status"] == "active" and view["organizations"] == [sahyadri["name"]]
    assert "Malnad" not in str(view) and "@" not in str(view)
    assert anyone.get("/api/share/not-a-real-token-at-all").status_code == 404
    assert asha.post(f"/api/me/share-links/{listed[0]['id']}/revoke", headers=H).json()["status"] == "revoked"
    assert anyone.get(f"/api{link.replace('/verify/', '/share/')}").json() == {"status": "revoked"}
    meena = client_for("meena@seva.demo")
    assert meena.post(f"/api/me/share-links/{listed[0]['id']}/revoke", headers=H).status_code == 404
