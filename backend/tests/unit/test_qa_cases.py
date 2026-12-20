"""Unit: every failure case REQ-QA-001 lists has at least one named test, and each named test exists.

Add a test for a new case here; renaming a mapped test makes this fail, so the map can't silently rot."""

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]

# REQ-QA-001: "including denied cross-tenant IDs, revoked role during execution, suspended agency with pending jobs,
# stale approval, duplicate registration, last-seat race, prompt injection, hallucinated tool arguments, model outage,
# incompatible effort, budget exhaustion, connector revocation and restart recovery"
CASES = {
    "denied cross-tenant IDs": ["test_cross_tenant_ids_are_denied"],
    "revoked role during execution": ["test_role_revoked_during_work_takes_effect_on_the_next_request"],
    "suspended agency with pending jobs": [
        "test_suspended_agency_with_pending_jobs_does_no_new_work_until_reactivated"],
    "stale approval": ["test_stale_approval_is_refused_when_the_shift_changed"],
    "duplicate registration": ["test_duplicate_registration_is_refused_without_creating_a_second_account",
                               "test_duplicate_application_rejected"],
    "last-seat race": ["test_last_seat_race"],
    "prompt injection": ["test_prompt_injection_in_a_tool_description_stays_quoted_data",
                         "test_model_draft_asking_to_skip_checks_is_discarded_and_logged"],
    "hallucinated tool arguments": ["test_hallucinated_tool_arguments_are_rejected_not_passed_through"],
    "model outage": ["test_model_outage_falls_back_to_the_template_and_still_sends_once"],
    "incompatible effort": ["test_unsupported_effort_is_rejected_not_silently_sent",
                            "test_settings_reject_unsupported_effort_and_accept_no_effort"],
    "budget exhaustion": ["test_ai_budget_exhaustion_stops_model_calls_but_not_the_work"],
    "connector revocation": ["test_revoked_connector_sends_nothing_and_says_why"],
    "restart recovery": ["test_worker_lease_recovery_for_tasks",
                         "test_no_duplicate_after_crash_between_queue_and_delivery"],
}


def _defined_tests() -> set[str]:
    names = set()
    for path in TESTS.rglob("test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                names.add(node.name)
    return names


# Covers: REQ-QA-001
def test_every_listed_failure_case_has_a_named_test():
    defined = _defined_tests()
    missing = {case: [n for n in names if n not in defined] for case, names in CASES.items()}
    assert {c: m for c, m in missing.items() if m} == {}
    assert len(CASES) == 13 and all(CASES.values())
