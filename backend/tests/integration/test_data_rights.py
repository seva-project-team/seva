"""Integration: export, correction, deletion with a 30-day grace period, and the purge that keeps NGO totals
(ADR-019, REQ-PRV-007)."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select, text

from app.clock import advance, now
from app.db import session_scope
from app.domain import placement as P
from app.engine import datarights
from app.models import (
    Application,
    Commitment,
    ConsentGrant,
    Membership,
    Notification,
    Opportunity,
    ServiceRecord,
    Shift,
    User,
    VolunteerProfile,
)
from app.security import hash_password
from app.seed import next_saturday

from ..helpers import ids


def _shift(a, staff, title):
    """A published shift on the next Saturday by the *simulated* clock (which tests move forward)."""
    with session_scope(agency_id=a, user_id=staff) as s:
        sat = next_saturday(now(s))
        o = Opportunity(agency_id=a, title=title, cause="education", skills=["maths"], languages=["kn"],
                        mode="onsite", area="Shivamogga", visibility="public", offer_policy="manual")
        s.add(o)
        s.flush()
        sh = Shift(agency_id=a, opportunity_id=o.id, starts_at=sat.replace(hour=15), ends_at=sat.replace(hour=17),
                   capacity=3)
        s.add(sh)
        s.flush()
        P.publish(s, o.id, P.Actor(f"user:{staff}", staff))
        return sh.id


def _place(a, staff, u, title):
    """Self-application → coordinator offer → accept: a confirmed commitment for user u."""
    shift_id = _shift(a, staff, title)
    actor = P.Actor(f"user:{staff}", staff)
    with session_scope(agency_id=a, user_id=staff) as s:
        app = Application(agency_id=a, shift_id=shift_id, user_id=u, status="submitted", source="self",
                          shared_profile={"display_name": "Tara S", "languages": ["kn"]}, match_reason="test")
        s.add(app)
        s.flush()
        offer = P.make_offer(s, app.id, actor)
        offer_id = offer.id
    with session_scope(agency_id=a, user_id=u) as s:
        P.accept_offer(s, u, offer_id)
    with session_scope(agency_id=a) as s:
        return s.execute(select(Commitment.id).where(Commitment.shift_id == shift_id, Commitment.user_id == u)
                         ).scalar_one()


@pytest.fixture(scope="module")
def tara():
    """A fictional volunteer with verified hours at NGO A and one future commitment."""
    users, ag, _ = ids()
    a, lakshmi = ag["malnad-learning"], users["lakshmi"]
    with session_scope(bypass_rls=True) as s:
        u = User(email=f"tara-{uuid.uuid4().hex[:6]}@seva.demo", name="Tara Shetty", password_hash=hash_password("x"),
                 email_verified=True, is_demo=True, phone=f"+9190{uuid.uuid4().int % 10**8:08d}", phone_verified=True)
        s.add(u)
        s.flush()
        uid = u.id
        s.add(VolunteerProfile(user_id=uid, display_name="Tara S", languages=["kn"], discoverable=True))
        s.add(Membership(user_id=uid, agency_id=a, roles=["volunteer"], status="active",
                         shared_profile={"display_name": "Tara S"}))
        s.add(ConsentGrant(user_id=uid, agency_id=a, purpose="contact", channel="email"))
        s.add(Notification(user_id=uid, kind="info", title="Welcome", body="Hello Tara", dedupe_key=f"t:{uid}"))
    past = _place(a, lakshmi, uid, "Data rights circle 1")
    with session_scope(bypass_rls=True) as s:
        advance(s, 8 * 24 * 3600)
    with session_scope(agency_id=a, user_id=lakshmi) as s:
        P.verify_attendance(s, past, True, P.Actor(f"user:{lakshmi}", lakshmi))
    future = _place(a, lakshmi, uid, "Data rights circle 2")
    return {"a": a, "u": uid, "past": past, "future": future}


def _total(a):
    with session_scope(agency_id=a) as s:
        return P.verified_minutes_total(s)


# Covers: REQ-PRV-007
def test_export_has_everything_of_theirs_and_no_secrets(tara):
    with session_scope(user_id=tara["u"]) as s:
        out = datarights.export(s, s.get(User, tara["u"]))
    assert out["format"] == "seva-export-v1" and out["account"]["name"] == "Tara Shetty"
    assert "password_hash" not in out["account"]
    assert len(out["service_records"]) == 1 and len(out["commitments"]) == 2
    assert out["profile"][0]["display_name"] == "Tara S" and out["consents"] and out["notifications"]
    assert all(r["user_id"] == str(tara["u"]) for k in ("applications", "offers", "memberships") for r in out[k])


# Covers: REQ-PRV-007
def test_correction_and_cancelled_deletion(tara):
    with session_scope(user_id=tara["u"]) as s:
        u = s.get(User, tara["u"])
        datarights.correct_name(s, u, "  Tara   Shetty  ")
        assert u.name == "Tara Shetty"
        with pytest.raises(datarights.DataRightsError):
            datarights.correct_name(s, u, "   ")
        st = datarights.request_deletion(s, u)
        assert st["purge_on"] and not s.get(VolunteerProfile, tara["u"]).discoverable
        assert datarights.cancel_deletion(s, u)["deletion_requested_at"] is None
        with pytest.raises(datarights.DataRightsError, match="No deletion"):
            datarights.cancel_deletion(s, u)
    with session_scope(bypass_rls=True) as s:
        assert tara["u"] not in datarights.due(s)


# Covers: REQ-PRV-007
def test_purge_after_30_days_erases_the_person_and_keeps_ngo_totals(tara):
    a, uid = tara["a"], tara["u"]
    before = _total(a)
    assert before > 0
    with session_scope(user_id=uid) as s:
        datarights.request_deletion(s, s.get(User, uid))
    with session_scope(bypass_rls=True) as s:
        assert uid not in datarights.due(s)  # still in the grace period: nothing happens
        s.execute(text("update users set deletion_requested_at = now() - interval '31 days' where id = :u"),
                  {"u": uid})
    with session_scope(bypass_rls=True) as s:
        assert datarights.purge_due(s) >= 1
    with session_scope(bypass_rls=True) as s:
        u = s.get(User, uid)
        assert u.purged_at and u.name == datarights.DELETED_NAME and u.email is None and u.phone is None
        for model in (VolunteerProfile, ConsentGrant, Notification):
            col = model.user_id
            assert s.execute(select(model).where(col == uid)).first() is None, model.__name__
        m = s.execute(select(Membership).where(Membership.user_id == uid)).scalar_one()
        assert m.status == "left" and m.shared_profile == {"display_name": datarights.DELETED_NAME}
        apps = s.execute(select(Application).where(Application.user_id == uid)).scalars().all()
        assert all(x.shared_profile == {"display_name": datarights.DELETED_NAME} for x in apps)
        assert s.get(Commitment, tara["future"]).status == "cancelled"
        past = s.execute(select(Shift).join(Commitment, Commitment.shift_id == Shift.id)
                         .where(Commitment.id == tara["past"])).scalar_one()
        assert s.execute(text("select sched_is_free(:u, :a, :b)"),
                         {"u": uid, "a": past.starts_at, "b": past.ends_at}).scalar()  # calendar released
        assert s.get(Commitment, tara["past"]).status != "cancelled"
        assert s.execute(select(ServiceRecord).where(ServiceRecord.user_id == uid)).first() is not None
        assert s.execute(text("select 1 from audit_events where action = 'account.purged' and target = :t"),
                         {"t": str(uid)}).first()
    assert _total(a) == before  # NGO totals unchanged
    with session_scope(bypass_rls=True) as s:
        assert datarights.purge(s, uid) == {"purged": False}  # idempotent


def test_purge_window_is_thirty_days():
    assert datarights.PURGE_AFTER == timedelta(days=30)
