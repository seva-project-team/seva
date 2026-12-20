"""Unit: explainable matching rules (REQ-MKT-003, issue #35). Pure functions, no database."""

import random

from app.domain import matching as M

NEED = M.Need(skills=("maths", "teaching"), languages=("kn",), cause="education", area="Shivamogga",
              when="Sat morning")


def person(uid, **kw):
    base = dict(skills=("maths",), languages=("kn",), member=True)
    base.update(kw)
    return M.Person(user_id=uid, **base)


# Covers: REQ-MKT-003
def test_hard_eligibility_rules_each_leave_a_person_out():
    cases = {
        M.ALREADY_INVOLVED: person("a", involved=True),
        M.STAFF_ONLY: person("b", member=False, staff_only=True),
        M.NOT_DISCOVERABLE: person("c", member=False, discoverable=False),
        M.NO_SKILL: person("d", skills=("cooking",)),
        M.NO_LANGUAGE: person("e", languages=("hi",)),
        M.NOT_AVAILABLE: person("f", in_window=False),
        M.BUSY: person("g", free=False),
        M.CONTACT_LIMIT: person("h", recent_offers=M.MAX_OFFERS_PER_WEEK),
    }
    for code, p in cases.items():
        assert M.exclusion(NEED, p, include_marketplace=True) == code
    assert M.exclusion(M.Need(remote=True), person("i", remote_ok=False), True) == M.NOT_REMOTE
    assert M.exclusion(NEED, person("ok"), True) is None


# Covers: REQ-MKT-003 REQ-PRV-001
def test_marketplace_people_only_when_they_opted_in_and_the_ngo_widened_the_search():
    p = person("m", member=False, discoverable=True)
    assert M.exclusion(NEED, p, include_marketplace=False) == M.NOT_DISCOVERABLE
    assert M.exclusion(NEED, p, include_marketplace=True) is None


# Covers: REQ-MKT-003 REQ-SCH-003
def test_a_scheduling_conflict_excludes_and_never_shows_up_in_any_explanation():
    ranked, left_out = M.rank(NEED, [person("busy", free=False), person("free")], True)
    assert [m.user_id for m in ranked] == ["free"] and left_out == {M.BUSY: 1}
    words = " ".join(f.text for m in ranked for f in m.factors).lower()
    assert not any(w in words for w in ("busy", "clash", "conflict", "another ngo", "calendar"))


# Covers: REQ-MKT-003
def test_ranking_prefers_skills_cause_language_nearby_and_people_not_asked_recently():
    strong = person("strong", skills=("maths", "teaching"), causes=("education",), locality="Shivamogga")
    weak = person("weak", skills=("maths",), causes=(), locality="Bhadravathi", recent_offers=3)
    ranked, _ = M.rank(NEED, [weak, strong], True)
    assert [m.user_id for m in ranked] == ["strong", "weak"]
    assert ranked[0].score > ranked[1].score
    assert 0 <= ranked[1].score <= 1 and ranked[0].score <= sum(M.WEIGHTS.values())


def test_members_come_before_marketplace_volunteers_even_with_a_lower_score():
    market = person("market", member=False, discoverable=True, skills=("maths", "teaching"),
                    causes=("education",), locality="Shivamogga")
    ranked, _ = M.rank(NEED, [market, person("member")], True)
    assert [m.user_id for m in ranked] == ["member", "market"]


# Covers: REQ-MKT-003
def test_every_match_explains_itself_in_plain_words():
    m = M.score(NEED, person("x", skills=("maths", "teaching"), causes=("education",), locality="Shivamogga"))
    codes = {f.code for f in m.factors}
    assert codes >= {"skills", "member", "cause", "language", "nearby", "fairness", "available"}
    assert m.reason.startswith("has maths, teaching") and "available Sat morning" in m.reason
    assert abs(m.score - round(sum(f.points for f in m.factors), 3)) < 1e-9
    assert [f.points for f in m.factors] == sorted((f.points for f in m.factors), reverse=True)


# Covers: REQ-MKT-003
def test_same_input_and_weights_give_the_same_order_whatever_the_input_order():
    people = [person(f"u{i:02d}", skills=("maths",) if i % 2 else ("maths", "teaching"), recent_offers=i % 3)
              for i in range(20)]
    first, _ = M.rank(NEED, people, True)
    for seed in range(5):
        shuffled = people[:]
        random.Random(seed).shuffle(shuffled)
        again, _ = M.rank(NEED, shuffled, True)
        assert [(m.user_id, m.score) for m in again] == [(m.user_id, m.score) for m in first]
    assert M.WEIGHTS_VERSION == "match-v1" and abs(sum(M.WEIGHTS.values()) - 1.0) < 1e-9


# Covers: REQ-MKT-003
def test_one_persons_bad_data_is_skipped_without_stopping_the_ranking():
    broken = M.Person(user_id="broken", skills=None, languages=("kn",), member=True)  # type: ignore[arg-type]
    ranked, left_out = M.rank(NEED, [broken, person("fine")], True)
    assert [m.user_id for m in ranked] == ["fine"] and left_out == {M.BAD_DATA: 1}


def test_custom_weights_change_the_order_reproducibly():
    near = person("near", locality="Shivamogga")
    cause = person("cause", causes=("education",))
    w = dict(M.WEIGHTS, nearby=0.5, cause=0.0)
    assert [m.user_id for m in M.rank(NEED, [cause, near], True, w)[0]] == ["near", "cause"]
    assert [m.user_id for m in M.rank(NEED, [near, cause], True)[0]] == ["cause", "near"]
