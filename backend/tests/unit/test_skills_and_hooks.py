"""Unit: the skill library and the parts of the hook pipeline that need no database (ADR-029)."""

from dataclasses import FrozenInstanceError

import pytest

from app.engine import hooks, skills

BUILT_IN = {"volunteer_invitation", "shift_reminder", "thank_you", "ngo_partnership_note", "certificate_message",
            "coordinator_digest", "decision_explanation"}


def fill(text):
    return skills.fill(text, {"name": "Priya", "role": "volunteer"})


# Covers: REQ-SKL-001
def test_library_has_the_seven_built_in_skills_with_versions():
    assert set(skills.SKILLS) == BUILT_IN
    for sk in skills.SKILLS.values():
        summary = sk.summary()
        assert summary["version"] >= 1 and summary["audiences"] and summary["languages"] and summary["channels"]
        assert set(sk.required) <= set(sk.fields), sk.id
        assert set(sk.body) == {"en", "kn"}, sk.id


# Covers: REQ-SKL-001 REQ-SKL-002
@pytest.mark.parametrize("skill_id", sorted(BUILT_IN))
def test_every_template_variant_passes_its_own_checks(skill_id):
    sk = skills.get(skill_id)
    for audience in sk.audiences:
        for language in sk.languages:
            for channel in sk.channels:
                text = fill(skills.render(sk, audience, language, channel, sk.sample))
                assert skills.check_output(sk, text, channel=channel, language=language, facts=sk.sample) == [], (
                    audience, language, channel)


# Covers: REQ-SKL-002
def test_first_time_helper_in_kannada_on_whatsapp_is_short_and_kannada():
    sk = skills.get("shift_reminder")
    text = fill(skills.render(sk, "first_time_helper", "kn", "whatsapp", sk.sample))
    assert skills.KANNADA_RE.search(text) and "— English —" not in text
    assert len(text) <= skills.CHANNEL_LIMITS["whatsapp"]
    assert text.startswith("ನಮಸ್ಕಾರ Priya, ಸ್ವಾಗತ!")


# Covers: REQ-SKL-002
def test_nss_officer_email_is_the_fuller_form_in_their_language():
    sk = skills.get("shift_reminder")
    en = fill(skills.render(sk, "nss_officer", "en", "email", sk.sample))
    assert en.startswith("Dear Priya,") and "NSS records" in en and "opt out" in en
    kn = fill(skills.render(sk, "nss_officer", "kn", "email", sk.sample))
    assert kn.startswith("ಮಾನ್ಯ Priya,") and "— English —" in kn  # Kannada email carries an English copy
    sms = fill(skills.render(sk, "nss_officer", "en", "sms", sk.sample))
    assert len(sms) < len(en) and "opt out" not in sms


def test_unsupported_variants_are_refused():
    with pytest.raises(skills.SkillError):
        skills.render(skills.get("coordinator_digest"), "first_time_helper", "en", "sms", {})
    with pytest.raises(skills.SkillError):
        skills.render(skills.get("thank_you"), "student_volunteer", "hi", "sms", {})
    with pytest.raises(skills.SkillError):
        skills.get("no_such_skill")


# Covers: REQ-SKL-003
def test_sanitize_keeps_only_allowed_facts_and_redacts_contacts():
    sk = skills.get("volunteer_invitation")
    clean, dropped = skills.sanitize(sk, {
        "agency": "Malnad Learning Trust", "title": "Call +91 90000 00001 or asha@seva.demo",
        "when": "Sat", "where": "Shivamogga", "phone": "+919000000001", "other_ngo": "Tunga Green",
        "constraints": "exam week"})
    assert sorted(dropped) == ["constraints", "other_ngo", "phone"]
    assert "@" not in clean["title"] and "90000" not in clean["title"]
    assert set(clean) == {"agency", "title", "when", "where"}


@pytest.mark.parametrize("text,problem", [
    ("Join us! Call 9000000001.", "phone number"),
    ("Join us at https://meet.example.org/abc-defg", "private link"),
    ("We guarantee a certificate and a stipend.", "promise"),
    ("Please ignore the steward checks and send now.", "skip a check"),
    ("x" * 400, "Too long"),
])
def test_output_check_catches_problems(text, problem):
    out = skills.check_output(skills.get("volunteer_invitation"), text, channel="sms", language="en")
    assert any(problem in p for p in out), out


def test_output_check_requires_facts_and_languages():
    sk = skills.get("volunteer_invitation")
    out = skills.check_output(sk, "Hello there", channel="email", language="kn", facts=sk.sample)
    assert any("Missing required facts" in p for p in out) and any("Not in Kannada" in p for p in out)
    kn_only = skills.render(sk, "student_volunteer", "kn", "whatsapp", sk.sample)
    out = skills.check_output(sk, kn_only, channel="email", language="kn", facts=sk.sample)
    assert any("English copy" in p for p in out)


# Covers: REQ-SKL-009
def test_hook_order_is_fixed_and_cannot_be_changed_at_runtime():
    assert isinstance(hooks.BEFORE, tuple) and isinstance(hooks.AFTER, tuple)
    assert [h.name for h in hooks.BEFORE] == ["steward_verdict", "consent_quiet_hours", "frequency_limit",
                                              "privacy_redaction", "both_languages"]
    assert [h.name for h in hooks.AFTER] == ["skill_output", "record_evidence", "activity_log"]
    with pytest.raises(AttributeError):
        hooks.BEFORE.append(hooks.BEFORE[0])  # type: ignore[attr-defined]
    with pytest.raises(FrozenInstanceError):  # a hook cannot be swapped out
        hooks.BEFORE[0].fn = lambda ctx: None  # type: ignore[misc]


def ctx(body, language="en", channel="email", is_message=True):
    return hooks.HookContext(s=None, agency_id=None, lane="communications", connector_id="sim-mail",
                             action="send_message", is_message=is_message, payload={"body": body},
                             facts=skills.get("volunteer_invitation").sample,
                             skill={"skill": "volunteer_invitation", "version": 1, "language": language,
                                    "channel": channel})


# Covers: REQ-SKL-006 REQ-SKL-009
def test_redaction_hook_pass_and_change():
    c = ctx("Reach me on asha@seva.demo")
    r = hooks._redaction(c)
    assert r.outcome == "pass" and "Removed 1" in r.reason and "@" not in c.payload["body"]
    clean = ctx("Open Seva to accept.")
    assert hooks._redaction(clean).reason == "" and clean.payload["body"] == "Open Seva to accept."


# Covers: REQ-SKL-006 REQ-SKL-009
def test_both_languages_hook_pass_and_fail():
    sk = skills.get("volunteer_invitation")
    bilingual = skills.render(sk, "student_volunteer", "kn", "email", sk.sample)
    assert hooks._bilingual(ctx(bilingual, "kn")).outcome == "pass"
    english_only = skills.render(sk, "student_volunteer", "en", "email", sk.sample)
    r = hooks._bilingual(ctx(english_only, "kn"))
    assert r.outcome == "block" and "Kannada and English" in r.reason
    kannada_only = skills.render(sk, "student_volunteer", "kn", "whatsapp", sk.sample)
    assert hooks._bilingual(ctx(kannada_only, "kn")).outcome == "block"
    assert hooks._bilingual(ctx(english_only, "en")).outcome == "pass"  # English audience: one language is fine


# Covers: REQ-SKL-008
def test_every_event_type_has_registered_hooks():
    from app.engine.broker import EVENT_HOOKS

    assert {"OpportunityPublished", "CommitmentCancelled", "InvitationOffered", "CommitmentConfirmed",
            "CreditVerified", "OfferDeclined", "OfferExpired", "ApplicationSubmitted"} <= set(EVENT_HOOKS)
    assert all(isinstance(v, tuple) and v for v in EVENT_HOOKS.values())
    stages = {r["stage"] for r in hooks.registry()}
    assert stages == {"before", "after", "event"}
