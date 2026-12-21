"""Integration: the NGO discovery agent on real PostgreSQL (REQ-NGO-006, ADR-025, ADR-031).
Nothing goes out without a reviewer's approval, a "no" is final, and only platform code sees the tables."""

import pytest
from sqlalchemy import select

from app.db import session_scope
from app.domain import discovery as D
from app.engine import discovery, wizard
from app.models import AuditEvent, DoNotContact, NgoProspect, User

BASE = "http://seva.test"


@pytest.fixture(scope="module")
def first_run(fresh_db):
    with session_scope(bypass_rls=True) as s:
        return discovery.run(s, "reviewer:test")


def _token(sent: dict) -> str:
    return sent["link"].rsplit("/", 1)[1]


# Covers: REQ-NGO-006
def test_a_run_drafts_proposals_and_sends_nothing(first_run):
    assert first_run["proposed"], "the demo registry should yield proposals"
    names = {p["name"] for p in first_run["proposed"]}
    skipped = {k["name"]: k["reason"] for k in first_run["skipped"]}
    malnad = "Malnad Learning Trust (fictional)"
    assert malnad not in names and skipped[malnad] == "Already on Seva."
    assert skipped["Tunga Animal Shelter (fictional)"].startswith("Its registry entry says")
    with session_scope(bypass_rls=True) as s:
        rows = s.execute(select(NgoProspect)).scalars().all()
        assert rows and all(p.status == "proposed" and p.sent_at is None and p.sent_message == "" for p in rows)
        assert all("@" not in p.draft for p in rows)
    with session_scope(bypass_rls=True) as s:  # a second run proposes nobody twice
        again = discovery.run(s, "reviewer:test")
    assert not {p["registry_id"] for p in again["proposed"]} & {p["registry_id"] for p in first_run["proposed"]}


# Covers: REQ-NGO-006
def test_approval_is_the_only_send_and_is_simulated_and_audited(first_run):
    pid = first_run["proposed"][0]["id"]
    with session_scope(bypass_rls=True) as s:
        sent = discovery.approve(s, pid, "reviewer:Priya", BASE)
    assert sent["status"] == "sent" and sent["link"].startswith(f"{BASE}/ngo-invite/")
    assert sent["sent_message"].endswith(sent["link"])
    with session_scope(bypass_rls=True) as s:
        with pytest.raises(D.DiscoveryError):
            discovery.approve(s, pid, "reviewer:Priya", BASE)  # already sent
        ev = s.execute(select(AuditEvent).where(AuditEvent.action == "discovery.send_simulated")).scalars().all()
        assert ev and ev[-1].details["simulated"] is True and ev[-1].actor == "reviewer:Priya"


# Covers: REQ-NGO-006
def test_a_no_from_the_link_is_final(first_run):
    pid = first_run["proposed"][1]["id"]
    with session_scope(bypass_rls=True) as s:
        token = _token(discovery.approve(s, pid, "reviewer:Priya", BASE))
    with session_scope(bypass_rls=True) as s:
        view = discovery.invite_view(s, token)
        assert view["status"] == "open" and "contact" not in view
        discovery.decline(s, token, "Not now")
    with session_scope(bypass_rls=True) as s:
        assert discovery.invite_view(s, token) == {"status": "declined"}
        p = s.get(NgoProspect, pid)
        assert s.execute(select(DoNotContact).where(DoNotContact.registry_id == p.registry_id)).scalar_one()
        # even without the earlier proposal, the agent would skip this organization from now on
        entry = next(e for e in D.load_registry() if e.registry_id == p.registry_id)
        ids, hashes = discovery._dnc(s)
        why = D.exclusion(entry, today=entry.updated, on_seva=set(), dnc_ids=ids, dnc_hashes=hashes, proposed=set())
        assert why.startswith("Asked not to be contacted")


# Covers: REQ-NGO-006
def test_yes_starts_a_prefilled_registration(first_run):
    pid = first_run["proposed"][2]["id"]
    with session_scope(bypass_rls=True) as s:
        token = _token(discovery.approve(s, pid, "reviewer:Priya", BASE))
    with session_scope(bypass_rls=True) as s:
        nikhil = s.execute(select(User).where(User.email == "nikhil@seva.demo")).scalar_one()
        view = discovery.invite_view(s, token)
        a = wizard.start(s, nikhil, {"name": view["name"], "region": view["district"], "causes": view["causes"]})
        discovery.link_registration(s, token, a, f"user:{nikhil.id}")
        assert wizard.view(a)["prefill"]["registration_number"] == s.get(NgoProspect, pid).registry_id
        assert a.state == "draft"  # the reviewer still checks it like any registration
    with session_scope(bypass_rls=True) as s:
        assert s.get(NgoProspect, pid).status == "registering"
        with pytest.raises(D.DiscoveryError):
            discovery.link_registration(s, token, a, "user:again")


# Covers: REQ-NGO-006
def test_daily_limit_and_platform_only_tables(first_run, monkeypatch):
    monkeypatch.setattr(D, "DAILY_SEND_LIMIT", 0)
    with session_scope(bypass_rls=True) as s:
        p = NgoProspect(registry_id="FIC-TEST-1", name="Test Group (fictional)", contact="t@test.example.org",
                        draft=D.draft(D.load_registry()[0], "education"))
        s.add(p)
        s.flush()
        left = p.id
        with pytest.raises(D.DiscoveryError, match="limit"):
            discovery.approve(s, left, "reviewer:Priya", BASE)
    with session_scope() as s:  # a normal app session (no bypass) sees no rows
        assert s.execute(select(NgoProspect)).first() is None
        assert s.execute(select(DoNotContact)).first() is None
