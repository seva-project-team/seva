"""Functional: the marketplace map through HTTP (REQ-MKT-007, REQ-INS-003)."""

from fastapi.testclient import TestClient

from app.main import app

from .test_api import H, client_for


# Covers: REQ-MKT-007, REQ-INS-003
def test_map_places_public_activities_by_taluk_without_venues():
    assert TestClient(app).get("/api/map", headers=H).status_code == 401
    d = client_for("asha@seva.demo").get("/api/map", headers=H).json()
    places = {p["taluk"]: p for p in d["places"]}
    assert {"Shivamogga", "Bhadravathi", "Thirthahalli"} <= set(places)
    text = repr(d)
    assert "venue_private" not in text and "fictional)" in text  # NGO names, but no venue
    assert not any(v in text for v in ("Community hall", "Old town library", "Tunga ghat"))
    shimoga = places["Shivamogga"]["volunteers"]
    assert shimoga["count"] is None or shimoga["count"] >= 10
    assert d["min_people"] == 10 and d["taluks"]
    staff = client_for("lakshmi@seva.demo").get("/api/map", headers=H)
    assert staff.status_code == 200 and staff.json()["places"] == d["places"]
