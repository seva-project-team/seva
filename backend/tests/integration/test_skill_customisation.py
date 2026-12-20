"""Integration: an NGO's own wording for a skill, rollback, and Manager-suggested changes (REQ-SKL-004/005)."""

import pytest
from sqlalchemy import select

from app import worker
from app.db import session_scope
from app.engine import skills, steward
from app.models import ActivityLog, Offer, Outbox, PolicyVersion, SkillVersion

from ..helpers import ids
from .test_workflow import publish_reading_club

INVITE = skills.get("volunteer_invitation")
CUSTOM = {
    "en": "{agency} warmly invites you to \"{title}\" on {when} at {where}. Tap Seva to say yes or no.",
    "kn": "{agency} ಪ್ರೀತಿಯಿಂದ \"{title}\" ಗೆ ಆಹ್ವಾನಿಸುತ್ತಿದೆ: {when}, {where}. ಹೌದು ಅಥವಾ ಇಲ್ಲ ಎನ್ನಲು Seva ತೆರೆಯಿರಿ.",
}


@pytest.fixture(autouse=True)
def _clean():
    _, ag, _ = ids()
    with session_scope(bypass_rls=True) as s:
        for row in s.execute(select(SkillVersion)).scalars():
            s.delete(row)
        cur = steward.current_policy(s, ag["malnad-learning"])
        s.add(PolicyVersion(agency_id=ag["malnad-learning"], version=cur.version + 1, actions=cur.actions,
                            rules={**cur.rules, "quiet_hours_ist": [], "max_messages_per_volunteer_per_day": 50},
                            created_by="test"))
    yield


# Covers: REQ-SKL-004
def test_customised_wording_is_used_by_that_ngo_only():
    _, ag, _ = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    with session_scope(agency_id=a) as s:
        v = skills.save_version(s, a, INVITE.id, CUSTOM, "Lakshmi Hegde", note="Warmer tone")
        assert v.version == INVITE.version + 1 and v.status == "active"
        mine = skills.effective(s, a, INVITE.id)
        assert mine.origin == "agency" and mine.version == 2 and "warmly" in mine.body["en"]
    with session_scope(agency_id=b) as s:
        theirs = skills.effective(s, b, INVITE.id)
        assert theirs.origin == "platform" and theirs.version == 1
        assert s.execute(select(SkillVersion)).scalars().all() == []  # row-level security hides A's wording


# Covers: REQ-SKL-004
def test_wording_that_removes_a_required_field_is_rejected_with_the_reason():
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    bad = {**CUSTOM, "en": "{agency} invites you to \"{title}\". Open Seva."}  # no {when}
    with session_scope(agency_id=a) as s:
        with pytest.raises(skills.SkillError, match=r"required fields: \{when\}"):
            skills.save_version(s, a, INVITE.id, bad, "Lakshmi Hegde")
        with pytest.raises(skills.SkillError, match="may not see: phone"):
            skills.save_version(s, a, INVITE.id, {**CUSTOM, "en": CUSTOM["en"] + " Call {phone}."}, "Lakshmi")
        with pytest.raises(skills.SkillError, match="promise"):
            skills.save_version(s, a, INVITE.id, {**CUSTOM, "en": CUSTOM["en"] + " We guarantee a stipend."}, "L")
        with pytest.raises(skills.SkillError, match="Kannada wording is missing"):
            skills.save_version(s, a, INVITE.id, {"en": CUSTOM["en"]}, "Lakshmi")
        assert skills.effective(s, a, INVITE.id).origin == "platform"


# Covers: REQ-SKL-004
def test_rollback_returns_to_the_previous_version():
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        skills.save_version(s, a, INVITE.id, CUSTOM, "Lakshmi")
        second = {**CUSTOM, "en": CUSTOM["en"].replace("warmly", "gladly")}
        skills.save_version(s, a, INVITE.id, second, "Lakshmi")
        assert skills.effective(s, a, INVITE.id).version == 3
        back = skills.rollback(s, a, INVITE.id, "Lakshmi")
        assert back.version == 2 and "warmly" in back.body["en"]
        assert skills.rollback(s, a, INVITE.id, "Lakshmi").origin == "platform"
        with pytest.raises(skills.SkillError, match="already uses the platform"):
            skills.rollback(s, a, INVITE.id, "Lakshmi")


# Covers: REQ-SKL-005
def test_suggested_change_is_not_used_until_the_owner_accepts():
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        sug = skills.suggest(s, a, INVITE.id, CUSTOM, by="agent:manager", note="Shorter, warmer",
                             evidence={"reply_rate_before": 0.41, "sample": 120})
        assert sug.status == "proposed" and sug.source == "manager"
        assert skills.effective(s, a, INVITE.id).origin == "platform"  # lanes keep the current version
        accepted = skills.decide(s, a, sug.id, "accept", "Lakshmi Hegde")
        assert accepted.status == "active" and skills.effective(s, a, INVITE.id).version == accepted.version
        other = skills.suggest(s, a, INVITE.id, {**CUSTOM, "en": CUSTOM["en"] + " Thank you!"},
                               by="agent:manager", note="Add thanks", evidence={})
        assert skills.decide(s, a, other.id, "dismiss", "Lakshmi").status == "dismissed"
        assert skills.effective(s, a, INVITE.id).version == accepted.version
        third = skills.suggest(s, a, INVITE.id, CUSTOM, by="agent:manager", note="again", evidence={})
        edited = skills.decide(s, a, third.id, "edit", "Lakshmi",
                               {**CUSTOM, "en": CUSTOM["en"].replace("warmly", "kindly")})
        assert edited.status == "active" and "kindly" in skills.effective(s, a, INVITE.id).body["en"]
        with pytest.raises(skills.SkillError, match="already"):
            skills.decide(s, a, third.id, "accept", "Lakshmi")


# Covers: REQ-SKL-005
def test_suggestion_must_pass_the_checks_before_reaching_the_owner():
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        with pytest.raises(skills.SkillError, match="link"):
            skills.suggest(s, a, INVITE.id, {**CUSTOM, "en": CUSTOM["en"] + " https://meet.example.org/x"},
                           by="agent:manager", note="Add a call link", evidence={})
        assert s.execute(select(SkillVersion)).scalars().all() == []


# Covers: REQ-SKL-004 REQ-SKL-007
def test_invitation_lane_sends_the_ngos_own_wording_and_logs_its_version():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        v = skills.save_version(s, a, INVITE.id, CUSTOM, "Lakshmi")
        version = v.version
    shift_id = publish_reading_club(a, users["lakshmi"], title="Custom-worded circle")
    worker.drain()
    with session_scope(agency_id=a) as s:
        offer = s.execute(select(Offer).where(Offer.shift_id == shift_id, Offer.user_id == users["asha"])
                          ).scalar_one()
        ob = s.execute(select(Outbox).where(Outbox.idempotency_key == f"offer:{offer.id}:email")).scalar_one()
        body = ob.payload["body"]
        assert "ಪ್ರೀತಿಯಿಂದ" in body and "warmly invites you" in body  # Kannada first, then the English copy
        entry = s.execute(select(ActivityLog).where(ActivityLog.kind == "hooks",
                                                    ActivityLog.data["outbox_id"].astext == str(ob.id))
                          ).scalar_one()
        assert entry.data["skill_version"] == version
