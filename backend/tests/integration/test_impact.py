"""Integration: activity and impact figures from real records, and drill-downs whose counts match."""

from app.clock import advance
from app.db import session_scope
from app.domain import placement as P
from app.engine import impact

from ..helpers import ids
from .test_placement import accept, offer_for
from .test_workflow import publish_reading_club


# Covers: REQ-INS-001 REQ-INS-002
def test_fill_show_up_hours_and_drilldowns_agree():
    users, ag, _ = ids()
    a, lak = ag["malnad-learning"], users["lakshmi"]
    sid = publish_reading_club(a, lak, capacity=4, title="Impact check circle")
    c1 = accept(users["asha"], offer_for(users["asha"], sid, a, lak))
    c2 = accept(users["meena"], offer_for(users["meena"], sid, a, lak))
    with session_scope(agency_id=a) as s:
        act = next(x for x in impact.summary(s)["fill"]["activities"] if x["shift_id"] == str(sid))
        assert (act["confirmed"], act["capacity"], act["fill_rate"]) == (2, 4, 0.5)
        assert len(impact.records(s, "fill", shift_id=sid)) == 2
    with session_scope(bypass_rls=True) as s:
        advance(s, 8 * 24 * 3600)
    with session_scope(agency_id=a, user_id=lak) as s:
        who = P.Actor(f"user:{lak}", lak)
        P.verify_attendance(s, c1, True, who, 120)
        P.verify_attendance(s, c2, False, who)
    with session_scope(agency_id=a) as s:
        sm = impact.summary(s)
        assert sm["show_up"]["present"] >= 1 and sm["show_up"]["absent"] >= 1
        assert len(impact.records(s, "show_up")) == sm["show_up"]["present"] + sm["show_up"]["absent"]
        assert sm["fill"]["filled"] == len(impact.records(s, "fill"))
        month = next(m for m in sm["hours_by_month"] if m["minutes"] >= 120)
        rows = impact.records(s, "hours", month=month["month"])
        assert sum(r["minutes"] for r in rows) == month["minutes"]
        assert sm["pending_decisions"] == len(impact.records(s, "decisions"))
        assert sm["source"] == "records"
    with session_scope(agency_id=ag["tunga-digital"]) as s:  # another NGO never sees these
        assert all(x["shift_id"] != str(sid) for x in impact.summary(s)["fill"]["activities"])
