"""Functional: an NGO's staff see the message skills and the checks that always run (ADR-029)."""

from ..helpers import ids
from .test_api import H, staff


# Covers: REQ-SKL-001
def test_staff_list_the_seven_skills_with_versions_and_variants():
    _, ag, _ = ids()
    c = staff("lakshmi@seva.demo", ag["malnad-learning"])
    r = c.get("/api/agency/settings/skills", headers=H)
    assert r.status_code == 200
    rows = {x["id"]: x for x in r.json()}
    assert len(rows) == 7 and rows["volunteer_invitation"]["version"] == 1
    assert rows["shift_reminder"]["languages"] == ["en", "kn"]
    assert rows["shift_reminder"]["limits"] == {"whatsapp": 700, "sms": 320, "email": 2400}
    assert "first_time_helper" in rows["thank_you"]["audiences"]


# Covers: REQ-SKL-002
def test_preview_adapts_to_audience_language_and_channel():
    _, ag, _ = ids()
    c = staff("lakshmi@seva.demo", ag["malnad-learning"])
    kn = c.post("/api/agency/settings/skills/shift_reminder/preview", headers=H,
                json={"audience": "first_time_helper", "language": "kn", "channel": "whatsapp"}).json()
    assert kn["problems"] == [] and kn["length"] <= kn["limit"] == 700 and not kn["bilingual"]
    assert "ನೆನಪಿಸುವಿಕೆ" in kn["text"]
    mail = c.post("/api/agency/settings/skills/shift_reminder/preview", headers=H,
                  json={"audience": "nss_officer", "language": "kn", "channel": "email"}).json()
    assert mail["bilingual"] and "— English —" in mail["text"] and mail["problems"] == []
    bad = c.post("/api/agency/settings/skills/coordinator_digest/preview", headers=H,
                 json={"audience": "first_time_helper", "language": "en", "channel": "sms"})
    assert bad.status_code == 400 and "audience" in bad.json()["detail"]


# Covers: REQ-SKL-009
def test_hook_registry_lists_every_stage_in_its_fixed_order():
    _, ag, _ = ids()
    c = staff("lakshmi@seva.demo", ag["malnad-learning"])
    rows = c.get("/api/agency/settings/hooks", headers=H).json()
    before = [r["name"] for r in rows if r["stage"] == "before"]
    assert before == ["steward_verdict", "consent_quiet_hours", "frequency_limit", "privacy_redaction",
                      "both_languages"]
    assert [r["name"] for r in rows if r["stage"] == "after"] == ["skill_output", "record_evidence", "activity_log"]
    assert any(r["stage"] == "event" and r["name"] == "CommitmentCancelled" for r in rows)


CUSTOM = {
    "en": "{agency} warmly invites you to \"{title}\" on {when} at {where}. Tap Seva to say yes or no.",
    "kn": "{agency} ಪ್ರೀತಿಯಿಂದ \"{title}\" ಗೆ ಆಹ್ವಾನಿಸುತ್ತಿದೆ: {when}, {where}. ಹೌದು ಅಥವಾ ಇಲ್ಲ ಎನ್ನಲು Seva ತೆರೆಯಿರಿ.",
}
BASE = "/api/agency/settings/skills"


# Covers: REQ-SKL-004
def test_admin_customises_previews_and_rolls_back_over_http():
    _, ag, _ = ids()
    c = staff("lakshmi@seva.demo", ag["malnad-learning"])
    trial = c.post(f"{BASE}/volunteer_invitation/preview", headers=H,
                   json={"audience": "student_volunteer", "language": "en", "channel": "sms", "body": CUSTOM}).json()
    assert "warmly" in trial["text"] and trial["problems"] == []
    bad = c.post(f"{BASE}/volunteer_invitation/versions", headers=H,
                 json={"body": {**CUSTOM, "en": "{agency} invites you to {title}."}})
    assert bad.status_code == 400 and "{when}" in bad.json()["detail"]
    ok = c.post(f"{BASE}/volunteer_invitation/versions", headers=H, json={"body": CUSTOM, "note": "Warmer"})
    assert ok.status_code == 200 and ok.json()["version"] == 2
    row = {x["id"]: x for x in c.get(BASE, headers=H).json()}["volunteer_invitation"]
    assert row["origin"] == "agency" and row["version"] == 2 and row["platform_version"] == 1
    other = staff("farah@seva.demo", ag["tunga-digital"])
    row_b = {x["id"]: x for x in other.get(BASE, headers=H).json()}["volunteer_invitation"]
    assert row_b["origin"] == "platform"
    assert c.post(f"{BASE}/volunteer_invitation/rollback", headers=H).json()["origin"] == "platform"
    audit = c.get("/api/agency/settings/audit", headers=H).json()
    assert {"skill.save", "skill.rollback"} <= {a["action"] for a in audit}


# Covers: REQ-SKL-005
def test_manager_suggestion_waits_for_an_admin_decision():
    _, ag, _ = ids()
    c = staff("lakshmi@seva.demo", ag["malnad-learning"])
    sug = c.post(f"{BASE}/thank_you/suggestions", headers=H, json={
        "body": {"en": "Thank you for \"{title}\"! {agency} recorded {hours} hours for you.",
                 "kn": "\"{title}\" ಗೆ ಧನ್ಯವಾದಗಳು! {agency} ನಿಮ್ಮ {hours} ಗಂಟೆಗಳನ್ನು ದಾಖಲಿಸಿದೆ."},
        "note": "Shorter thank-you", "evidence": {"reply_rate": 0.52}}).json()
    assert sug["status"] == "proposed"
    row = {x["id"]: x for x in c.get(BASE, headers=H).json()}["thank_you"]
    assert row["origin"] == "platform" and row["suggestions"] == 1
    d = c.post(f"/api/agency/settings/skills/versions/{sug['id']}/decide", headers=H, json={"choice": "accept"})
    assert d.status_code == 200 and d.json()["status"] == "active"
    row = {x["id"]: x for x in c.get(BASE, headers=H).json()}["thank_you"]
    assert row["origin"] == "agency" and row["suggestions"] == 0


def test_only_admins_change_skill_wording():
    _, ag, _ = ids()
    coord = staff("ravi@seva.demo", ag["tunga-digital"])  # coordinator, not admin, at Tunga
    r = coord.post(f"{BASE}/volunteer_invitation/versions", headers=H, json={"body": CUSTOM})
    assert r.status_code == 403
