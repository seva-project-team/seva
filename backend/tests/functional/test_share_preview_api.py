"""Functional: the Privacy page's "what an organization sees" preview is the server's real sharing rule
(issue #44, REQ-PRV-001)."""

from app.domain import placement as P

from .test_api import H, client_for

FIELDS = ("display_name", "skills", "languages", "causes", "locality", "remote_ok", "availability",
          "weekly_hour_limit", "discoverable")


# Covers: REQ-PRV-001
def test_preview_is_the_default_share_and_follows_profile_changes():
    asha = client_for("asha@seva.demo")
    profile = asha.get("/api/me/profile").json()
    preview = asha.get("/api/me/share-preview").json()
    assert set(preview["fields"]) == {"display_name", "skills", "languages"}
    assert preview["fields"]["skills"] == profile["skills"]
    assert {"email", "phone", "other organizations", "calendar", "locality"} <= set(preview["never_shared"])
    body = {k: profile[k] for k in FIELDS}
    asha.put("/api/me/profile", headers=H, json={**body, "skills": ["maths", "first aid"], "locality": "Vinobanagar"})
    again = asha.get("/api/me/share-preview").json()
    assert again["fields"]["skills"] == ["maths", "first aid"]
    assert "Vinobanagar" not in str(again)  # locality is private unless the volunteer ticks it for one NGO


# Covers: REQ-PRV-001
def test_preview_uses_the_same_rule_as_joining():
    class Prof:
        display_name, skills, languages, locality = "Asha", ["maths"], ["kn"], "Vinobanagar"

    assert P.share_preview(Prof()) == {"display_name": "Asha", "skills": ["maths"], "languages": ["kn"]}
    assert set(P.share_preview(Prof(), ["display_name", "email", "locality"])) == {"display_name", "locality"}


# Covers: REQ-PRV-001
def test_a_staff_only_account_shares_nothing():
    assert client_for("lakshmi@seva.demo").get("/api/me/share-preview").json()["fields"] == {}
