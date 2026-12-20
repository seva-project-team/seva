"""Unit: the goal composer's deterministic parser, English and Kannada."""

from datetime import datetime

from app.clock import IST
from app.engine.goal import parse

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=IST)  # a Sunday


def d(text):
    r = parse(text, NOW)
    return r, r["draft"]


# Covers: REQ-UIX-005
def test_english_goal_becomes_editable_requirements():
    r, g = d("Need 5 volunteers for maths tutoring on Saturday 10am to 12pm in Shivamogga")
    assert g["capacity"] == 5 and g["area"] == "Shivamogga" and g["mode"] == "onsite"
    assert g["starts_at"] == "2026-12-26T10:00:00+05:30" and g["ends_at"] == "2026-12-26T12:00:00+05:30"
    assert g["skills"] == ["maths", "teaching"] and g["cause"] == "education" and g["languages"] == ["en"]
    assert r["missing"] == [] and r["source"] == "rules"


# Covers: REQ-UIX-005
def test_kannada_goal_with_kannada_digits_and_number_words():
    r, g = d("ಶನಿವಾರ ಬೆಳಿಗ್ಗೆ 10 ರಿಂದ 12 ಗಂಟೆಯವರೆಗೆ ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಗಣಿತ ಪಾಠಕ್ಕೆ ೫ ಸ್ವಯಂಸೇವಕರು ಬೇಕು")
    assert (g["capacity"], g["area"], g["languages"], r["language"]) == (5, "Shivamogga", ["kn"], "kn")
    assert g["starts_at"].startswith("2026-12-26T10:00") and g["ends_at"].startswith("2026-12-26T12:00")
    r, g = d("ನಾಳೆ ಸಂಜೆ 4 ಗಂಟೆಗೆ ಭದ್ರಾವತಿಯಲ್ಲಿ ಗಿಡ ನೆಡಲು ಹತ್ತು ಜನ ಬೇಕು")
    assert g["capacity"] == 10 and g["area"] == "Bhadravathi" and g["cause"] == "environment"
    assert g["starts_at"].startswith("2026-12-21T16:00") and g["ends_at"].startswith("2026-12-21T18:00")  # evening


# Covers: REQ-UIX-005
def test_ranges_dates_remote_and_missing_fields():
    _, g = d("online computer class for three helpers on 28/12 2-4pm")
    assert g["mode"] == "remote" and g["capacity"] == 3 and g["starts_at"].startswith("2026-12-28T14:00")
    _, g = d("tree planting 10 to 1 tomorrow, 8 people")
    assert g["starts_at"].endswith("10:00:00+05:30") and g["ends_at"].endswith("13:00:00+05:30")
    _, g = d("blood camp on 5/1 at 9am, 4 helpers")
    assert g["starts_at"].startswith("2027-01-05T09:00")  # a past day-month rolls to next year
    r, g = d("help needed")
    assert r["missing"] == ["date", "time", "capacity"] and g["starts_at"] is None and g["capacity"] == 1
    assert parse("x " * 100, NOW)["draft"]["title"].endswith("…")
