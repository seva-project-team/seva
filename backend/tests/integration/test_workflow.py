"""Durable background workflow (V2 §2 item 4–5): Manager + Steward + broker matching, opt-in invitations,
one out-of-scope decision with resumption, personal assistant, settings reaching the worker,
and no duplicate after a crash between queueing and delivery."""


import pytest
from sqlalchemy import func, select, text

from app import worker
from app.clock import advance
from app.db import session_scope
from app.domain import placement as P
from app.engine import decisions, outbox, steward
from app.models import (
    AiCall,
    AiSettingsVersion,
    Decision,
    LaneTask,
    Notification,
    Offer,
    Opportunity,
    Outbox,
    PolicyVersion,
    Shift,
    SimFault,
    SimRecord,
    WorkflowRun,
)
from app.seed import next_saturday

from ..helpers import ids


@pytest.fixture(autouse=True)
def _no_quiet_hours():
    """These tests run at any hour; quiet hours (21:00-08:00 IST) have their own test in test_skills_hooks."""
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        cur = steward.current_policy(s, a)
        s.add(PolicyVersion(agency_id=a, version=cur.version + 1, actions=cur.actions,
                            rules={**cur.rules, "quiet_hours_ist": []}, created_by="test"))
    yield


def publish_reading_club(agency, staff, capacity=5, title="Weekend maths circle"):
    with session_scope(agency_id=agency, user_id=staff) as s:
        sat = next_saturday(s.execute(text("select now()")).scalar())
        o = Opportunity(agency_id=agency, title=title, cause="education", skills=["maths"], languages=["kn"],
                        mode="onsite", area="Shivamogga", visibility="public", offer_policy="auto")
        s.add(o)
        s.flush()
        sh = Shift(agency_id=agency, opportunity_id=o.id, starts_at=sat.replace(hour=15),
                   ends_at=sat.replace(hour=17), capacity=capacity)
        s.add(sh)
        s.flush()
        P.publish(s, o.id, P.Actor(f"user:{staff}", staff))
        return sh.id


# Covers: REQ-AGT-001 REQ-AGT-004 REQ-AGT-006 REQ-AIP-002 REQ-AIP-006 REQ-REL-003
def test_background_staffing_with_one_decision_and_resume():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    shift_id = publish_reading_club(a, users["lakshmi"])
    worker.drain()

    with session_scope(agency_id=a) as s:
        run = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == shift_id)).scalar_one()
        offers = s.execute(select(Offer).where(Offer.shift_id == shift_id)).scalars().all()
        assert len(offers) == 3  # Asha, Meena, Ravi: the eligible members
        d = s.execute(select(Decision).where(Decision.status == "pending")).scalar_one()
        assert d.kind == "invite_marketplace" and "2" in d.title
        # settings reached the worker: communications used NGO A's Lantern thinking model with its budget
        call = s.execute(select(AiCall).where(AiCall.lane == "communications")).scalars().first()
        assert call.provider_id == "sim-lantern" and call.model == "lantern-1-thinking"
        assert call.request["thinking"]["budget_tokens"] == 4096 and call.applied_effort == "4096"
        # only Asha opted in to email from A; the others are reached in-app only
        assert s.execute(select(func.count()).select_from(Outbox).where(Outbox.action == "send_message")).scalar() == 1
        assert run.config_snapshot["communications"]["model"] == "lantern-1-thinking"

    # Asha's personal assistant (personal scope, platform model profile) left a private recommendation
    with session_scope(user_id=users["asha"]) as s:
        n = s.execute(select(Notification).where(Notification.kind == "assistant")).scalars().all()
        assert n and n[0].data["provider"] == "sim-banyan"

    # the human approves once; work resumes with no further prompting
    with session_scope(agency_id=a, user_id=users["lakshmi"]) as s:
        decisions.resolve(s, d.id, "approve", "Lakshmi Hegde")
    worker.drain()
    with session_scope(agency_id=a) as s:
        assert s.execute(select(func.count()).select_from(Offer).where(Offer.shift_id == shift_id)).scalar() == 5
        d2 = s.get(Decision, d.id)
        assert d2.used_at is not None  # one-time approval consumed


# Covers: REQ-AIP-003
def test_model_without_effort_omits_field():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        cur = s.execute(select(AiSettingsVersion).order_by(AiSettingsVersion.version.desc())).scalars().first()
        s.add(AiSettingsVersion(agency_id=a, version=cur.version + 1,
                                default={**cur.default, "model": "lantern-1", "effort": "provider_default"}))
    shift_id = publish_reading_club(a, users["lakshmi"], capacity=1, title="Maths circle 2")
    worker.drain()
    with session_scope(agency_id=a) as s:
        run = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == shift_id)).scalar_one()
        call = s.execute(select(AiCall).where(AiCall.run_id == run.id, AiCall.lane == "manager")).scalar_one()
        assert call.model == "lantern-1" and "thinking" not in call.request
        assert call.applied_effort == "not_supported"


# Covers: REQ-REL-003 REQ-REL-004 REQ-REL-005
def test_no_duplicate_after_crash_between_queue_and_delivery():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        s.add(SimFault(agency_id=a, target="sim-mail", fault="timeout_after_commit", remaining=1))
        ob = Outbox(agency_id=a, connector_id="sim-mail", action="send_message",
                    account_id=s.execute(text("select id from connector_accounts where connector_id='sim-mail'"))
                    .scalar(), idempotency_key="test:crash:1", subject_user_id=users["asha"],
                    payload={"to_user": str(users["asha"]), "subject": "x", "body": "y"})
        s.add(ob)
    # 1) a worker leases the row and dies before sending (simulated: claim but never dispatch)
    assert outbox.claim(lease_seconds=1)
    with session_scope(bypass_rls=True) as s:
        advance(s, 5)
    # 2) next attempt reaches the provider, which commits but times out
    assert outbox.dispatch_one()
    # 3) restart: reconciliation by key, never a second send
    with session_scope(bypass_rls=True) as s:
        advance(s, 600)
    worker.drain()
    with session_scope(agency_id=a) as s:
        ob = s.execute(select(Outbox).where(Outbox.idempotency_key == "test:crash:1")).scalar_one()
        assert ob.status == "sent"
        n = s.execute(select(func.count()).select_from(SimRecord).where(
            SimRecord.idempotency_key == "test:crash:1")).scalar()
        assert n == 1


# Covers: REQ-REL-001
def test_worker_lease_recovery_for_tasks():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    shift_id = publish_reading_club(a, users["lakshmi"], capacity=1, title="Maths circle 3")
    worker.broker.route_pending()
    tid = worker.claim_task(lease_seconds=1)  # a worker grabs a task and then crashes
    assert tid
    with session_scope(bypass_rls=True) as s:
        assert s.get(LaneTask, tid).status == "running"
        advance(s, 5)
    worker.drain()  # the lease expired, so the task is picked up again
    with session_scope(bypass_rls=True) as s:
        assert s.get(LaneTask, tid).status != "running"
        assert s.execute(select(func.count()).select_from(Offer).where(Offer.shift_id == shift_id)).scalar() == 1
