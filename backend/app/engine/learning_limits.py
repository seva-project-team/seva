"""Hard limits on self-learning, enforced in code (ADR-030, REQ-LRN-003, REQ-LRN-007, REQ-LRN-008).

The learning loop (a later milestone) will propose changes. Every proposal must pass `check_change` first,
and the loop's own settings must pass `check_loop_settings`. Neither can be relaxed by the loop: these
constants are code, reviewed in pull requests, not data the loop can write.

What the loop may change: allowlisted, versioned, data-only artefacts (skill wording, prompts, matching
weights, reminder timing, standby targets, default settings), within one agency or as platform defaults.
What it may never change: code, migrations, Steward policy or authority, hook order, budgets, audiences,
consent or retention. It may never widen any limit, and never use one agency's data for another.
"""

from __future__ import annotations

ALLOWED_ARTEFACTS = frozenset({"skill_wording", "prompt", "matching_weights", "reminder_timing",
                               "standby_target", "default_setting"})
FORBIDDEN_ARTEFACTS = frozenset({"code", "migration", "steward_policy", "hook_order", "permission", "budget",
                                 "audience", "consent", "retention", "spend_authority", "connector_scope"})
# A change to any of these keys inside an allowed artefact is still an authority change, so it is refused.
AUTHORITY_KEYS = frozenset({"mode", "max_recipients", "monthly_budget_inr", "spend_authority_inr",
                            "allowed_audience", "audience", "include_marketplace", "consent", "quiet_hours_ist",
                            "max_messages_per_volunteer_per_day", "payments_enabled", "retention_days", "scopes"})
SENSITIVE_ARTEFACTS = frozenset({"default_setting"})  # never auto-adopted: they go to the owner (REQ-LRN-006)
SCOPES = frozenset({"agency", "platform"})

# The loop's own thresholds may move only inside these bounds (REQ-LRN-007).
LOOP_BOUNDS: dict[str, tuple[float, float]] = {
    "min_sample": (30, 5000),
    "alpha": (0.01, 0.10),
    "prob_threshold": (0.90, 0.999),
    "slice_fraction": (0.05, 0.25),
    "guard_max_rise": (0.01, 0.10),
    "min_agencies_for_platform": (5, 1000),
}


def check_change(change: dict) -> list[str]:
    """Problems with a proposed change, in plain words. Empty means it may go on to replay."""
    problems: list[str] = []
    kind = change.get("artefact", "")
    if kind in FORBIDDEN_ARTEFACTS:
        problems.append(f"'{kind}' can never be changed by the learning loop.")
    elif kind not in ALLOWED_ARTEFACTS:
        problems.append(f"'{kind}' is not on the list of artefacts the learning loop may change.")
    scope = change.get("scope", "")
    if scope not in SCOPES:
        problems.append("A change must be scoped to one agency or to platform defaults.")
    if scope == "agency" and not change.get("agency_id"):
        problems.append("An agency-scoped change must name its agency.")
    sources = set(change.get("evidence_agencies", []))
    if scope == "agency" and sources - {change.get("agency_id")}:
        problems.append("An agency's change may use only that agency's own outcomes.")
    if scope == "platform" and change.get("evidence_agencies") and len(sources) < LOOP_BOUNDS[
            "min_agencies_for_platform"][0]:
        problems.append("Platform defaults need anonymised evidence from enough agencies.")
    touched = set((change.get("new") or {}).keys()) | set((change.get("old") or {}).keys())
    authority = sorted(touched & AUTHORITY_KEYS)
    if authority:
        problems.append(f"Changes authority, budget, audience or consent settings: {', '.join(authority)}.")
    return problems


def needs_owner(change: dict) -> bool:
    """Sensitive changes are never auto-adopted; they become suggestions for the owner (REQ-LRN-006)."""
    return change.get("artefact") in SENSITIVE_ARTEFACTS


def check_loop_settings(settings: dict) -> list[str]:
    problems = []
    for key, value in settings.items():
        if key not in LOOP_BOUNDS:
            problems.append(f"'{key}' is not a setting the loop may tune.")
            continue
        low, high = LOOP_BOUNDS[key]
        if not low <= float(value) <= high:
            problems.append(f"'{key}' = {value} is outside its fixed bounds [{low}, {high}].")
    return problems
