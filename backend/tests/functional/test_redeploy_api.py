"""Functional: what a person did in the app survives the next deploy (REQ-OPS-001)."""

from fastapi.testclient import TestClient

from app import seed
from app.main import app

from .test_api import H


# Covers: REQ-OPS-001
def test_a_new_account_and_the_demo_sign_in_survive_a_redeploy():
    new = {"email": "redeploy@example.test", "password": "fictional-pass-1"}
    c = TestClient(app)
    r = c.post("/api/auth/signup", json={**new, "name": "Redeploy Tester", "adult_confirmed": True}, headers=H)
    assert r.status_code == 200, r.text
    people = c.get("/api/demo/identities").json()

    seed.run()  # what `make up` runs after migrating

    again = TestClient(app)
    assert again.post("/api/auth/login", json=new, headers=H).status_code == 200
    assert again.get("/api/me", headers=H).json()["user"]["name"] == "Redeploy Tester"
    assert again.get("/api/demo/identities").json() == people
    demo = {"email": "asha@seva.demo", "password": seed.PASSWORD}
    assert TestClient(app).post("/api/auth/login", json=demo, headers=H).status_code == 200
