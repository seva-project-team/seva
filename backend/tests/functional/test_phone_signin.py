"""Phone number + one-time code sign-in over HTTP (simulated SMS)."""

from fastapi.testclient import TestClient

from app.main import app

H = {"X-Seva": "1"}
NEW = "+91 87654 32109"


def _code(c, phone):
    r = c.post("/api/auth/otp/request", json={"phone": phone}, headers=H)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["simulated"] is True and body["sent_to"].endswith(phone[-4:])
    return body["demo_code"]


# Covers: REQ-IDN-002 REQ-IDN-004
def test_new_visitor_signs_up_with_phone_and_reaches_my_space_with_no_ngo():
    c = TestClient(app)
    code = _code(c, NEW)
    # first try without a name: the number is new, so the app asks for a name and keeps the code valid
    r = c.post("/api/auth/otp/verify", json={"phone": NEW, "code": code}, headers=H)
    assert r.status_code == 200 and r.json() == {"ok": False, "needs_profile": True}
    r = c.post("/api/auth/otp/verify", json={"phone": NEW, "code": code, "name": "Divya Rao",
                                             "adult_confirmed": True}, headers=H)
    assert r.status_code == 200, r.text
    me = c.get("/api/me").json()
    assert me["user"]["name"] == "Divya Rao" and me["user"]["email"] is None
    assert me["user"]["phone"] == "+91 ••••••2109"
    assert me["workspace"] == "personal" and me["memberships"] == []
    # ...and can search public opportunities straight away
    r = c.get("/api/me/discover")
    assert r.status_code == 200 and len(r.json()) > 0
    # the code cannot be reused
    again = TestClient(app).post("/api/auth/otp/verify", json={"phone": NEW, "code": code}, headers=H)
    assert again.status_code == 400


# Covers: REQ-IDN-004
def test_existing_person_signs_in_with_phone():
    c = TestClient(app)
    code = _code(c, "9000000001")  # Asha's fictional demo number
    assert c.post("/api/auth/otp/verify", json={"phone": "9000000001", "code": code}, headers=H).status_code == 200
    assert c.get("/api/me").json()["user"]["name"] == "Asha Naik"


# Covers: REQ-IDN-004
def test_sixth_attempt_after_five_wrong_codes_is_rate_limited():
    c = TestClient(app)
    phone = "7654321098"
    code = _code(c, phone)
    wrong = "000000" if code != "000000" else "111111"
    for i in range(5):
        r = c.post("/api/auth/otp/verify", json={"phone": phone, "code": wrong}, headers=H)
        assert r.status_code == 400, (i, r.text)
    # even the right code is refused now
    r = c.post("/api/auth/otp/verify", json={"phone": phone, "code": code, "name": "Test Person",
                                             "adult_confirmed": True}, headers=H)
    assert r.status_code == 429


# Covers: REQ-IDN-004
def test_fourth_code_request_in_fifteen_minutes_is_rate_limited():
    c = TestClient(app)
    phone = "6543210987"
    for _ in range(3):
        _code(c, phone)
    assert c.post("/api/auth/otp/request", json={"phone": phone}, headers=H).status_code == 429


# Covers: REQ-IDN-004
def test_bad_numbers_minors_and_missing_csrf_are_refused():
    c = TestClient(app)
    assert c.post("/api/auth/otp/request", json={"phone": "12345"}, headers=H).status_code == 400
    assert c.post("/api/auth/otp/request", json={"phone": "9123456780"}).status_code == 403  # no CSRF header
    code = _code(c, "9123456780")
    r = c.post("/api/auth/otp/verify", json={"phone": "9123456780", "code": code, "name": "Young Person",
                                             "adult_confirmed": False}, headers=H)
    assert r.status_code == 400


# Covers: REQ-IDN-004 REQ-IDN-005
def test_production_never_pretends_to_send_an_sms(monkeypatch):
    from app.config import get_settings
    st = get_settings()
    monkeypatch.setattr(type(st), "demo_enabled", property(lambda self: False))
    r = TestClient(app).post("/api/auth/otp/request", json={"phone": "9876501234"}, headers=H)
    assert r.status_code == 503
