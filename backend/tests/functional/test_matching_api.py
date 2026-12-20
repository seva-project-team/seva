"""Functional: suggested people for a shift, with explanations, privacy and reproducible order
(REQ-MKT-003, issue #35)."""

from app.engine import broker

from ..helpers import ids
from .test_api import H, client_for, staff
from .test_scenario_d import apply_and_offer


# Covers: REQ-MKT-003 REQ-PRV-001
def test_coordinator_sees_ranked_suggestions_with_reasons_and_anonymous_marketplace_people():
    _, ag, shifts = ids()
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    r = lakshmi.get(f"/api/agency/shifts/{shifts['Saturday maths tutoring'][0]}/matches", headers=H).json()
    assert r["weights_version"] == "match-v1" and r["seats_open"] == 3
    names = [m["name"] for m in r["matches"]]
    assert {"Asha", "Ravi", "Meena"} <= set(names)
    members = [m for m in r["matches"] if m["member"]]
    market = [m for m in r["matches"] if not m["member"]]
    assert r["matches"][: len(members)] == members  # the NGO's own volunteers first
    assert market and all(m["name"].startswith("Marketplace volunteer") and m["key"].startswith("market-")
                          for m in market)
    for m in r["matches"]:
        assert m["reason"] and m["factors"] and abs(m["score"] - sum(f["points"] for f in m["factors"])) < 0.01
        assert "has maths" in m["reason"]


# Covers: REQ-MKT-003 REQ-SCH-003
def test_a_volunteer_busy_at_another_ngo_is_left_out_without_any_trace_of_why():
    _, ag, shifts = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    asha = client_for("asha@seva.demo")
    lakshmi, farah = staff("lakshmi@seva.demo", a), staff("farah@seva.demo", b)
    workshop = shifts["Computer basics workshop"][0]  # 10-12, overlaps A's 9-11 maths shift
    before = farah.get(f"/api/agency/shifts/{workshop}/matches", headers=H).json()
    assert any("computers" in m["reason"] for m in before["matches"])
    o = apply_and_offer(asha, lakshmi, shifts["Saturday maths tutoring"][0])
    assert asha.post(f"/api/me/offers/{o}/accept", json={}, headers=H).status_code == 200
    cands, left_out = broker.match_with_audit(workshop, include_marketplace=True)
    asha_id = client_for("asha@seva.demo").get("/api/me").json()["user"]["id"]
    assert all(str(c.user_id) != asha_id for c in cands) and left_out.get("busy", 0) >= 1
    after = str(farah.get(f"/api/agency/shifts/{workshop}/matches", headers=H).json())
    assert "Malnad" not in after and "busy" not in after.lower() and "maths tutoring" not in after.lower()


# Covers: REQ-MKT-003 REQ-PRV-001
def test_another_ngos_shift_is_not_found_and_results_are_reproducible():
    _, ag, shifts = ids()
    sid = shifts["Saturday maths tutoring"][0]
    farah = staff("farah@seva.demo", ag["tunga-digital"])
    assert farah.get(f"/api/agency/shifts/{sid}/matches", headers=H).status_code == 404
    lakshmi = staff("lakshmi@seva.demo", ag["malnad-learning"])
    one = lakshmi.get(f"/api/agency/shifts/{sid}/matches", headers=H).json()
    two = lakshmi.get(f"/api/agency/shifts/{sid}/matches", headers=H).json()
    assert one == two
