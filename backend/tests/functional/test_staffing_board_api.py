"""Functional: the staffing board for a shift over HTTP (REQ-NGO-008)."""

from ..helpers import ids
from .test_api import H, client_for, staff
from .test_scenario_d import apply_and_offer

SUNDAY = "Sunday story reading for children"


def stages(b):
    return {x["stage"]: x["count"] for x in b["stages"]}


# Covers: REQ-NGO-008
def test_the_seeded_sunday_shift_shows_every_stage_and_the_coordinator():
    _, ag, shifts = ids()
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    b = lakshmi.get(f"/api/agency/shifts/{shifts[SUNDAY][0]}/board", headers=H).json()
    assert stages(b) == {"applied": 1, "invited": 1, "waitlist": 1, "confirmed": 1, "checked_in": 0, "verified": 0}
    assert b["capacity"] == 4 and b["open_seats"] == 3
    assert "Lakshmi Hegde" in b["coordinators"]
    by = {p["name"]: p["stage"] for p in b["people"]}
    assert by["Meena"] == "confirmed" and by["Ravi"] == "invited" and by["Arjun"] == "applied"
    codes = [s["code"] for s in b["next_steps"]]
    assert codes[:2] == ["offer_applicants", "offer_waitlist"]
    # the suggested step works: offering the applicant moves them to invited
    target = b["next_steps"][0]["targets"][0]
    assert lakshmi.post(f"/api/agency/applications/{target}/offer", headers=H).status_code == 200
    after = lakshmi.get(f"/api/agency/shifts/{shifts[SUNDAY][0]}/board", headers=H).json()
    assert stages(after)["applied"] == 0 and stages(after)["invited"] == 2


# Covers: REQ-NGO-008 REQ-SCH-003 REQ-PRV-001
def test_a_clash_at_another_ngo_shows_only_as_invited_and_other_ngos_get_404():
    _, ag, shifts = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    asha = client_for("asha@seva.demo")
    lakshmi, farah = staff("lakshmi@seva.demo", a), staff("farah@seva.demo", b)
    assert asha.post(f"/api/organizations/{b}/join", json={}, headers=H).status_code == 200
    o1 = apply_and_offer(asha, lakshmi, shifts["Saturday maths tutoring"][0])
    assert asha.post(f"/api/me/offers/{o1}/accept", json={}, headers=H).status_code == 200
    workshop = shifts["Computer basics workshop"][0]
    o2 = apply_and_offer(asha, farah, workshop)
    assert asha.post(f"/api/me/offers/{o2}/accept", json={}, headers=H).status_code == 409  # the private clash
    board = farah.get(f"/api/agency/shifts/{workshop}/board", headers=H).json()
    assert {p["name"]: p["stage"] for p in board["people"]}["Asha"] == "invited"
    text = str(board).lower()
    assert "malnad" not in text and "clash" not in text and "maths" not in text
    assert farah.get(f"/api/agency/shifts/{shifts['Saturday maths tutoring'][0]}/board", headers=H).status_code == 404
