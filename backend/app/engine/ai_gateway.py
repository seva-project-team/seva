"""The only door from lanes to language models.

Lanes ask for "draft an invitation" with a deterministic fallback text.
The gateway: uses the run's pinned config → re-checks the account wasn't
revoked → checks budget → calls the adapter with bounded retries → on failure
uses a *permitted* fallback only, otherwise the deterministic text → records a
sanitized trace either way. A model failure never blocks or repeats an
external action: drafting happens before the outbox, not inside it.
"""

from __future__ import annotations

import time
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import now
from ..connectors.sim import take_fault
from ..models import AiAccount, AiCall, LaneTask, WorkflowRun
from ..providers import registry
from ..providers.base import Credentials, GenerateRequest, ProviderError
from ..security import decrypt_secret
from . import ai_config

MAX_RETRIES = 2


def month_spend(s: Session, account_id: uuid.UUID) -> float:
    start = now(s) - timedelta(days=30)
    v = s.execute(select(func.coalesce(func.sum(AiCall.cost_inr), 0)).where(
        AiCall.account_id == account_id, AiCall.at >= start)).scalar()
    return float(v or 0)


def _sanitize(wire: dict) -> dict:
    """Traces keep structure, not personal data: message bodies are truncated."""
    out = dict(wire)
    for k in ("messages", "input"):
        if k in out:
            out[k] = [{"role": m.get("role"), "content": (m.get("content", "")[:160] + "…")
                       if len(m.get("content", "")) > 160 else m.get("content", "")} for m in out[k]]
    return out


def _cost(m, usage) -> float:
    if m is None or m.price_in_inr_per_mtok is None or m.price_out_inr_per_mtok is None:
        return 0.0
    return round((usage.input_tokens * m.price_in_inr_per_mtok
                  + (usage.output_tokens + usage.reasoning_tokens) * m.price_out_inr_per_mtok) / 1_000_000, 4)


def generate(s: Session, *, agency_id: uuid.UUID | None, run: WorkflowRun | None, task: LaneTask | None, lane: str,
             purpose: str, messages: list[dict], vars: dict, fallback_text: str, config: dict | None = None,
             user_id: uuid.UUID | None = None) -> tuple[str, dict]:
    """Returns (text, trace_summary). Never raises for model problems."""
    cfg = config or (run.config_snapshot.get(lane) if run else None) or {}
    base = {"lane": lane, "purpose": purpose}
    if not cfg or cfg.get("provider_id") in (None, "deterministic"):
        return fallback_text, {**base, "provider": "deterministic", "model": "templates", "effort": "n/a"}

    attempts: list[tuple[dict, str]] = [(cfg, "")]
    if run and agency_id:
        settings = ai_config.settings_version(s, agency_id, run.ai_settings_version)
        fb = (settings.fallback or {}) if settings else {}
        if fb.get("account_id"):
            ok, _problem, acc, m = ai_config.check_choice(s, agency_id, fb)
            if ok and acc and m:
                fb_eff = {"account_id": str(acc.id), "account_label": acc.label, "provider_id": acc.provider_id,
                          "model": fb["model"], "effort": fb.get("effort", "provider_default"),
                          "max_output_tokens": cfg.get("max_output_tokens", 800), "timeout_s": 30,
                          "valid": True, "source": "permitted_fallback"}
                attempts.append((fb_eff, "primary failed; using the agency's permitted fallback"))

    last_reason = ""
    for cur, why in attempts:
        if why and not last_reason:
            continue
        text, trace, err = _try_one(s, agency_id, user_id, run, task, lane, purpose, messages, vars, cur,
                                    fallback_reason=(f"{why}: {last_reason}" if why else ""))
        if err is None:
            return text, trace
        last_reason = err
    _record(s, agency_id, user_id, run, task, lane, purpose, cfg, {}, {}, ok=False, error=last_reason,
            fallback="no permitted fallback succeeded; used deterministic template")
    return fallback_text, {**base, "provider": "deterministic", "model": "templates", "effort": "n/a",
                           "note": f"Model unavailable ({last_reason}); deterministic template used."}


def _in_scope(acc: AiAccount, agency_id, user_id) -> bool:
    """Agency work uses agency accounts; personal work uses personal or platform accounts. Never crossed."""
    if agency_id is not None:
        return acc.scope == "agency" and acc.agency_id == agency_id
    return acc.scope == "platform" or (acc.scope == "personal" and acc.user_id == user_id)


def _try_one(s, agency_id, user_id, run, task, lane, purpose, messages, vars, cfg, fallback_reason=""):
    if not cfg.get("valid", True):
        return None, None, f"configuration invalid: {cfg.get('problem')}"
    acc = s.execute(select(AiAccount).where(AiAccount.id == uuid.UUID(cfg["account_id"]))).scalar_one_or_none()
    # Re-check revocation right before the call: settings were pinned when the run started.
    if not acc or not _in_scope(acc, agency_id, user_id) or acc.status != "connected":
        return None, None, "AI account was disabled or removed after the run started"
    if month_spend(s, acc.id) >= float(acc.monthly_budget_inr):
        return None, None, "monthly AI budget exhausted"
    adapter = registry.adapter(acc.provider_id)
    if not adapter:
        return None, None, f"no adapter installed for {acc.provider_id}"
    m = ai_config.model_info(acc, cfg["model"])
    effort = cfg.get("effort") or "provider_default"
    req = GenerateRequest(
        model=cfg["model"], messages=messages,
        effort=None if (effort == "provider_default" or not (m and m.reasoning)) else effort,
        max_output_tokens=int(cfg.get("max_output_tokens", 800)), timeout_s=float(cfg.get("timeout_s", 30)),
        metadata={"task": purpose, "vars": vars},
    )
    creds = Credentials(decrypt_secret(acc.secret_encrypted), acc.endpoint)
    err = ""
    for attempt in range(MAX_RETRIES + 1):
        t0 = time.perf_counter()
        try:
            if adapter.simulated and agency_id and take_fault(agency_id, acc.provider_id) == "outage":
                raise ProviderError("unavailable", "Simulated provider outage", retryable=True)
            res = adapter.generate(creds, req)
        except ProviderError as e:
            err = f"{e.kind}: {e}"
            _record(s, agency_id, user_id, run, task, lane, purpose, cfg, _sanitize(adapter.build_wire_request(req, m))
                    if m else {}, {}, ok=False, error=err, acc=acc, latency=int((time.perf_counter() - t0) * 1000),
                    fallback=fallback_reason)
            if not e.retryable or attempt == MAX_RETRIES:
                return None, None, err
            continue
        cost = _cost(m, res.usage)
        call = _record(s, agency_id, user_id, run, task, lane, purpose, cfg, _sanitize(res.wire_request),
                       {"text": res.text[:400]}, ok=True, acc=acc, latency=res.latency_ms, usage=res.usage,
                       cost=cost, applied=res.applied_effort, fallback=fallback_reason)
        if run:
            run.cost_inr = float(run.cost_inr or 0) + cost
        trace = {"lane": lane, "purpose": purpose, "provider": acc.provider_id, "account": acc.label,
                 "model": cfg["model"], "requested_effort": effort, "applied_effort": res.applied_effort,
                 "cost_inr": cost, "ai_call_id": str(call.id)}
        if fallback_reason:
            trace["fallback_reason"] = fallback_reason
        return res.text, trace, None
    return None, None, err


def _record(s, agency_id, user_id, run, task, lane, purpose, cfg, request, response, *, ok, error="", acc=None,
            latency=0, usage=None, cost=0.0, applied="", fallback=""):
    call = AiCall(
        agency_id=agency_id, user_id=None if agency_id else user_id, run_id=run.id if run else None,
        task_id=task.id if task else None, lane=lane,
        purpose=purpose, provider_id=cfg.get("provider_id", "?"), account_id=acc.id if acc else None,
        account_label=cfg.get("account_label", ""), model=cfg.get("model", ""),
        requested_effort=cfg.get("effort", "provider_default"), applied_effort=applied or "-",
        request=request, response=response, ok=ok, error=error, latency_ms=latency,
        input_tokens=usage.input_tokens if usage else 0, output_tokens=usage.output_tokens if usage else 0,
        reasoning_tokens=usage.reasoning_tokens if usage else 0, cost_inr=cost, fallback_reason=fallback,
    )
    s.add(call)
    s.flush()
    if agency_id:  # personal-assistant calls stay in the person's own scope, outside the NGO outcome store
        from . import outcomes

        common = {"agency_id": agency_id, "run_id": call.run_id, "task_id": call.task_id, "lane": lane,
                  "data": {"provider": call.provider_id, "model": call.model, "ok": ok}}
        outcomes.record(s, signal="latency_ms", value=latency, dedupe_key=f"aicall:{call.id}:latency", **common)
        outcomes.record(s, signal="cost_inr", value=cost, dedupe_key=f"aicall:{call.id}:cost", **common)
    return call
