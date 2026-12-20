"""Integration: failures stop after their limit and wait in dead-letter review; replay never duplicates
(ADR-003, ADR-012, REQ-REL-002)."""

import uuid

import pytest
from sqlalchemy import select, text

from app.db import session_scope
from app.engine import deadletter, outbox
from app.models import AuditEvent, LaneTask, Outbox, SimFault, SimRecord

from ..helpers import ids


def queue(agency, user, key):
    with session_scope(agency_id=agency) as s:
        acc = s.execute(text("select id from connector_accounts where connector_id='sim-mail'")).scalar()
        s.add(Outbox(agency_id=agency, connector_id="sim-mail", action="send_message", account_id=acc,
                     idempotency_key=key, subject_user_id=user,
                     payload={"to_user": str(user), "subject": "Saturday", "body": "Can you help?"}))


def force_dead(agency, key):
    with session_scope(agency_id=agency) as s:
        ob = s.execute(select(Outbox).where(Outbox.idempotency_key == key)).scalar_one()
        ob.status, ob.attempts, ob.last_error = "dead", outbox.MAX_ATTEMPTS, "Gave up after 5 attempts: down."
        return ob.id


# Covers: REQ-REL-002
def test_outbox_that_keeps_failing_lands_in_dead_letter():
    users, ag, _ = ids()
    a, asha = ag["malnad-learning"], users["asha"]
    queue(a, asha, "dl:fail:1")
    with session_scope(agency_id=a) as s:  # the simulated mail provider is down for every attempt
        s.add(SimFault(agency_id=a, target="sim-mail", fault="outage", remaining=outbox.MAX_ATTEMPTS))
    for _ in range(outbox.MAX_ATTEMPTS):
        with session_scope(bypass_rls=True) as s:
            s.execute(text("update outbox set next_attempt_at = null where idempotency_key = 'dl:fail:1'"))
        outbox.dispatch_one()
    with session_scope(agency_id=a) as s:
        ob = s.execute(select(Outbox).where(Outbox.idempotency_key == "dl:fail:1")).scalar_one()
        assert ob.status == "dead" and ob.attempts == outbox.MAX_ATTEMPTS
        listed = deadletter.items(s)
        assert any(i["kind"] == "outbox" and i["id"] == str(ob.id) for i in listed)
    with session_scope(agency_id=ag["tunga-digital"]) as s:  # another NGO never sees it
        assert all(i["id"] != str(ob.id) for i in deadletter.items(s))


# Covers: REQ-REL-002 REQ-REL-003
def test_replay_reconciles_first_so_a_delivered_action_is_not_sent_twice():
    users, ag, _ = ids()
    a, asha = ag["malnad-learning"], users["asha"]
    queue(a, asha, "dl:replay:1")
    assert outbox.dispatch_one()  # delivered for real (simulated provider has a record)
    ob_id = force_dead(a, "dl:replay:1")  # ...but our side lost track of it, receipt included
    with session_scope(bypass_rls=True) as s:
        s.execute(text("delete from action_receipts where outbox_id = :i"), {"i": ob_id})
    with session_scope(agency_id=a) as s:
        deadletter.replay(s, "outbox", ob_id, "Lakshmi Hegde")
    assert outbox.dispatch_one()
    with session_scope(agency_id=a) as s:
        ob = s.get(Outbox, ob_id)
        assert ob.status == "sent"
        assert len(s.execute(select(SimRecord).where(SimRecord.idempotency_key == "dl:replay:1")).all()) == 1
        assert s.execute(select(AuditEvent).where(AuditEvent.action == "deadletter.replay.outbox")).first()


# Covers: REQ-REL-002 REQ-REL-003
def test_replay_with_a_receipt_closes_it_without_sending():
    users, ag, _ = ids()
    a, asha = ag["malnad-learning"], users["asha"]
    queue(a, asha, "dl:receipt:1")
    assert outbox.dispatch_one()
    ob_id = force_dead(a, "dl:receipt:1")
    with session_scope(agency_id=a) as s:
        deadletter.replay(s, "outbox", ob_id, "Lakshmi Hegde")
    with session_scope(agency_id=a) as s:
        assert s.get(Outbox, ob_id).status == "sent"
        assert len(s.execute(select(SimRecord).where(SimRecord.idempotency_key == "dl:receipt:1")).all()) == 1


# Covers: REQ-REL-002
def test_replay_limit_and_discard():
    users, ag, _ = ids()
    a, asha = ag["malnad-learning"], users["asha"]
    queue(a, asha, "dl:limit:1")
    ob_id = force_dead(a, "dl:limit:1")
    with session_scope(agency_id=a) as s:
        ob = s.get(Outbox, ob_id)
        ob.result = {"replays": deadletter.MAX_REPLAYS}
    with session_scope(agency_id=a) as s:
        with pytest.raises(deadletter.DeadLetterError, match="discard it instead"):
            deadletter.replay(s, "outbox", ob_id, "Lakshmi")
        deadletter.discard(s, "outbox", ob_id, "Lakshmi", reason="volunteer left")
        assert s.get(Outbox, ob_id).status == "cancelled"
        with pytest.raises(deadletter.DeadLetterError, match="not waiting"):
            deadletter.discard(s, "outbox", ob_id, "Lakshmi")


# Covers: REQ-REL-002
def test_failed_lane_task_is_listed_and_replayed_with_a_fresh_retry_budget():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        t = LaneTask(scope="agency", agency_id=a, key="no_such_lane", dedupe_key=f"dl:{uuid.uuid4()}",
                     lane="communications", objective="A lane that always fails", status="pending", max_attempts=1,
                     next_wake_at=s.execute(text("select now() - interval '1 minute'")).scalar())
        s.add(t)
        s.flush()
        task_id = t.id
    with session_scope(agency_id=a) as s:
        t = s.get(LaneTask, task_id)
        t.attempt, t.status, t.last_error = 1, "failed", "KeyError: 'no_such_lane'"
    with session_scope(agency_id=a) as s:
        assert any(i["kind"] == "task" and i["id"] == str(task_id) for i in deadletter.items(s))
        r = deadletter.replay(s, "task", task_id, "Lakshmi")
        assert r["replays"] == 1
        t = s.get(LaneTask, task_id)
        assert t.status == "pending" and t.attempt == 0 and t.next_wake_at is not None
