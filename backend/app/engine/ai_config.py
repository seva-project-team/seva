"""Model and reasoning-effort resolution.

Precedence (first match wins, each subject to platform/agency limits):
    1. run override   (only if the agency allows run overrides)
    2. lane override  (e.g. Communications uses a cheaper model)
    3. agency default
    4. platform default (deterministic templates, no model at all)

Validation never "translates" an effort level. If the chosen model has no
reasoning control, effort must be "provider_default" and the request field
is omitted. If an effort value isn't supported, the configuration is invalid
and the admin is asked to fix it.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import AiAccount, AiSettingsVersion
from ..providers import registry
from ..providers.base import ModelInfo

AI_LANES = ["manager", "planning", "communications", "translation", "validation", "reporting"]
PLATFORM_DEFAULT = {"account_id": None, "model": "deterministic", "effort": "provider_default"}


@dataclass
class Effective:
    source: str  # run_override | lane_override | agency_default | platform_default
    account_id: str | None
    account_label: str
    provider_id: str
    model: str
    effort: str  # native value or "provider_default"
    effort_supported: bool
    effort_native_name: str
    max_output_tokens: int
    timeout_s: int
    valid: bool = True
    problem: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def latest_settings(s: Session, agency_id: uuid.UUID) -> AiSettingsVersion | None:
    return s.execute(
        select(AiSettingsVersion).where(AiSettingsVersion.agency_id == agency_id)
        .order_by(AiSettingsVersion.version.desc()).limit(1)
    ).scalar_one_or_none()


def settings_version(s: Session, agency_id: uuid.UUID, version: int) -> AiSettingsVersion | None:
    return s.execute(select(AiSettingsVersion).where(
        AiSettingsVersion.agency_id == agency_id, AiSettingsVersion.version == version)).scalar_one_or_none()


def next_version(s: Session, agency_id: uuid.UUID) -> int:
    v = s.execute(select(func.max(AiSettingsVersion.version)).where(
        AiSettingsVersion.agency_id == agency_id)).scalar()
    return int(v or 0) + 1


def model_info(account: AiAccount, model_id: str) -> ModelInfo | None:
    a = registry.adapter(account.provider_id)
    if not a:
        return None
    for m in getattr(a, "MODELS", []):
        if m.id == model_id:
            return m
    # discovered-but-not-builtin models: rebuild from cache (capabilities unknown unless cached)
    for m in account.models_cache or []:
        if m.get("id") == model_id:
            return ModelInfo(m["id"], m.get("display_name", m["id"]))
    return None


def check_choice(s: Session, agency_id: uuid.UUID, choice: dict) -> tuple[bool, str, AiAccount | None,
                                                                          ModelInfo | None]:
    """Validate one {account_id, model, effort} choice for this agency."""
    if not choice or not choice.get("account_id"):
        return True, "", None, None  # deterministic / platform default
    try:
        acc_id = uuid.UUID(str(choice["account_id"]))
    except ValueError:
        return False, "Invalid account id.", None, None
    # Explicit scope filter in addition to row-level security: one tenant can never pick another's account,
    # and an agency never uses a person's account (or the reverse).
    acc = s.execute(select(AiAccount).where(AiAccount.id == acc_id, AiAccount.agency_id == agency_id,
                                            AiAccount.scope == "agency")).scalar_one_or_none()
    if not acc:
        return False, "That AI account does not belong to this agency.", None, None
    if acc.status != "connected":
        return False, f"AI account '{acc.label}' is {acc.status}.", acc, None
    m = model_info(acc, choice.get("model", ""))
    if not m:
        return False, f"Model '{choice.get('model')}' is not available on '{acc.label}'. Refresh models or pick " \
                      "another.", acc, None
    effort = choice.get("effort", "provider_default") or "provider_default"
    if effort != "provider_default":
        if not m.reasoning:
            return False, f"{m.display_name} has no reasoning control; choose Provider default.", acc, m
        if not m.reasoning.accepts(effort):
            allowed = (", ".join(m.reasoning.levels) if m.reasoning.kind == "levels"
                       else f"{m.reasoning.min_budget}–{m.reasoning.max_budget} {m.reasoning.unit}")
            return False, f"'{effort}' is not supported by {m.display_name} (allowed: {allowed}).", acc, m
    return True, "", acc, m


def resolve(s: Session, agency_id: uuid.UUID, settings: AiSettingsVersion | None, lane: str,
            run_override: dict | None = None) -> Effective:
    choice, source = None, "platform_default"
    if run_override and settings and settings.allow_run_override:
        choice, source = run_override, "run_override"
    elif settings and (settings.lanes or {}).get(lane, {}).get("account_id"):
        choice, source = settings.lanes[lane], "lane_override"
    elif settings and (settings.default or {}).get("account_id"):
        choice, source = settings.default, "agency_default"
    if not choice:
        return Effective("platform_default", None, "Built-in templates", "deterministic", "deterministic",
                         "provider_default", False, "", 0, 0)
    ok, problem, acc, m = check_choice(s, agency_id, choice)
    effort = choice.get("effort") or "provider_default"
    return Effective(
        source=source, account_id=str(acc.id) if acc else None, account_label=acc.label if acc else "?",
        provider_id=acc.provider_id if acc else "?", model=choice.get("model", ""), effort=effort,
        effort_supported=bool(m and m.reasoning), effort_native_name=m.reasoning.native_name if m and m.reasoning
        else "", max_output_tokens=int(choice.get("max_output_tokens", 800)),
        timeout_s=int(choice.get("timeout_s", 30)), valid=ok, problem=problem,
    )


def snapshot(s: Session, agency_id: uuid.UUID, settings: AiSettingsVersion | None,
             run_override: dict | None = None) -> dict:
    """Pinned per run: the worker uses exactly this, even if settings change mid-run."""
    return {lane: resolve(s, agency_id, settings, lane, run_override).to_dict() for lane in AI_LANES}


def personal_profile(s: Session, user_id: uuid.UUID, choice: dict | None) -> dict:
    """Personal assistant config: the person's own account, or an approved platform profile.
    Never an NGO's account (no cross-scope fallback)."""
    q = select(AiAccount).where(AiAccount.status == "connected")
    accs = s.execute(q).scalars().all()
    allowed = [a for a in accs if a.scope == "platform" or (a.scope == "personal" and a.user_id == user_id)]
    acc = None
    if choice and choice.get("account_id"):
        acc = next((a for a in allowed if str(a.id) == str(choice["account_id"])), None)
    acc = acc or next((a for a in allowed if a.scope == "platform"), None)
    if not acc:
        return {"provider_id": "deterministic", "model": "templates"}
    model = (choice or {}).get("model") or "banyan-small"
    m = model_info(acc, model)
    effort = (choice or {}).get("effort", "provider_default")
    if not m or (effort != "provider_default" and (not m.reasoning or not m.reasoning.accepts(effort))):
        effort = "provider_default"
    return {"source": "personal" if acc.scope == "personal" else "platform_profile", "account_id": str(acc.id),
            "account_label": acc.label, "provider_id": acc.provider_id, "model": model, "effort": effort,
            "max_output_tokens": 400, "timeout_s": 30, "valid": bool(m), "problem": "" if m else "unknown model",
            "scope": acc.scope}
