"""Functional: the demo seed gives the Passport real history through the normal verification path."""

from sqlalchemy import func, select

from app.db import session_scope
from app.models import Agency, OutcomeSignal, ServiceRecord, User

from .test_api import H, client_for, staff


def _uid(email):
    with session_scope(bypass_rls=True) as s:
        return s.execute(select(User.id).where(User.email == email)).scalar_one()


# Covers: REQ-PAS-001 REQ-PAS-005
def test_asha_has_verified_history_at_two_ngos_with_one_correction():
    p = client_for("asha@seva.demo").get("/api/me/passport").json()
    orgs = {o["organization"] for o in p["by_organization"]}
    assert {"Malnad Learning Trust (fictional)", "Sahyadri Green Collective (fictional)"} <= orgs
    assert p["total_minutes"] == sum(r["minutes"] for r in p["records"] if r["status"] == "verified")
    assert {c["name"] for c in p["by_cause"]} >= {"education", "environment"}
    corrected = [r for r in p["records"] if r["corrects"]]
    assert len(corrected) == 1 and corrected[0]["version"] == 2
    old = next(r for r in p["records"] if r["id"] == corrected[0]["corrects"])
    assert old["status"] == "superseded" and old["minutes"] != corrected[0]["minutes"]


# Covers: REQ-PAS-001 REQ-PRV-001
def test_each_ngo_sees_only_hours_it_issued_and_nikhil_has_none():
    with session_scope(bypass_rls=True) as s:
        a = s.execute(select(Agency.id).where(Agency.slug == "malnad-learning")).scalar_one()
        a_minutes = s.execute(select(func.coalesce(func.sum(ServiceRecord.verified_minutes), 0)).where(
            ServiceRecord.agency_id == a, ServiceRecord.status == "verified")).scalar()
    lakshmi = staff("lakshmi@seva.demo", a)
    assert lakshmi.get("/api/agency/hours", headers=H).json()["total_minutes"] == a_minutes > 0
    assert "Sahyadri" not in str(lakshmi.get("/api/agency/hours", headers=H).json())
    assert client_for("nikhil@seva.demo").get("/api/me/passport").json()["total_minutes"] == 0


# Covers: REQ-LRN-001
def test_history_signals_are_dated_in_the_past_and_the_funnel_stays_consistent():
    with session_scope(bypass_rls=True) as s:
        seeded = s.execute(select(OutcomeSignal).where(OutcomeSignal.dedupe_key.like("seed:%"))).scalars().all()
        assert seeded and all((s.execute(select(func.now())).scalar() - x.at).days >= 2 for x in seeded)
        n = {sig: s.execute(select(func.count(func.distinct(OutcomeSignal.subject))).where(
            OutcomeSignal.signal == sig)).scalar() for sig in ("offer_made", "offer_accepted", "attended")}
    assert n["offer_made"] >= n["offer_accepted"] >= n["attended"] > 0
    assert _uid("asha@seva.demo")
