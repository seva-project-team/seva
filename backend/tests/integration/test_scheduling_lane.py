"""Integration: the scheduling lane books each staffed shift on the NGO calendar and only reports the time
as confirmed once the provider's receipt exists."""

from sqlalchemy import select, text

from app import worker
from app.db import session_scope
from app.engine import booking, outbox
from app.models import LaneTask, Shift, SimFault, SimRecord

from ..helpers import ids
from .test_workflow import publish_reading_club


def booking_of(agency, shift_id):
    with session_scope(agency_id=agency) as s:
        return booking.status(s, s.get(Shift, shift_id))


def task_of(agency, shift_id):
    with session_scope(agency_id=agency) as s:
        return s.execute(select(LaneTask).where(LaneTask.key == "schedule", LaneTask.input["shift_id"].astext ==
                                                str(shift_id))).scalar_one()


# Covers: REQ-AGT-011
def test_booking_is_confirmed_only_with_the_receipt():
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    shift_id = publish_reading_club(a, users["lakshmi"], title="Calendar check circle")
    worker.tick()  # lanes run; the outbox has not delivered yet
    with session_scope(bypass_rls=True) as s:  # make sure nothing was delivered in this tick
        s.execute(text("update outbox set status='pending' where idempotency_key like 'cal:%' and status='sent'"))
        s.execute(text("delete from action_receipts where outbox_id in "
                       "(select id from outbox where idempotency_key like 'cal:%')"))
    assert booking_of(a, shift_id)["state"] == "proposed"
    worker.drain()
    st = booking_of(a, shift_id)
    assert st["state"] == "confirmed" and st["provider_ref"].startswith("cal")
    t = task_of(a, shift_id)
    assert t.status == "completed" and any(e.get("validated") == "booking" for e in t.evidence)
    with session_scope(agency_id=a) as s:
        assert s.execute(select(SimRecord).where(SimRecord.idempotency_key == st["key"])).scalar_one()

    # a sent row whose receipt went missing is not evidence: back to "proposed"
    with session_scope(bypass_rls=True) as s:
        s.execute(text("delete from action_receipts where outbox_id = (select id from outbox where "
                       "idempotency_key = :k)"), {"k": st["key"]})
    assert booking_of(a, shift_id)["state"] == "proposed"


# Covers: REQ-AGT-011 REQ-REL-002
def test_a_calendar_outage_never_shows_the_time_as_confirmed():
    users, ag, _ = ids()
    b = ag["tunga-digital"]
    with session_scope(agency_id=b) as s:
        s.add(SimFault(agency_id=b, target="sim-calendar", fault="outage", remaining=outbox.MAX_ATTEMPTS))
    shift_id = publish_reading_club(b, users["farah"], title="Outage check circle")
    worker.tick()
    k = booking_of(b, shift_id)["key"]
    for _ in range(outbox.MAX_ATTEMPTS):
        with session_scope(bypass_rls=True) as s:
            s.execute(text("update outbox set next_attempt_at = null where idempotency_key = :k"), {"k": k})
        outbox.dispatch_one()
        assert booking_of(b, shift_id)["state"] in ("proposed", "failed")
    assert booking_of(b, shift_id)["state"] == "failed"
    worker.drain()
    assert task_of(b, shift_id).status == "waiting_human"
