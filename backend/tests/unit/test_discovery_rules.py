"""Unit: the NGO discovery agent's ranking, exclusions and message (REQ-NGO-006). Pure, no database."""

from dataclasses import replace
from datetime import date

from app.domain import discovery as D
from app.engine.skills import check_output

TODAY = date(2026, 12, 21)
E1 = D.Entry("FIC-1", "River Care Trust (fictional)", "trust", "Shivamogga", ("environment",), "kn",
             "hello@river.example.org", True, date(2026, 11, 1))
E2 = replace(E1, registry_id="FIC-2", name="Reading Room (fictional)", causes=("education",),
             contact="r@rr.example.org")
E3 = replace(E1, registry_id="FIC-3", name="Health Forum (fictional)", causes=("health",), district="Hassan",
             contact="h@hf.example.org")
SIGNALS = dict(demand={"education": 12, "environment": 3}, supply={"education": 2}, volunteer_districts={"shivamogga"})


def _rank(entries, **kw):
    base = dict(today=TODAY, on_seva=set(), dnc_ids=set(), dnc_hashes=set(), proposed=set(), **SIGNALS)
    return D.rank(entries, **{**base, **kw})


# Covers: REQ-NGO-006
def test_ranks_by_unmet_demand_and_explains_why():
    picks, skipped = _rank([E1, E2, E3])
    assert [p["entry"].registry_id for p in picks] == ["FIC-2", "FIC-1"]  # 12/3+0.5 beats 3/1+0.5
    assert picks[0]["reasons"][0] == "12 volunteers on Seva are interested in education."
    assert "Only 2 NGOs on Seva offer education." in picks[0]["reasons"]
    assert picks[1]["reasons"][:2] == ["Fewer than 10 volunteers on Seva are interested in environment.",
                                       "No NGO on Seva offers environment yet."]
    assert skipped == [{"registry_id": "FIC-3", "name": E3.name,
                        "reason": "No volunteer on Seva has asked for health yet."}]


# Covers: REQ-NGO-006
def test_never_proposes_do_not_contact_already_on_seva_opted_out_or_stale():
    stale = replace(E2, registry_id="FIC-4", name="Old Club", updated=date(2025, 1, 1))
    opted_out = replace(E2, registry_id="FIC-5", name="Quiet Club", contact_ok=False)
    picks, skipped = _rank([E1, E2, stale, opted_out, E3], dnc_hashes={D.contact_hash("HELLO@river.example.org ")},
                           on_seva={D.normalise("Reading Room")})
    assert picks == []
    reasons = {k["registry_id"]: k["reason"] for k in skipped}
    assert reasons["FIC-1"].startswith("Asked not to be contacted")
    assert reasons["FIC-2"] == "Already on Seva."
    assert reasons["FIC-4"] == "Registry entry is more than a year old."
    assert reasons["FIC-5"].startswith("Its registry entry says")


# Covers: REQ-NGO-006
def test_a_run_proposes_at_most_the_limit_and_skips_earlier_proposals():
    many = [replace(E2, registry_id=f"FIC-{i:02d}", name=f"Group {i}") for i in range(8)]
    picks, skipped = _rank(many, proposed={"FIC-00"})
    assert len(picks) == D.MAX_PER_RUN and "FIC-00" not in {p["entry"].registry_id for p in picks}
    assert sum(k["reason"].startswith("Lower score") for k in skipped) == 2


# Covers: REQ-NGO-006
def test_first_message_is_bilingual_contact_free_and_passes_the_message_checks():
    text = D.draft(E2, "education")
    assert text.index("ಆತ್ಮೀಯ") < text.index("— English —") and "would rather not hear from us" in text
    assert "r@rr.example.org" not in text
    assert check_output(None, text, channel="email", language="kn") == []
    en = D.draft(replace(E2, language="en"), "education")
    assert "ಆತ್ಮೀಯ" not in en and check_output(None, en, channel="email", language="en") == []
    assert D.with_link(en, "https://seva.test/ngo-invite/abc").endswith("\n\nhttps://seva.test/ngo-invite/abc")


# Covers: REQ-NGO-006
def test_the_demo_registry_is_fictional():
    entries = D.load_registry()
    assert len(entries) >= 10
    assert all(e.name.endswith("(fictional)") and e.contact.endswith(".example.org") for e in entries)
