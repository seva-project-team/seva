"""Functional: a person downloads their data, corrects their name, schedules and cancels deletion; after the
purge they can no longer sign in (ADR-019, REQ-PRV-007)."""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import session_scope
from app.engine import datarights
from app.main import app

from .test_api import H, client_for


def _signup():
    c = TestClient(app)
    email = f"nila-{uuid.uuid4().hex[:6]}@seva.demo"
    r = c.post("/api/auth/signup", headers=H,
               json={"name": "Nila Kamath", "email": email, "password": "fictional-pass-1", "adult_confirmed": True})
    assert r.status_code == 200, r.text
    return c, email


# Covers: REQ-PRV-007
def test_export_correct_delete_cancel_and_purge_over_http():
    c, email = _signup()
    r = c.get("/api/me/data/export", headers=H)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["account"]["email"] == email and "password_hash" not in body["account"] and body["profile"]

    assert c.put("/api/me/data/name", json={"name": "Nila  K."}, headers=H).json() == {"name": "Nila K."}
    assert c.post("/api/me/data/delete", json={"confirm": "yes"}, headers=H).status_code == 400
    st = c.post("/api/me/data/delete", json={"confirm": "DELETE"}, headers=H).json()
    assert st["purge_on"] and c.get("/api/me/data", headers=H).json()["deletion_requested_at"]
    assert c.post("/api/me/data/delete/cancel", headers=H).json()["purge_on"] is None
    assert c.post("/api/me/data/delete/cancel", headers=H).status_code == 409

    c.post("/api/me/data/delete", json={"confirm": "DELETE"}, headers=H)
    with session_scope(bypass_rls=True) as s:
        s.execute(text("update users set deletion_requested_at = now() - interval '31 days' where email = :e"),
                  {"e": email})
    with session_scope(bypass_rls=True) as s:
        assert datarights.purge_due(s) >= 1
    again = TestClient(app).post("/api/auth/login", json={"email": email, "password": "fictional-pass-1"}, headers=H)
    assert again.status_code == 401
    assert c.get("/api/me/data", headers=H).status_code == 401  # its sessions are gone


# Covers: REQ-PRV-007
def test_platform_reviewer_cannot_self_delete():
    c = client_for("reviewer@seva.demo")
    r = c.post("/api/me/data/delete", json={"confirm": "DELETE"}, headers=H)
    assert r.status_code in (400, 403)
