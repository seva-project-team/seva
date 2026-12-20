"""Integration: the outcome store fed by real runs, its isolation and append-only rule, and the metrics
computed from it (ADR-030, REQ-LRN-001, REQ-LRN-011)."""

import uuid

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import ProgrammingError

from app import worker
from app.clock import advance
from app.config import get_settings
from app.db import session_scope
from app.domain import placement as P
from app.engine import metrics, outcomes, skills, steward
from app.models import Commitment, Offer, OutcomeSignal, PolicyVersion

from ..helpers import ids
from .test_workflow import publish_reading_club


@pytest.fixture(scope="module")
def run():
    """One staffing run in NGO A: offers, an email, one accept, one decline, attendance and a correction."""
    users, ag, _ = ids()
    a = ag["malnad-learning"]
    with session_scope(agency_id=a) as s:
        cur = steward.current_policy(s, a)
        s.add(PolicyVersion(agency_id=a, version=cur.version + 1, actions=cur.actions, created_by="test",
                            rules={**cur.rules, "quiet_hours_ist": [], "max_messages_per_volunteer_per_day": 50}))
    shift_id = publish_reading_club(a, users["lakshmi"], capacity=3, title="Outcome circle")
    worker.drain()
    with session_scope(agency_id=a) as s:
        offers = {o.user_id: o.id for o in s.execute(select(Offer).where(Offer.shift_id == shift_id)).scalars()}
    asha, other = users["asha"], next(u for u in offers if u != users["asha"])
    with session_scope(agency_id=a, user_id=asha) as s:
        P.accept_offer(s, asha, offers[asha])
    with session_scope(agency_id=a, user_id=other) as s:
        P.decline_offer(s, other, offers[other])
    worker.drain()
    with session_scope(bypass_rls=True) as s:
        advance(s, 8 * 24 * 3600)  # after the Saturday shift
    lakshmi = P.Actor(f"user:{users['lakshmi']}", users["lakshmi"])
    with session_scope(agency_id=a, user_id=users["lakshmi"]) as s:
        c = s.execute(select(Commitment).where(Commitment.shift_id == shift_id, Commitment.user_id == asha)
                      ).scalar_one()
        P.verify_attendance(s, c.id, True, lakshmi)
    with session_scope(agency_id=a, user_id=users["lakshmi"]) as s:
        P.verify_attendance(s, c.id, True, lakshmi, minutes=60)  # hours corrected
    return {"a": a, "b": ag["tunga-digital"], "shift": shift_id, "offers": offers, "asha": asha, "other": other}


# Covers: REQ-LRN-001
def test_a_completed_run_leaves_its_outcome_signals(run):
    with session_scope(agency_id=run["a"]) as s:
        rows = s.execute(select(OutcomeSignal).where(OutcomeSignal.agency_id == run["a"])).scalars().all()
        by = {}
        for r in rows:
            by.setdefault(r.signal, []).append(r)
        for signal in ("offer_made", "message_queued", "offer_accepted", "offer_declined", "attended",
                       "hours_corrected", "latency_ms", "cost_inr"):
            assert signal in by, signal
        msg = by["message_queued"][0]
        assert msg.skill_id == "volunteer_invitation" and msg.skill_version >= 1 and msg.run_id and msg.lane
        accepted = next(r for r in by["offer_accepted"] if r.subject == f"offer:{run['offers'][run['asha']]}")
        assert accepted.run_id == msg.run_id and accepted.skill_id == "volunteer_invitation"  # credited to the message
        for r in rows:  # opaque subjects and numbers only
            assert "@" not in str(r.data) and "Asha" not in str(r.data)


# Covers: REQ-LRN-001
def test_other_agencies_and_steward_refusals_and_suggestions_are_recorded(run):
    a = run["a"]
    with session_scope(agency_id=a) as s:
        sug = skills.suggest(s, a, "thank_you", {
            "en": "Thank you for \"{title}\"! {agency} recorded {hours} hours.",
            "kn": "\"{title}\" ಗೆ ಧನ್ಯವಾದಗಳು! {agency} {hours} ಗಂಟೆಗಳನ್ನು ದಾಖಲಿಸಿದೆ."},
            by="agent:manager", note="shorter", evidence={})
        skills.decide(s, a, sug.id, "dismiss", "Lakshmi")
        assert s.execute(select(OutcomeSignal).where(OutcomeSignal.signal == "suggestion_dismissed")).first()
    with session_scope(agency_id=run["b"]) as s:  # NGO B sees none of A's outcomes
        assert s.execute(select(OutcomeSignal).where(OutcomeSignal.agency_id == a)).first() is None
        assert all(r.agency_id == run["b"] for r in s.execute(select(OutcomeSignal)).scalars())


# Covers: REQ-LRN-001
def test_outcome_store_is_append_only_for_the_app():
    with session_scope(bypass_rls=True) as s:
        assert s.execute(select(OutcomeSignal.id)).first()
    eng = create_engine(get_settings().database_url)  # the application role, as the API and worker use it
    for sql in ("update outcome_signals set value = 0", "delete from outcome_signals"):
        with eng.connect() as c:
            c.execute(text("select set_config('app.bypass_rls', 'on', false)"))
            with pytest.raises(ProgrammingError, match="permission denied"):
                c.execute(text(sql))
            c.rollback()
    eng.dispose()


def test_duplicate_records_are_ignored(run):
    with session_scope(agency_id=run["a"]) as s:
        for _ in range(2):
            outcomes.record(s, agency_id=run["a"], signal="steward_denial", dedupe_key="dup:test",
                            data={"rule": "x"})
        assert len(s.execute(select(OutcomeSignal).where(OutcomeSignal.dedupe_key == "dup:test")).all()) == 1
        with pytest.raises(outcomes.OutcomeError, match="personal fields"):
            outcomes.record(s, agency_id=run["a"], signal="steward_denial", dedupe_key="dup:2",
                            data={"phone": "+919000000001"})


# Covers: REQ-LRN-011 REQ-LRN-012
def test_metrics_and_funnel_come_from_the_store(run):
    with session_scope(agency_id=run["a"]) as s:
        m = {x["metric"]: x for x in metrics.compute(s)}
        assert m["acceptance_rate"]["numerator"] >= 1 and m["acceptance_rate"]["denominator"] >= 3
        assert m["acceptance_rate"]["enough"] is False  # a handful of offers is not a sample
        assert m["attendance_rate"]["value"] == 1.0 and m["hours_corrections"]["value"] >= 1
        assert m["duplicate_effects"]["value"] == 0
        assert m["time_to_fill_hours"]["n"] == 0  # 1 of 3 places filled
        steps = {f["step"]: f["count"] for f in metrics.funnel(s)}
        assert steps["invited"] >= steps["replied"] >= steps["accepted"] >= steps["attended"] >= 1
        assert sum(d["offer_made"] for d in metrics.daily(s, 14)) >= 3


# Covers: REQ-LRN-011 REQ-LRN-012
def test_ab_comparison_of_two_skill_versions():
    _, ag, _ = ids()
    b = ag["tunga-digital"]
    with session_scope(agency_id=b) as s:
        for version, accepted in ((1, 45), (2, 60)):
            for i in range(100):
                subject = f"offer:{uuid.uuid4()}"
                outcomes.record(s, agency_id=b, signal="message_queued", subject=subject, skill_id="shift_reminder",
                                skill_version=version, dedupe_key=f"ab:{version}:{i}:m")
                if i < accepted:
                    outcomes.record_reply(s, agency_id=b, signal="offer_accepted", subject=subject,
                                          dedupe_key=f"ab:{version}:{i}:r")
        res = metrics.compare_skill_versions(s, "shift_reminder", 1, 2)
        assert res["verdict"] == "b_better" and res["a"]["n"] == 100 and res["b"]["successes"] == 60
        assert res["p_value"] == pytest.approx(0.0337, abs=1e-3)


# Covers: REQ-LRN-008 REQ-LRN-011
def test_platform_rollup_withholds_figures_below_five_agencies():
    assert metrics.platform_rollup("acceptance_rate", min_n=1) is None  # two demo NGOs only


# Covers: REQ-LRN-002
def test_a_reply_to_an_offer_made_before_the_window_never_pushes_a_rate_above_100_percent():
    from datetime import timedelta

    from app.clock import now
    from app.models import Agency

    with session_scope(bypass_rls=True) as s:
        a = s.execute(select(Agency.id).where(Agency.slug == "malnad-learning")).scalar_one()
        s.execute(text("update sim_clock set offset_seconds = :o where id = 1"), {"o": -40 * 86400})
        outcomes.record(s, agency_id=a, signal="offer_made", subject="offer:old", dedupe_key="win:old:made")
        s.execute(text("update sim_clock set offset_seconds = :o where id = 1"), {"o": -29 * 86400})
        outcomes.record(s, agency_id=a, signal="offer_accepted", subject="offer:old", dedupe_key="win:old:acc")
        s.execute(text("update sim_clock set offset_seconds = 0 where id = 1"))
    with session_scope(agency_id=a) as s:
        since = now(s) - timedelta(days=30)
        m = {x["metric"]: x for x in metrics.compute(s, since=since)}
        assert m["acceptance_rate"]["numerator"] <= m["acceptance_rate"]["denominator"]
        assert m["reply_rate"]["numerator"] <= m["reply_rate"]["denominator"]
