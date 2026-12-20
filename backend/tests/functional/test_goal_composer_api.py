"""Functional: the goal composer over HTTP: parse (creates nothing), edit, then create and publish."""

from ..helpers import ids
from .test_api import H, client_for, staff


def count(c):
    return len(c.get("/api/agency/opportunities").json())


# Covers: REQ-UIX-005
def test_parse_shows_requirements_for_editing_before_anything_is_created():
    _, ag, _ = ids()
    lak = staff("lakshmi@seva.demo", ag["malnad-learning"])
    before = count(lak)
    r = lak.post("/api/agency/goals/parse", headers=H,
                 json={"text": "ಭಾನುವಾರ ಬೆಳಿಗ್ಗೆ 8 ಗಂಟೆಗೆ ಸಾಗರದಲ್ಲಿ ಸ್ವಚ್ಛತೆಗೆ ಆರು ಜನ ಬೇಕು"})
    assert r.status_code == 200, r.text
    body = r.json()
    g = body["draft"]
    assert body["language"] == "kn" and body["missing"] == []
    assert (g["capacity"], g["area"], g["cause"]) == (6, "Sagara", "cleanliness")
    assert count(lak) == before  # parsing never creates anything
    g["capacity"] = 4  # inline edit
    made = lak.post("/api/agency/opportunities", headers=H, json={
        "title": g["title"], "description": g["description"], "cause": g["cause"], "skills": g["skills"],
        "languages": g["languages"], "mode": g["mode"], "area": g["area"], "publish": True,
        "shifts": [{"starts_at": g["starts_at"], "ends_at": g["ends_at"], "capacity": g["capacity"]}]})
    assert made.status_code == 200 and made.json()["status"] == "published"
    row = next(o for o in lak.get("/api/agency/opportunities").json() if o["id"] == made.json()["id"])
    assert row["shifts"][0]["capacity"] == 4 and row["area"] == "Sagara"


# Covers: REQ-UIX-005
def test_parse_needs_staff_and_reports_missing_fields():
    _, ag, _ = ids()
    lak = staff("lakshmi@seva.demo", ag["malnad-learning"])
    assert lak.post("/api/agency/goals/parse", headers=H, json={"text": "we need help"}).json()["missing"] == [
        "date", "time", "capacity"]
    assert lak.post("/api/agency/goals/parse", headers=H, json={"text": "x"}).status_code == 422
    nik = client_for("nikhil@seva.demo")  # no NGO workspace
    r = nik.post("/api/agency/goals/parse", headers=H, json={"text": "need 5 people"})
    assert r.status_code in (401, 403, 409)  # a personal workspace has no agency to plan for
