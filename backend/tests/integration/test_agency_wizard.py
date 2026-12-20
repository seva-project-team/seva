"""Integration: a draft agency saved step by step resumes where its administrator left it."""

import pytest
from fastapi import HTTPException

from app.db import session_scope
from app.engine import steward
from app.engine import wizard as W
from app.models import Agency, User

from ..helpers import ids

IDENTITY = {"name": "Kudli Nature Club (fictional)", "region": "Thirthahalli", "language": "en",
            "timezone": "Asia/Kolkata", "causes": ["environment"]}


# Covers: REQ-NGO-001
def test_closing_halfway_resumes_at_the_same_step_and_submit_applies_the_policy():
    users, _, _ = ids()
    with session_scope(bypass_rls=True) as s:
        a = W.start(s, s.get(User, users["nikhil"]), IDENTITY)
        aid = a.id
        W.save_step(s, users["nikhil"], aid, "admin", {"responsible_admin": "Nikhil (fictional)",
                                                       "admin_role": "Secretary", "registration_number": "SIM-77",
                                                       "evidence_note": "Society registration certificate"})
    # a new session later: the draft is listed and resumes at "policies"
    with session_scope(bypass_rls=True) as s:
        [d] = [x for x in W.drafts(s, users["nikhil"]) if x.id == aid]
        v = W.view(d)
        assert v["step"] == "policies" and v["done"] == ["identity", "admin"]
        assert v["data"]["identity"]["region"] == "Thirthahalli" and d.timezone == "Asia/Kolkata"
        assert d.wizard["registration_number"] == "SIM-77"  # the reviewer screen reads it here
        W.save_step(s, users["nikhil"], aid, "policies", {"membership_policy": "open", "data_retention_days": 730,
                                                          "delegated": {"seva.make_offer": "ask"}})
        W.run_test(s, users["nikhil"], aid)
        a = s.get(Agency, aid)
        assert a.wizard["test"]["passed"] and W.missing(a.wizard) == []
        W.apply_policy(s, a)
        pol = steward.current_policy(s, aid)
        assert pol.version == 1 and pol.actions["seva.make_offer"]["mode"] == "ask"
        assert pol.rules["data_retention_days"] == 730 and pol.created_by == "registration wizard"


# Covers: REQ-NGO-001
def test_changing_policies_invalidates_the_test_and_others_cannot_edit():
    users, ag, _ = ids()
    with session_scope(bypass_rls=True) as s:
        aid = W.start(s, s.get(User, users["nikhil"]), {**IDENTITY, "name": "Second Draft (fictional)"}).id
        W.save_step(s, users["nikhil"], aid, "policies", {})
        W.run_test(s, users["nikhil"], aid)
        assert "test" in s.get(Agency, aid).wizard["done"]
        W.save_step(s, users["nikhil"], aid, "policies", {"membership_policy": "open"})
        assert "test" not in s.get(Agency, aid).wizard["done"]
        with pytest.raises(HTTPException) as e:
            W.save_step(s, users["asha"], aid, "admin", {})
        assert e.value.status_code == 404
        with pytest.raises(HTTPException) as e:  # an active agency is not a draft
            W.save_step(s, users["lakshmi"], ag["malnad-learning"], "identity", IDENTITY)
        assert e.value.status_code == 409
