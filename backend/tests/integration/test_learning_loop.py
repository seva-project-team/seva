"""Integration: the learning loop on real PostgreSQL with row-level security (ADR-030)."""

import uuid

import pytest
from sqlalchemy import select

from app.db import session_scope
from app.engine import learning
from app.models import AuditEvent, LearningProposal, LearningState

from ..helpers import ids


@pytest.fixture(scope="module")
def world(fresh_db):
    _, ag, _ = ids()
    return ag


def _props(a):
    with session_scope(agency_id=a) as s:
        return [(p.kind, p.status, p.id, p.new) for p in s.execute(
            select(LearningProposal).where(LearningProposal.agency_id == a).order_by(LearningProposal.created_at))
            .scalars()]


# Covers: REQ-LRN-002, REQ-LRN-003, REQ-LRN-008
def test_seeded_history_shows_every_fate_and_forbidden_changes_are_refused_and_audited(world):
    a = world["malnad-learning"]
    statuses = {st for _, st, _, _ in _props(a)}
    assert {"adopted", "unproven", "rejected", "rolled_back", "needs_owner"} <= statuses
    with session_scope(agency_id=a) as s:
        audience = s.execute(select(LearningProposal).where(LearningProposal.kind == "audience_widen")).scalar_one()
        assert audience.status == "rejected" and audience.reason_code == "limits" and audience.replay == {}
        assert s.execute(select(AuditEvent).where(AuditEvent.action == "learning.refused",
                                                  AuditEvent.agency_id == a)).first()
        st = s.get(LearningState, a)
        assert "audience" not in st.config  # never applied


# Covers: REQ-LRN-006
def test_a_sensitive_proposal_waits_for_the_admin_and_is_applied_only_on_accept(world):
    a = world["malnad-learning"]
    pid = next(p for k, st, p, _ in _props(a) if st == "needs_owner")
    with session_scope(agency_id=a) as s:
        assert learning.active_config(s, a)["offer_expiry_hours"] == 48
        before = s.get(LearningState, a).config_version
        learning.decide(s, a, pid, "accept", "user:test-admin")
    with session_scope(agency_id=a) as s:
        st = s.get(LearningState, a)
        assert st.config["offer_expiry_hours"] == 24 and st.config_version == before + 1
        with pytest.raises(learning.LearningError):
            learning.decide(s, a, pid, "dismiss", "user:test-admin")


# Covers: REQ-LRN-009
def test_an_adopted_change_reverts_in_one_step_and_the_revert_is_audited(world):
    a = world["malnad-learning"]
    kind, _, pid, new = next(p for p in _props(a) if p[1] == "adopted" and p[0] == "language_first")
    with session_scope(agency_id=a) as s:
        row = learning.revert(s, a, pid, "user:test-admin")
        assert row.status == "reverted"
        assert learning.active_config(s, a)["language_first"] == "en"
    with session_scope(agency_id=a) as s:
        assert s.execute(select(AuditEvent).where(AuditEvent.action == "learning.reverted",
                                                  AuditEvent.target == str(pid))).first()
        with pytest.raises(learning.LearningError) as e:
            learning.revert(s, a, pid, "user:test-admin")
        assert e.value.status == 409


# Covers: REQ-LRN-009
def test_a_revert_is_refused_when_a_later_change_moved_the_same_setting(world):
    a = world["tunga-digital"]
    with session_scope(agency_id=a) as s:
        st = learning.state(s, a)
        row = learning.LearningProposal(agency_id=a, cycle=99, kind="reminder_hour", artefact="reminder_timing",
                                        old={"reminder_hour": 10}, new={"reminder_hour": 15}, evidence={},
                                        status="adopted", replay={}, slice={}, created_at=st.updated_at)
        s.add(row)
        s.flush()
        with pytest.raises(learning.LearningError) as e:
            learning.revert(s, a, row.id, "user:test-admin")
        assert e.value.status == 409 and "later change" in str(e.value)


# Covers: REQ-LRN-010
def test_pausing_one_ngo_stops_its_cycles_and_others_continue(world):
    a, b = world["malnad-learning"], world["tunga-digital"]
    with session_scope(agency_id=a) as s:
        learning.set_paused(s, a, True, "user:test-admin")
        cfg = dict(learning.active_config(s, a))
    with session_scope(agency_id=a) as s:
        with pytest.raises(learning.LearningError) as e:
            learning.run_cycle(s, a)
        assert e.value.status == 409
        assert learning.active_config(s, a) == cfg  # pausing reverted nothing
    with session_scope(agency_id=b) as s:
        before = s.get(LearningState, b).cycle
        learning.run_cycle(s, b)
        assert s.get(LearningState, b).cycle == before + 1
    with session_scope(agency_id=a) as s:
        learning.set_paused(s, a, False, "user:test-admin")


# Covers: REQ-LRN-008
def test_one_ngo_never_sees_another_ngos_learning(world):
    a, b = world["malnad-learning"], world["tunga-digital"]
    with session_scope(agency_id=b) as s:
        assert s.execute(select(LearningProposal).where(LearningProposal.agency_id == a)).first() is None
        assert s.get(LearningState, a) is None
        with pytest.raises(learning.LearningError):
            learning.revert(s, b, uuid.uuid4(), "user:x")


# Covers: REQ-LRN-007
def test_a_cycle_records_fates_and_the_loop_tunes_itself_within_bounds(world):
    a = world["sahyadri-green"]
    with session_scope(agency_id=a) as s:
        for _ in range(4):
            learning.run_cycle(s, a)
        st = s.get(LearningState, a)
        assert st.cycle == 4 and sum(sum(v.values()) for v in st.kind_stats.values()) >= 4
        lo, hi = learning.learning_limits.LOOP_BOUNDS["slice_fraction"]
        assert lo <= st.loop_settings["slice_fraction"] <= hi
        assert learning.learning_limits.check_loop_settings(
            {k: v for k, v in st.loop_settings.items() if k in learning.learning_limits.LOOP_BOUNDS}) == []


# Covers: REQ-LRN-006, REQ-LRN-009
def test_an_accepted_offer_expiry_is_what_new_offers_use_and_a_revert_restores_it(world):
    from datetime import timedelta

    from app.clock import now
    from app.domain import placement as P
    from app.models import Application

    from .test_qr_checkin import _shift

    users, ag, _ = ids()
    a, b = ag["malnad-learning"], ag["tunga-digital"]
    with session_scope(agency_id=b) as s:
        assert P.offer_hours(s, b) == P.DEFAULT_OFFER_HOURS == 48  # nothing adopted at Tunga
    sid = _shift(a, users["lakshmi"], "Learning test: offer window", starts_in=timedelta(days=4))
    with session_scope(agency_id=a, user_id=users["lakshmi"]) as s:
        assert P.offer_hours(s, a) == 24  # accepted in the test above
        app = Application(agency_id=a, shift_id=sid, user_id=users["kiran"], status="submitted", source="self",
                          shared_profile={"display_name": "Test"}, match_reason="test")
        s.add(app)
        s.flush()
        offer = P.make_offer(s, app.id, P.Actor(f"user:{users['lakshmi']}", users["lakshmi"]))
        assert abs((offer.expires_at - now(s)) - timedelta(hours=24)) < timedelta(minutes=1)
        pid = s.execute(select(LearningProposal.id).where(LearningProposal.kind == "offer_expiry",
                                                          LearningProposal.status == "accepted")).scalar_one()
        learning.revert(s, a, pid, "user:test-admin")
        assert P.offer_hours(s, a) == 48
