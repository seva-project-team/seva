"""Integration: Manager suggestions (ADR-021). The Steward screens them, the owner decides, an accepted change is
a new version the lane uses next time, and it can be rolled back (REQ-AGT-010, REQ-SKL-005)."""

import uuid

from sqlalchemy import select

from app import worker
from app.db import session_scope
from app.engine import ai_config, broker, skills, suggestions
from app.models import AiAccount, AiCall, AiSettingsVersion, AuditEvent, OutcomeSignal, WorkflowRun

from ..helpers import ids
from .test_workflow import _no_quiet_hours, publish_reading_club  # noqa: F401  (autouse: runs at any hour)

SKILL = "volunteer_invitation"


def _signals(s, a, version, n, replies, tag):
    for i in range(n):
        subject = f"offer:{tag}{i}"
        s.add(OutcomeSignal(agency_id=a, signal="message_queued", subject=subject, dedupe_key=f"{tag}m{i}",
                            skill_id=SKILL, skill_version=version, lane="communications"))
        if i < replies:
            s.add(OutcomeSignal(agency_id=a, signal="offer_accepted", subject=subject, dedupe_key=f"{tag}r{i}",
                                lane="communications"))


# Covers: REQ-AGT-010
def test_a_suggestion_that_breaks_policy_never_reaches_the_owner_and_the_reason_is_logged():
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        acc = s.execute(select(AiAccount).where(AiAccount.agency_id == a)).scalars().first()
        row = suggestions.propose(s, a, lane="communications", kind="lane_model", title="Spend more",
                                  change={"account_id": str(acc.id), "model": "lantern-1",
                                          "monthly_budget_inr": 100000}, evidence={})
        assert row.status == "denied" and "budget" in row.steward_reason
        assert row.id not in {r.id for r in suggestions.visible(s)}
        logged = s.execute(select(AuditEvent).where(AuditEvent.target == str(row.id))).scalar_one()
        assert logged.action == "suggestion.denied" and "monthly_budget_inr" in logged.details["reason"]
        # asking again does not pile up rows
        assert suggestions.propose(s, a, lane="communications", kind="lane_model", title="Spend more",
                                   change=row.change, evidence={}) is None


# Covers: REQ-AGT-010 REQ-SKL-005
def test_skill_suggestion_from_reply_rates_waits_for_the_owner_then_applies_and_rolls_back():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    base = skills.get(SKILL)
    with session_scope(agency_id=a) as s:
        mine = {lang: text.replace("Hi", "Hello there") for lang, text in base.body.items()}
        own = skills.save_version(s, a, SKILL, mine, "user:lakshmi", note="our wording")
        _signals(s, a, own.version, 40, 8, "own")  # 20% reply to the NGO's wording
        _signals(s, a, base.version, 40, 28, "std")  # 70% to the standard wording
    with session_scope(agency_id=a) as s:
        made = suggestions.sweep(s, a)
        sug = next(r for r in made if r.kind == "skill_wording")
        assert sug.status == "pending" and sug.evidence["verdict"] == "b_better"
        assert "70%" in sug.title and "20%" in sug.title
        assert skills.effective(s, a, SKILL).version == own.version  # nothing changes until the owner decides
        assert suggestions.sweep(s, a) == []  # not suggested twice
        sid = sug.id
    with session_scope(agency_id=a) as s:
        row = suggestions.decide(s, a, sid, "accept", f"user:{users['lakshmi']}")
        assert row.status == "accepted"
        now_used = skills.effective(s, a, SKILL)
        assert now_used.version == row.applied["skill_version"] and now_used.body == {
            k: base.body[k] for k in base.languages}
        rates = {r["lane"]: r for r in suggestions.rates(s)}
        assert rates["communications"]["accepted"] == 1 and rates["communications"]["accept_rate"] == 1.0
    with session_scope(agency_id=a) as s:
        suggestions.rollback(s, a, sid, "user:lakshmi")
        assert skills.effective(s, a, SKILL).version == own.version


# Covers: REQ-AGT-010
def test_model_suggestion_after_failures_is_used_by_the_next_run_once_accepted():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        latest = ai_config.latest_settings(s, a)
        acc_id = latest.default["account_id"]
        fallback = {"account_id": acc_id, "model": "lantern-1", "effort": "provider_default"}
        s.add(AiSettingsVersion(agency_id=a, version=ai_config.next_version(s, a), default=latest.default,
                                lanes={}, fallback=fallback, created_by="test"))
        for i in range(12):
            s.add(AiCall(agency_id=a, lane="communications", purpose="invite", provider_id="sim-lantern",
                         account_id=uuid.UUID(acc_id), account_label="x", model=latest.default["model"],
                         requested_effort="-", applied_effort="-", ok=i >= 6, error="" if i >= 6 else "outage"))
    with session_scope(agency_id=a) as s:
        sug = next(r for r in suggestions.sweep(s, a) if r.kind == "lane_model")
        assert sug.lane == "communications" and sug.evidence["failed"] == 6 and sug.evidence["calls"] >= 12
        # the owner edits it: same model, explicit effort left at the provider default
        edited = {**sug.change, "effort": "provider_default"}
        row = suggestions.decide(s, a, sug.id, "edit", "user:lakshmi", edited)
        assert row.status == "edited" and row.applied["previous"] is None
    shift_id = publish_reading_club(a, users["lakshmi"], title="After the model change")
    broker.route_pending()
    with session_scope(agency_id=a) as s:
        run = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == shift_id)).scalar_one()
        assert run.config_snapshot["communications"]["model"] == "lantern-1"
        assert {r["lane"]: r for r in suggestions.rates(s)}["communications"]["edited"] == 1
    worker.drain()
    with session_scope(agency_id=a) as s:
        suggestions.rollback(s, a, sug.id, "user:lakshmi")
        assert "communications" not in ai_config.latest_settings(s, a).lanes


# Covers: REQ-AGT-010 REQ-PRV-001
def test_suggestions_are_isolated_per_ngo():
    _, ag, _ = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    with session_scope(agency_id=a) as s:
        ids_a = {r.id for r in suggestions.visible(s)}
    assert ids_a
    with session_scope(agency_id=b) as s:
        assert not ids_a & {r.id for r in suggestions.visible(s)}
        try:
            suggestions.decide(s, b, next(iter(ids_a)), "dismiss", "user:farah")
            raise AssertionError("B must not decide A's suggestion")
        except suggestions.SuggestionError as e:
            assert e.status == 404
