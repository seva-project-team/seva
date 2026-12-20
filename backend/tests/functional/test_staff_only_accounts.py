"""Functional: staff-only accounts (NGO admins, coordinators without a volunteer profile, the platform reviewer)
use personal pages without server errors (issue #42, REQ-IDN-004, REQ-PRV-007)."""

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select

from app.api import personal
from app.db import session_scope
from app.models import Agency, Shift, User, VolunteerProfile

from .test_api import H, client_for

STAFF_ONLY = ["lakshmi@seva.demo", "farah@seva.demo", "reviewer@seva.demo"]
PATHLESS_GETS = sorted(r.path for router in (personal.router, personal.public) for r in router.routes
                       if isinstance(r, APIRoute) and "GET" in r.methods and "{" not in r.path)


def test_the_staff_accounts_really_have_no_volunteer_profile():
    with session_scope(bypass_rls=True) as s:
        for email in STAFF_ONLY:
            uid = s.execute(select(User.id).where(User.email == email)).scalar_one()
            assert s.get(VolunteerProfile, uid) is None, email


# Covers: REQ-IDN-004
@pytest.mark.parametrize("email", STAFF_ONLY)
def test_every_personal_page_answers_without_a_server_error(email):
    c = client_for(email)
    assert PATHLESS_GETS and "/api/me/profile" in PATHLESS_GETS and "/api/me/discover" in PATHLESS_GETS
    broken = {p: c.get(p).status_code for p in PATHLESS_GETS if c.get(p).status_code >= 500}
    assert broken == {}


# Covers: REQ-IDN-004
def test_profile_says_there_is_none_and_writes_are_refused_with_a_reason():
    c = client_for("lakshmi@seva.demo")
    assert c.get("/api/me/profile").json() == {"has_profile": False, "message": personal.NO_PROFILE}
    r = c.put("/api/me/profile", headers=H, json={"display_name": "Lakshmi", "skills": [], "languages": [],
                                                  "causes": [], "locality": "", "remote_ok": False,
                                                  "availability": [], "weekly_hour_limit": 0,
                                                  "discoverable": False})
    assert r.status_code == 409 and "NGO work only" in r.json()["detail"]
    assert c.put("/api/me/assistant", headers=H, json={"mode": "discover_only"}).status_code == 409
    assert c.get("/api/me/assistant").json()["has_profile"] is False
    assert c.get("/api/me/share-preview").json()["fields"] == {}
    with session_scope(bypass_rls=True) as s:
        b = s.execute(select(Agency.id).where(Agency.slug == "tunga-digital")).scalar_one()
        shift = s.execute(select(Shift.id).where(Shift.agency_id == b)).scalars().first()
    assert c.post(f"/api/organizations/{b}/join", headers=H, json={}).status_code == 409
    assert c.post(f"/api/shifts/{shift}/apply", headers=H, json={}).status_code in (404, 409)


# Covers: REQ-IDN-004
def test_discover_still_lists_open_work_for_a_staff_only_account():
    c = client_for("farah@seva.demo")
    r = c.get("/api/me/discover")
    assert r.status_code == 200 and isinstance(r.json(), list)
    assert all(x["why"] == [] for x in r.json())  # nothing to match on, so no personal reasons


# Covers: REQ-IDN-004
def test_volunteers_are_unchanged():
    asha = client_for("asha@seva.demo")
    p = asha.get("/api/me/profile").json()
    assert p["has_profile"] is True and p["display_name"]
    body = {k: p[k] for k in ("display_name", "skills", "languages", "causes", "locality", "remote_ok",
                              "availability", "weekly_hour_limit", "discoverable")}
    assert asha.put("/api/me/profile", headers=H, json={**body, "locality": "Shivamogga"}).json()["locality"] == \
        "Shivamogga"
    assert any(x["why"] for x in asha.get("/api/me/discover").json())
