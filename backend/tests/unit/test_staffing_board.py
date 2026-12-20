"""Unit: staffing board stages, seats and next steps (REQ-NGO-008). Pure functions."""

from app.domain.staffing import Row, board, stage


def counts(b):
    return {x["stage"]: x["count"] for x in b["stages"]}


# Covers: REQ-NGO-008
def test_each_roster_state_lands_in_one_stage_or_none():
    assert stage(Row("submitted", key="a")) == "applied"
    assert stage(Row("offered", offer_status="open")) == "invited"
    assert stage(Row("waitlisted")) == "waitlist"
    assert stage(Row("accepted", "consumed", "confirmed")) == "confirmed"
    assert stage(Row("accepted", "consumed", "completed", "present", 0)) == "checked_in"
    assert stage(Row("accepted", "consumed", "completed", "present", 120)) == "verified"
    for gone in (Row("declined", "declined"), Row("expired", "expired"), Row("accepted", "consumed", "cancelled"),
                 Row("accepted", "consumed", "confirmed", "absent"), Row("withdrawn")):
        assert stage(gone) is None


# Covers: REQ-NGO-008
def test_the_acceptance_example_shows_counts_seats_and_two_offer_steps():
    rows = [Row("accepted", "consumed", "confirmed", key="m"), Row("offered", "open", key="r"),
            Row("submitted", key="a"), Row("waitlisted", key="d")]
    b = board(rows, capacity=4, started=False)
    assert counts(b) == {"applied": 1, "invited": 1, "waitlist": 1, "confirmed": 1, "checked_in": 0, "verified": 0}
    assert (b["filled"], b["open_seats"], b["short"]) == (1, 3, 2)
    steps = {s["code"]: s for s in b["next_steps"]}
    assert steps["offer_applicants"]["targets"] == ["a"]
    assert steps["offer_waitlist"]["targets"] == ["d"]
    assert steps["await_replies"]["count"] == 1


# Covers: REQ-NGO-008 REQ-SCH-003
def test_a_volunteer_held_by_a_clash_elsewhere_is_just_invited_with_no_reason():
    # their acceptance was refused, so the offer is still open: nothing else is known or shown
    b = board([Row("offered", "open", key="x")], capacity=1, started=False)
    assert counts(b)["invited"] == 1
    assert not any(k in str(b).lower() for k in ("clash", "conflict", "busy", "hold", "another"))


# Covers: REQ-NGO-008
def test_still_short_after_offers_suggests_the_agent_or_a_wider_search():
    b = board([], capacity=3, started=False, suggestions_available=2)
    assert [s["code"] for s in b["next_steps"]] == ["invite_suggested"] and b["next_steps"][0]["count"] == 2
    b = board([], capacity=3, started=False, suggestions_available=0)
    assert b["next_steps"][0]["code"] == "widen_search" and b["next_steps"][0]["count"] == 3


# Covers: REQ-NGO-008
def test_once_started_the_only_step_is_recording_attendance_and_verified_minutes_add_up():
    rows = [Row("accepted", "consumed", "confirmed", key="1"), Row("accepted", "consumed", "completed", "present", 90)]
    b = board(rows, capacity=2, started=True)
    assert [s["code"] for s in b["next_steps"]] == ["record_attendance"]
    assert b["verified_minutes"] == 90 and b["filled"] == 2 and b["open_seats"] == 0


def test_a_full_shift_with_invitations_out_has_no_offer_steps():
    rows = [Row("accepted", "consumed", "confirmed"), Row("offered", "open"), Row("waitlisted", key="w")]
    b = board(rows, capacity=2, started=False)
    assert b["short"] == 0 and {s["code"] for s in b["next_steps"]} == {"await_replies"}
