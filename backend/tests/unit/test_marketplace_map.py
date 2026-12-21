"""Unit: placing activities and volunteers on the marketplace map (REQ-MKT-007, REQ-INS-003). No database."""

from app.domain import geo

TALUKS = geo.load_taluks()


def _card(title, area, mode="onsite"):
    return {"id": title, "title": title, "area": area, "mode": mode, "next": [{"places_left": 1}]}


# Covers: REQ-MKT-007
def test_areas_match_taluks_by_name_alias_or_comma_part():
    idx = geo.index(TALUKS)
    assert geo.match("Shivamogga", idx).taluk == "Shivamogga"
    assert geo.match("shimoga", idx).taluk == "Shivamogga"
    assert geo.match("Sagar, Shivamogga district", idx).taluk == "Sagara"
    assert geo.match("Vinoba Nagar", idx) is None and geo.match("", idx) is None


# Covers: REQ-MKT-007, REQ-INS-003
def test_markers_sit_at_the_taluk_centre_and_small_counts_are_banded():
    cards = [_card("Maths", "Shivamogga"), _card("Trees", "Thirthahalli"), _card("Online help", "Shivamogga", "remote"),
             _card("Somewhere", "Atlantis")]
    out = geo.build(cards, ["Shivamogga"] * 6 + ["Bhadravathi"] * 12 + ["nowhere"], TALUKS)
    places = {p["taluk"]: p for p in out["places"]}
    shimoga = next(t for t in TALUKS if t.taluk == "Shivamogga")
    assert (places["Shivamogga"]["lat"], places["Shivamogga"]["lng"]) == (shimoga.lat, shimoga.lng)
    assert places["Shivamogga"]["volunteers"] == {"count": None, "fewer_than": 10}  # 6 reads "fewer than 10"
    assert places["Bhadravathi"]["volunteers"] == {"count": 12, "fewer_than": None}
    assert places["Bhadravathi"]["activities"] == []
    assert [c["title"] for c in places["Shivamogga"]["activities"]] == ["Maths"]
    assert {c["title"] for c in out["elsewhere"]} == {"Online help", "Somewhere"}  # the list holds everything


# Covers: REQ-MKT-007
def test_the_gazetteer_is_coarse_and_bounded():
    out = geo.build([], [], TALUKS)
    b = out["bounds"]
    assert b["south"] < b["north"] and b["west"] < b["east"] and len(out["taluks"]) == len(TALUKS)
    assert all(round(t.lat, 2) == t.lat and round(t.lng, 2) == t.lng for t in TALUKS)  # centres, not addresses
