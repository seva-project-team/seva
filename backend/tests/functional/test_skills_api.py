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
