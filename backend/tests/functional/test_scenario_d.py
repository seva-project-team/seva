"""Functional: demo scenario D over HTTP (REQ-QA-003, M1 part): one volunteer account, two NGOs, a private
conflict, verified hours that add up across NGOs, strict isolation, and leaving one NGO.

Share links and certificates are M2 (REQ-PAS-001) and get their own test when built.
"""

from app.clock import advance
from app.db import session_scope

from ..helpers import ids
from .test_api import H, client_for, staff


def apply_and_offer(volunteer, ngo, shift):
    r = volunteer.post(f"/api/shifts/{shift}/apply", json={}, headers=H)
    assert r.status_code == 200, r.text
    ngo.post(f"/api/agency/applications/{r.json()['application_id']}/offer", headers=H).raise_for_status()
    return next(a for a in volunteer.get("/api/me/applications").json() if a["shift_id"] == str(shift))["offer"]["id"]


# Covers: REQ-QA-003 REQ-IDN-001 REQ-PRV-001 REQ-PAS-004
def test_scenario_d_one_account_two_ngos_private_conflict_and_isolation():
    _, ag, shifts = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    asha = client_for("asha@seva.demo")  # Asha plays Priya: an independent volunteer account
    lakshmi, farah = staff("lakshmi@seva.demo", a), staff("farah@seva.demo", b)
    assert asha.post(f"/api/organizations/{b}/join", json={}, headers=H).json()["status"] == "active"
    # the seed gives Asha past verified service; this scenario adds to it
    base = asha.get("/api/me/passport").json()["total_minutes"]
    a_base, b_base = (c.get("/api/agency/hours").json()["total_minutes"] for c in (lakshmi, farah))

    # 1. a clash with NGO A is caught; NGO B learns nothing about A
    o1 = apply_and_offer(asha, lakshmi, shifts["Saturday maths tutoring"][0])
    assert asha.post(f"/api/me/offers/{o1}/accept", json={}, headers=H).status_code == 200
    o2 = apply_and_offer(asha, farah, shifts["Computer basics workshop"][0])
    clash = asha.post(f"/api/me/offers/{o2}/accept", json={}, headers=H)
    assert clash.status_code == 409 and "Malnad" in clash.json()["private"]["overlaps"][0]["organization"]
    asha.post(f"/api/me/offers/{o2}/decline", headers=H).raise_for_status()
    assert "Malnad" not in str(farah.get(f"/api/agency/shifts/{shifts['Computer basics workshop'][0]}").json())
    o3 = apply_and_offer(asha, farah, shifts["Computer basics workshop"][1])
    assert asha.post(f"/api/me/offers/{o3}/accept", json={}, headers=H).status_code == 200

    # 2. both NGOs verify attendance after the day: 4 hours for her, 2 for each NGO
    with session_scope(bypass_rls=True) as s:
        advance(s, 8 * 24 * 3600)
    # a week later: everyone signs in again (sessions last 12 hours)
    asha, lakshmi, farah = client_for("asha@seva.demo"), staff("lakshmi@seva.demo", a), staff("farah@seva.demo", b)
    for ngo, sid in ((lakshmi, shifts["Saturday maths tutoring"][0]), (farah, shifts["Computer basics workshop"][1])):
        for p in ngo.get(f"/api/agency/shifts/{sid}").json()["people"]:
            if p["commitment_status"] == "confirmed" and "Asha" in p["name"]:
                ngo.post(f"/api/agency/commitments/{p['commitment_id']}/attendance", json={"present": True},
                         headers=H).raise_for_status()
    assert asha.get("/api/me/passport").json()["total_minutes"] == base + 240
    assert lakshmi.get("/api/agency/hours").json()["total_minutes"] == a_base + 120
    assert farah.get("/api/agency/hours").json()["total_minutes"] == b_base + 120

    # 3. NGO A cannot read her calendar, her B membership, B's shifts or B's AI configuration
    a_view = str(lakshmi.get("/api/agency/members").json()) + str(
        lakshmi.get(f"/api/agency/shifts/{shifts['Saturday maths tutoring'][0]}").json())
    assert "Tunga" not in a_view and "Computer basics" not in a_view
    assert lakshmi.get(f"/api/agency/shifts/{shifts['Computer basics workshop'][1]}").status_code == 404
    b_accounts = {x["id"] for x in farah.get("/api/agency/settings/ai/accounts").json()}
    assert not b_accounts & {x["id"] for x in lakshmi.get("/api/agency/settings/ai/accounts").json()}
    assert "Computer basics" not in str(lakshmi.get("/api/me/calendar").json())  # staff see only their own

    # 4. she leaves A: B and her verified history stay
    assert asha.post(f"/api/organizations/{a}/leave", headers=H).status_code == 200
    mems = {m["agency_id"]: m["status"] for m in asha.get("/api/me").json()["memberships"]}
    assert mems[str(a)] == "left" and mems[str(b)] == "active"
    assert asha.get("/api/me/passport").json()["total_minutes"] == base + 240


# Covers: REQ-QA-001 REQ-IDN-008
def test_role_revoked_during_work_takes_effect_on_the_next_request():
    from sqlalchemy import select

    from app.models import Membership

    users, ag, _ = ids()
    b = ag["tunga-digital"]
    ravi = staff("ravi@seva.demo", b)
    assert ravi.get("/api/agency/members").status_code == 200
    with session_scope(bypass_rls=True) as s:  # Farah removes his coordinator role while he is signed in
        m = s.execute(select(Membership).where(Membership.user_id == users["ravi"],
                                               Membership.agency_id == b)).scalar_one()
        m.roles = ["volunteer"]
    assert ravi.get("/api/agency/members").status_code == 403
    assert ravi.get("/api/agency/decisions").status_code == 403
