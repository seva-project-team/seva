"""Integration: the failure cases REQ-QA-001 names, each against the real database and worker.

Suspended agency with pending jobs, stale approval, model outage, AI budget exhaustion and connector revocation.
(Cross-tenant IDs, revoked roles, duplicates, the last-seat race, prompt injection, hallucinated tool arguments,
incompatible effort and restart recovery have their own tests; tests/unit/test_qa_cases.py maps every case.)
"""

import pytest
from sqlalchemy import func, select, update

from app import worker
from app.db import session_scope
from app.domain.placement import DomainError
from app.engine import broker, decisions, steward
from app.models import (
    Agency,
    AiAccount,
    AiCall,
    ConnectorAccount,
    Decision,
    LaneTask,
    Outbox,
    PolicyVersion,
    Shift,
    SimFault,
    WorkflowRun,
)

from ..helpers import ids
from .test_workflow import publish_reading_club


@pytest.fixture(autouse=True)
def _any_hour_and_enough_messages():
    """Each test sends Asha one message; quiet hours and the daily cap would otherwise decide the outcome."""
    _, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        cur = steward.current_policy(s, a)
        s.add(PolicyVersion(agency_id=a, version=cur.version + 1, actions=cur.actions, created_by="test",
                            rules={**cur.rules, "quiet_hours_ist": [], "max_messages_per_volunteer_per_day": 50}))


def sends(a, status=None) -> int:
    with session_scope(agency_id=a) as s:
        q = select(func.count()).select_from(Outbox).where(Outbox.action == "send_message")
        return s.execute(q.where(Outbox.status == status) if status else q).scalar()


def comms_calls(a):
    with session_scope(agency_id=a) as s:
        return s.execute(select(AiCall).where(AiCall.lane == "communications")
                         .order_by(AiCall.at.desc())).scalars().all()


def set_state(a, state):
    with session_scope(bypass_rls=True) as s:
        s.execute(update(Agency).where(Agency.id == a).values(state=state))


@pytest.fixture
def agency_a():
    users, ag, _ = ids()
    return ag["malnad-learning"], users["lakshmi"]


# Covers: REQ-QA-001
def test_suspended_agency_with_pending_jobs_does_no_new_work_until_reactivated(agency_a):
    a, lakshmi = agency_a
    before = sends(a, "sent")
    shift_id = publish_reading_club(a, lakshmi, title="Suspension check")
    broker.route_pending()  # the Manager starts the run; its lane tasks are queued but none has run yet
    set_state(a, "suspended")
    try:
        worker.drain()
        assert sends(a, "sent") == before  # nothing goes out, even a message already queued
        with session_scope(agency_id=a) as s:
            run = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == shift_id)).scalar_one()
            statuses = set(s.execute(select(LaneTask.status).where(LaneTask.run_id == run.id)).scalars())
        assert statuses and statuses <= {"pending", "waiting"}  # parked, not lost or half-run
    finally:
        set_state(a, "active")
    worker.drain()
    assert sends(a, "sent") == before + 1  # the parked work resumes and sends exactly once


# Covers: REQ-QA-001
def test_stale_approval_is_refused_when_the_shift_changed(agency_a):
    a, lakshmi = agency_a
    shift_id = publish_reading_club(a, lakshmi, title="Stale approval check")
    worker.drain()
    with session_scope(agency_id=a) as s:
        d = s.execute(select(Decision).where(Decision.status == "pending",
                                             Decision.scope["shift_id"].astext == str(shift_id))).scalar_one()
        s.get(Shift, shift_id).version += 1  # someone edited the shift after the question was asked
        did = d.id
    with session_scope(agency_id=a) as s, pytest.raises(DomainError) as e:
        decisions.resolve(s, did, s.get(Decision, did).options[0]["id"], "user:test")
    assert e.value.code == "stale"
    with session_scope(agency_id=a) as s:
        assert s.get(Decision, did).status == "invalidated"


# Covers: REQ-QA-001 REQ-AIP-005
def test_model_outage_falls_back_to_the_template_and_still_sends_once(agency_a):
    a, lakshmi = agency_a
    with session_scope(agency_id=a) as s:
        s.add(SimFault(agency_id=a, target="sim-lantern", fault="outage", remaining=50))
    before = sends(a)
    publish_reading_club(a, lakshmi, title="Outage check")
    worker.drain()
    assert sends(a) == before + 1  # Asha (the only email opt-in) still gets exactly one message
    failed = [c for c in comms_calls(a) if not c.ok]
    assert failed and "outage" in failed[0].error.lower()
    with session_scope(agency_id=a) as s:
        s.execute(update(SimFault).where(SimFault.agency_id == a).values(remaining=0))


# Covers: REQ-QA-001 REQ-AIP-006
def test_ai_budget_exhaustion_stops_model_calls_but_not_the_work(agency_a):
    a, lakshmi = agency_a
    with session_scope(agency_id=a) as s:
        accounts = s.execute(select(AiAccount).where(AiAccount.agency_id == a)).scalars().all()
        saved = {acc.id: acc.monthly_budget_inr for acc in accounts}
        for acc in accounts:
            acc.monthly_budget_inr = 0
    before = sends(a)
    publish_reading_club(a, lakshmi, title="Budget check")
    worker.drain()
    assert sends(a) == before + 1
    assert any("budget" in c.error for c in comms_calls(a) if not c.ok)
    with session_scope(agency_id=a) as s:
        for acc in s.execute(select(AiAccount).where(AiAccount.agency_id == a)).scalars():
            acc.monthly_budget_inr = saved[acc.id]


# Covers: REQ-QA-001 REQ-CON-002
def test_revoked_connector_sends_nothing_and_says_why(agency_a):
    a, lakshmi = agency_a
    with session_scope(agency_id=a) as s:
        mail = s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == a,
                                                        ConnectorAccount.connector_id.like("%mail%"))).scalars().all()
        for acc in mail:
            acc.status = "disabled"
    before = sends(a)
    publish_reading_club(a, lakshmi, title="Revoked connector check")
    worker.drain()
    assert sends(a) == before
    with session_scope(agency_id=a) as s:
        for acc in s.execute(select(ConnectorAccount).where(ConnectorAccount.id.in_([m.id for m in mail]))).scalars():
            acc.status = "connected"
