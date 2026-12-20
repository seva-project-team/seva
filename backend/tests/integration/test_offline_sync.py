"""Integration: the offline sync rule against real attendance records."""

import pytest

from app.clock import advance, now
from app.db import session_scope
from app.domain import placement as P
from app.engine import offline

from ..helpers import ids
from .test_placement import accept, offer_for
from .test_workflow import publish_reading_club


# Covers: REQ-UIX-001
def test_late_sync_records_once_then_is_a_no_op_and_never_overwrites():
    users, ag, _ = ids()
    a, lak = ag["malnad-learning"], users["lakshmi"]
    sid = publish_reading_club(a, lak, capacity=1, title="Offline sync circle")
    cid = accept(users["asha"], offer_for(users["asha"], sid, a, lak))
    with session_scope(bypass_rls=True) as s:
        advance(s, 8 * 24 * 3600)
    with session_scope(agency_id=a, user_id=lak) as s:
        tapped = now(s)
        assert offline.check(s, cid, True, 90, tapped) is None  # nothing yet: record it
        P.verify_attendance(s, cid, True, P.Actor(f"user:{lak}", lak), 90)
    with session_scope(agency_id=a, user_id=lak) as s:
        assert offline.check(s, cid, True, 90, tapped).minutes == 90  # retried sync: no-op
        assert offline.check(s, cid, True, None, tapped) is not None  # "present" without minutes matches too
        with pytest.raises(offline.AlreadyRecorded) as e:
            offline.check(s, cid, False, None, tapped)
        assert (e.value.status, e.value.minutes) == ("present", 90)
        with pytest.raises(ValueError):
            offline.check(s, cid, True, 90, now(s) + offline.FUTURE_SLACK * 2)
