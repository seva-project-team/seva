"""Integration: guards that run right before side effects, settings pinning, privacy defaults, seed data."""

from sqlalchemy import select, text

from app.clock import now
from app.db import session_scope
from app.domain import placement as P
from app.engine import broker, outbox
from app.engine.steward import current_policy
from app.models import (
    ActivityLog,
    Agency,
    AiCall,
    AiSettingsVersion,
    ConsentGrant,
    Opportunity,
    Outbox,
    PolicyVersion,
    SimRecord,
    User,
    VolunteerProfile,
    WorkflowRun,
)
from app.worker import drain

from ..helpers import ids
from .test_workflow import publish_reading_club


def queue_email(agency, user, key):
    with session_scope(agency_id=agency) as s:
        acc = s.execute(text("select id from connector_accounts where connector_id='sim-mail'")).scalar()
        s.add(Outbox(agency_id=agency, connector_id="sim-mail", action="send_message", account_id=acc,
                     idempotency_key=key, subject_user_id=user,
                     payload={"to_user": str(user), "subject": "Saturday", "body": "Can you help?"}))


# Covers: REQ-AGT-005 REQ-PRV-004
def test_consent_revoked_before_dispatch_means_nothing_is_sent():
    users, ag, _ = ids()
    a, asha = ag["malnad-learning"], users["asha"]
    queue_email(a, asha, "guard:consent:1")
    with session_scope(user_id=asha) as s:  # Asha revokes after the invitation was queued
        for c in s.execute(select(ConsentGrant).where(ConsentGrant.user_id == asha)).scalars():
            c.revoked_at = now(s)
    assert outbox.dispatch_one()
    with session_scope(agency_id=a) as s:
        ob = s.execute(select(Outbox).where(Outbox.idempotency_key == "guard:consent:1")).scalar_one()
        assert ob.status == "blocked" and "consent" in ob.last_error.lower()
        assert s.execute(select(SimRecord).where(SimRecord.idempotency_key == "guard:consent:1")).first() is None


# Covers: REQ-CON-003 REQ-AGT-004
def test_draft_only_mode_prepares_but_never_sends():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        cur = current_policy(s, a)
        s.add(PolicyVersion(agency_id=a, version=cur.version + 1, rules=cur.rules,
                            actions={**cur.actions, "sim-mail.send_message": {"mode": "draft"}}))
    with session_scope(user_id=users["meena"]) as s:  # consent is fine, so only the draft mode can stop it
        s.add(ConsentGrant(user_id=users["meena"], agency_id=a, purpose="contact", channel="email"))
    queue_email(a, users["meena"], "guard:draft:1")
    assert outbox.dispatch_one()
    with session_scope(agency_id=a) as s:
        ob = s.execute(select(Outbox).where(Outbox.idempotency_key == "guard:draft:1")).scalar_one()
        assert ob.status == "blocked" and "draft" in ob.last_error.lower()
        assert s.execute(select(SimRecord).where(SimRecord.idempotency_key == "guard:draft:1")).first() is None


# Covers: REQ-OPS-003
def test_simulated_delivery_is_labelled_in_the_activity_log():
    users, ag, _ = ids()
    b = ag["tunga-digital"]
    with session_scope(user_id=users["asha"]) as s:  # Asha allows NGO B to email her
        s.add(ConsentGrant(user_id=users["asha"], agency_id=b, purpose="contact", channel="email"))
    queue_email(b, users["asha"], "guard:label:1")
    assert outbox.dispatch_one()
    with session_scope(agency_id=b) as s:
        msgs = [m.message for m in s.execute(select(ActivityLog).where(ActivityLog.agency_id == b)).scalars()]
        assert any(m.startswith("Simulated: sent sim-mail.send_message") for m in msgs), msgs


# Covers: REQ-AIP-004
def test_runs_keep_the_settings_version_they_started_with():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    first = publish_reading_club(a, users["lakshmi"], capacity=1, title="Pinned settings A")
    drain()
    with session_scope(agency_id=a) as s:
        run1 = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == first)).scalar_one()
        cur = s.execute(select(AiSettingsVersion).order_by(AiSettingsVersion.version.desc())).scalars().first()
        s.add(AiSettingsVersion(agency_id=a, version=cur.version + 1,
                                default={**cur.default, "effort": "8192"}))
        pinned = run1.ai_settings_version
    second = publish_reading_club(a, users["lakshmi"], capacity=1, title="Pinned settings B")
    drain()
    with session_scope(agency_id=a) as s:
        run1 = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == first)).scalar_one()
        run2 = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == second)).scalar_one()
        assert run1.ai_settings_version == pinned
        assert run2.ai_settings_version == pinned + 1
        assert run2.config_snapshot["manager"]["effort"] == "8192"


# Covers: REQ-PRV-004
def test_people_are_not_discoverable_by_default():
    users, ag, _ = ids()
    with session_scope(bypass_rls=True) as s:
        u = User(email="newcomer@seva.demo", name="Newcomer (fictional)", is_demo=True, password_hash="x")
        s.add(u)
        s.flush()
        s.add(VolunteerProfile(user_id=u.id, display_name="Newcomer", skills=["maths"], languages=["kn"]))
        newcomer = u.id
        assert s.get(VolunteerProfile, newcomer).discoverable is False
    shift = publish_reading_club(ag["malnad-learning"], users["lakshmi"], capacity=9, title="Discovery check")
    found = {c.user_id for c in broker.match(shift, include_marketplace=True)}
    assert newcomer not in found
    assert users["divya"] in found or users["kiran"] in found  # opted-in marketplace volunteers can be matched


# Covers: REQ-PRV-006
def test_model_requests_carry_no_contact_details():
    with session_scope(bypass_rls=True) as s:
        emails = [e for e in s.execute(select(User.email)).scalars()]
        calls = s.execute(select(AiCall)).scalars().all()
        assert calls, "earlier tests in this module ran agents"
        for c in calls:
            body = str(c.request)
            assert "@" not in body or not any(e in body for e in emails), c.purpose


# Covers: REQ-NGO-003
def test_inactive_agency_cannot_publish():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(bypass_rls=True) as s:
        s.get(Agency, a).state = "suspended"
    with session_scope(agency_id=a, user_id=users["lakshmi"]) as s:
        o = Opportunity(agency_id=a, title="Should not publish", status="draft")
        s.add(o)
        s.flush()
        try:
            P.publish(s, o.id, P.Actor("user:test", users["lakshmi"]))
            raise AssertionError("publish should be refused")
        except P.DomainError as e:
            assert e.code == "agency_inactive"
    with session_scope(bypass_rls=True) as s:
        s.get(Agency, a).state = "active"


# Covers: REQ-PRV-008
def test_seed_data_is_fictional():
    with session_scope(bypass_rls=True) as s:
        assert all(e.endswith("@seva.demo") for e in s.execute(select(User.email)).scalars())
        assert all(u.is_demo for u in s.execute(select(User)).scalars())
        assert all("(fictional)" in n for n in s.execute(select(Agency.name)).scalars())
