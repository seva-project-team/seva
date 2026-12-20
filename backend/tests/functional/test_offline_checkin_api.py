"""Functional: a check-in tapped offline syncs later, idempotently, without overwriting a newer record."""

from fastapi.testclient import TestClient

from app.clock import advance, now
from app.db import session_scope
from app.main import app

from ..helpers import ids
from ..integration.test_placement import accept, offer_for
from ..integration.test_workflow import publish_reading_club
from .test_api import H, staff

_CACHE: dict = {}


def started_shift():
    if "sid" not in _CACHE:
        _CACHE["sid"], _CACHE["at"] = _make_started_shift()
    return _CACHE["sid"], _CACHE["at"]


def _make_started_shift():
    """A shift of NGO A with Asha and Meena confirmed, and the clock moved past its start."""
    users, ag, _ = ids()
    a, lak = ag["malnad-learning"], users["lakshmi"]
    sid = publish_reading_club(a, lak, capacity=2, title="Offline check-in circle")
    for who in ("asha", "meena"):
        accept(users[who], offer_for(users[who], sid, a, lak))
    with session_scope(bypass_rls=True) as s:
        advance(s, 8 * 24 * 3600)
        return sid, now(s).isoformat()


# Covers: REQ-UIX-001
def test_offline_checkin_syncs_once_and_never_overwrites_a_newer_record():
    _, ag, _ = ids()
    sid, tapped = started_shift()
    lak = staff("lakshmi@seva.demo", ag["malnad-learning"])
    person = next(p for p in lak.get(f"/api/agency/shifts/{sid}").json()["people"]
                  if p["commitment_status"] == "confirmed")
    url = f"/api/agency/commitments/{person['commitment_id']}/attendance"

    r = lak.post(url, headers=H, json={"present": True, "minutes": 90, "offline": True, "recorded_at": tapped})
    assert r.status_code == 200, r.text
    assert r.json()["synced"] == "recorded" and r.json()["minutes"] == 90
    again = lak.post(url, headers=H, json={"present": True, "minutes": 90, "offline": True, "recorded_at": tapped})
    assert again.status_code == 200 and again.json()["synced"] == "already_recorded"  # a retried sync is a no-op

    # a second phone synced a different answer later: refused, and the record already there is kept
    late = lak.post(url, headers=H, json={"present": False, "offline": True, "recorded_at": tapped})
    assert late.status_code == 409 and late.json()["detail"]["code"] == "already_recorded"
    assert late.json()["detail"]["status"] == "present" and late.json()["detail"]["minutes"] == 90
    row = next(p for p in lak.get(f"/api/agency/shifts/{sid}").json()["people"]
               if p["commitment_id"] == person["commitment_id"])
    assert row["attendance"] == {"status": "present", "minutes": 90}
    # an online correction by a coordinator still works as before
    assert lak.post(url, headers=H, json={"present": True, "minutes": 100}).json()["minutes"] == 100


# Covers: REQ-UIX-001
def test_future_offline_time_is_refused():
    _, ag, _ = ids()
    sid, _ = started_shift()
    lak = staff("lakshmi@seva.demo", ag["malnad-learning"])
    person = next(p for p in lak.get(f"/api/agency/shifts/{sid}").json()["people"]
                  if p["commitment_status"] == "confirmed" and not p["attendance"])
    r = lak.post(f"/api/agency/commitments/{person['commitment_id']}/attendance", headers=H,
                 json={"present": True, "offline": True, "recorded_at": "2099-01-01T00:00:00+00:00"})
    assert r.status_code == 422


# Covers: REQ-UIX-001
def test_nothing_outside_the_build_folder_is_served():
    c = TestClient(app)
    for path in ("/..%2f..%2fpyproject.toml", "/%2e%2e/%2e%2e/pyproject.toml", "/../pyproject.toml"):
        assert "[project]" not in c.get(path).text
