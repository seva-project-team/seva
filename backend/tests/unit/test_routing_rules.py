"""Unit: choosing an account per action when an agency has several of the same kind."""

from app.engine.routing import Candidate, disconnect_effect, pick, valid_routes


def accounts():
    return [Candidate("main", "connected", True, [], 0), Candidate("volunteers", "connected", False,
                                                                  ["communications.send_message"], 1)]


# Covers: REQ-CON-002
def test_each_action_uses_its_routed_account_and_the_rest_use_the_default():
    a = accounts()
    assert pick(a, "communications", "send_message").id == "volunteers"
    assert pick(a, "manager", "send_message").id == "main"
    assert pick(a, None, None).id == "main"


# Covers: REQ-CON-002
def test_disabled_accounts_are_never_picked_but_a_routed_one_needing_attention_is_reported():
    a = accounts()
    a[1].status = "disabled"
    assert pick(a, "communications", "send_message").id == "main"
    a[1].status = "needs_attention"
    assert pick(a, "communications", "send_message").id == "volunteers"  # the caller reports it; no silent switch
    a[0].status = a[1].status = "disabled"
    assert pick(a, "communications", "send_message") is None
    assert pick([Candidate("only", "connected", False, [], 0)], "x", "y").id == "only"


# Covers: REQ-CON-002
def test_disconnect_effect_names_who_takes_over_or_what_stops():
    a = accounts()
    eff = disconnect_effect(a, "volunteers", "email")
    assert eff["routes"] == [{"route": "communications.send_message", "purpose": "Volunteer invitations and reminders",
                              "falls_back_to": "main"}] and eff["stops"] == []
    alone = disconnect_effect([Candidate("main", "connected", True, [], 0)], "main", "email")
    assert set(alone["stops"]) == valid_routes("email")
