"""Integration: a parsed Kannada goal, once confirmed, becomes a published activity and starts a staffing run."""

from datetime import datetime

from sqlalchemy import select

from app import worker
from app.clock import now
from app.db import session_scope
from app.domain import placement as P
from app.engine.goal import parse
from app.models import Opportunity, Shift, WorkflowRun

from ..helpers import ids


# Covers: REQ-UIX-005
def test_confirmed_goal_publishes_and_starts_the_agent():
    users, ag, _ = ids()
    a, lak = ag["malnad-learning"], users["lakshmi"]
    with session_scope(agency_id=a, user_id=lak) as s:
        r = parse("ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 9 ರಿಂದ 11 ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಗಣಿತ ಪಾಠಕ್ಕೆ 2 ಸ್ವಯಂಸೇವಕರು", now(s))
        g = r["draft"]
        assert r["missing"] == [] and datetime.fromisoformat(g["starts_at"]) > now(s)  # relative to the sim clock
        g["title"] = "ಶನಿವಾರ ಗಣಿತ ಪಾಠ (edited)"  # the coordinator edits before anything is created
        o = Opportunity(agency_id=a, created_by=lak, status="draft", title=g["title"], description=g["description"],
                        cause=g["cause"], skills=g["skills"], languages=g["languages"], mode=g["mode"], area=g["area"])
        s.add(o)
        s.flush()
        s.add(Shift(agency_id=a, opportunity_id=o.id, starts_at=datetime.fromisoformat(g["starts_at"]),
                    ends_at=datetime.fromisoformat(g["ends_at"]), capacity=g["capacity"]))
        s.flush()
        P.publish(s, o.id, P.Actor(f"user:{lak}", lak))
        oid = o.id
    worker.drain()
    with session_scope(agency_id=a) as s:
        sh = s.execute(select(Shift).where(Shift.opportunity_id == oid)).scalar_one()
        assert sh.capacity == 2 and s.get(Opportunity, oid).languages == ["kn"]
        assert s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == sh.id)).scalar_one()
