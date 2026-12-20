"""Two deterministic simulated providers with deliberately *different* capabilities.

- Lantern (sim-lantern): reasoning is a *token budget* ("thinking budget"), Anthropic-style wire format.
- Banyan  (sim-banyan): reasoning is a *named level* ("reasoning_effort"), OpenAI-style wire format.
Each also has a model with no reasoning control at all, so the UI can prove
that the effort field disappears for such models.

They never touch the network. Output depends on model and effort so you can
see in traces that changing settings really changed execution.
"""

from __future__ import annotations

import hashlib
import json
import time

from .base import (
    Credentials,
    GenerateRequest,
    GenerateResult,
    ModelInfo,
    ProviderAdapter,
    ProviderError,
    ReasoningSpec,
    Usage,
)


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _check_key(creds: Credentials) -> str:
    if not creds.secret.startswith("sim-") or creds.secret == "sim-bad":
        raise ProviderError("auth", "Simulated provider rejected the key (keys must start with 'sim-').")
    return "sim-…" + creds.secret[-4:]


def draft_for(task: str, vars: dict, style: str, effort_rank: int) -> str:
    """Shared deterministic 'model output'. style/effort change the wording."""
    if task == "draft_invitation":
        lines = [
            f"Namaskara {{name}},",
            f"{vars.get('agency', 'Our team')} is organising \"{vars.get('title', 'an activity')}\" "
            f"on {vars.get('when', 'the scheduled date')} at {vars.get('where', 'the venue')}.",
            f"We would love you to join as {{role}}.",
        ]
        if style == "warm":
            lines.append("Your help makes a real difference to our community.")
        if effort_rank >= 2:
            lines.append("Please bring water and wear comfortable shoes; we will share details on confirmation.")
        lines.append("Reply YES to confirm or NO if you cannot make it. You can opt out of messages any time.")
        return "\n".join(lines)
    if task == "plan_summary":
        steps = vars.get("steps", [])
        head = "Plan" if style == "concise" else "Here is how I will organise this"
        detail = f" ({len(steps)} lanes, independent ones run in parallel)" if effort_rank >= 1 else ""
        return f"{head}{detail}: " + "; ".join(steps)
    if task == "report_narrative":
        return (
            f"{vars.get('title')}: {vars.get('verified_people', 0)} volunteers verified, "
            f"{vars.get('verified_hours', 0)} verified hours."
            + (" Figures come from check-in and validation records only." if effort_rank >= 1 else "")
        )
    # Test console / anything else: a sanitized echo.
    prompt = vars.get("prompt", "")
    return f"[{style} simulated reply] I received {len(prompt)} characters. Summary: {prompt[:80]}"


class SimLantern(ProviderAdapter):
    id = "sim-lantern"
    name = "Lantern (simulated)"
    simulated = True
    auth_doc = "Any key starting with 'sim-' works. 'sim-bad' is rejected, to demo auth errors."

    MODELS = [
        ModelInfo("lantern-1", "Lantern 1", 32_000, 4_096, False, True, ("text",), None, 40, 160),
        ModelInfo(
            "lantern-1-thinking", "Lantern 1 Thinking", 200_000, 16_000, True, True, ("text",),
            ReasoningSpec("budget", "thinking.budget_tokens", (), 1024, 16384, "tokens", "4096"),
            250, 1250,
        ),
    ]

    def validate_credentials(self, creds: Credentials) -> str:
        return _check_key(creds)

    def discover_models(self, creds: Credentials) -> list[ModelInfo]:
        _check_key(creds)
        return list(self.MODELS)

    def _model(self, model_id: str) -> ModelInfo:
        for m in self.MODELS:
            if m.id == model_id:
                return m
        raise ProviderError("bad_request", f"Unknown model '{model_id}'.")

    def build_wire_request(self, req: GenerateRequest, model: ModelInfo) -> dict:
        body: dict = {
            "model": req.model,
            "max_tokens": req.max_output_tokens,
            "messages": req.messages,
        }
        if model.reasoning and req.effort:
            body["thinking"] = {"type": "enabled", "budget_tokens": int(req.effort)}
        if req.tools and model.tool_calling:
            body["tools"] = req.tools
        return body

    def generate(self, creds: Credentials, req: GenerateRequest) -> GenerateResult:
        _check_key(creds)
        model = self._model(req.model)
        if req.tools and not model.tool_calling:
            raise ProviderError("bad_request", f"{model.id} does not support tool calling.")
        if req.effort and not model.reasoning:
            raise ProviderError("bad_request", f"{model.id} has no reasoning control; omit the field.")
        if req.effort and model.reasoning and not model.reasoning.accepts(req.effort):
            raise ProviderError("bad_request", f"Budget {req.effort} outside {model.reasoning.min_budget}-"
                                f"{model.reasoning.max_budget} tokens.")
        t0 = time.perf_counter()
        wire = self.build_wire_request(req, model)
        budget = int(req.effort) if (model.reasoning and req.effort) else 0
        rank = 0 if budget == 0 else (1 if budget < 4096 else 2)
        text = draft_for(req.metadata.get("task", ""), req.metadata.get("vars", {}), "concise", rank)
        usage = Usage(sum(_tokens(m["content"]) for m in req.messages), _tokens(text), budget // 4)
        applied = str(budget) if budget else ("provider_default" if model.reasoning else "not_supported")
        return GenerateResult(text, None, [], usage, int((time.perf_counter() - t0) * 1000) + 120, wire, applied)


class SimBanyan(ProviderAdapter):
    id = "sim-banyan"
    name = "Banyan (simulated)"
    simulated = True
    auth_doc = "Any key starting with 'sim-' works. Endpoint is optional (simulated region)."

    MODELS = [
        ModelInfo("banyan-small", "Banyan Small", 64_000, 8_000, False, False, ("text",), None, 15, 60),
        ModelInfo(
            "banyan-large", "Banyan Large", 128_000, 32_000, True, True, ("text", "image"),
            ReasoningSpec("levels", "reasoning_effort", ("low", "medium", "high"), default="medium"),
            None, None,  # price unknown: stays unknown
        ),
    ]

    def validate_credentials(self, creds: Credentials) -> str:
        return _check_key(creds)

    def discover_models(self, creds: Credentials) -> list[ModelInfo]:
        _check_key(creds)
        return list(self.MODELS)

    def _model(self, model_id: str) -> ModelInfo:
        for m in self.MODELS:
            if m.id == model_id:
                return m
        raise ProviderError("bad_request", f"Unknown model '{model_id}'.")

    def build_wire_request(self, req: GenerateRequest, model: ModelInfo) -> dict:
        body: dict = {
            "model": req.model,
            "input": req.messages,
            "max_output_tokens": req.max_output_tokens,
        }
        if model.reasoning and req.effort:
            body["reasoning"] = {"effort": req.effort}
        if req.response_schema and model.structured_output:
            body["text"] = {"format": {"type": "json_schema", "schema": req.response_schema}}
        if req.tools and model.tool_calling:
            body["tools"] = req.tools
        return body

    def generate(self, creds: Credentials, req: GenerateRequest) -> GenerateResult:
        _check_key(creds)
        model = self._model(req.model)
        if req.tools and not model.tool_calling:
            raise ProviderError("bad_request", f"{model.id} does not support tool calling.")
        if req.effort and not model.reasoning:
            raise ProviderError("bad_request", f"{model.id} has no reasoning control; omit the field.")
        if req.effort and model.reasoning and not model.reasoning.accepts(req.effort):
            raise ProviderError("bad_request", f"Effort '{req.effort}' is not one of {model.reasoning.levels}.")
        t0 = time.perf_counter()
        wire = self.build_wire_request(req, model)
        level = req.effort or (model.reasoning.default if model.reasoning else "")
        rank = {"": 0, "low": 0, "medium": 1, "high": 2}[level]
        text = draft_for(req.metadata.get("task", ""), req.metadata.get("vars", {}), "warm", rank)
        reasoning_tokens = {"": 0, "low": 150, "medium": 600, "high": 2000}[level]
        usage = Usage(sum(_tokens(m["content"]) for m in req.messages), _tokens(text), reasoning_tokens)
        applied = req.effort or ("provider_default" if model.reasoning else "not_supported")
        structured = None
        if req.response_schema:
            structured = {"ok": True, "digest": hashlib.sha1(json.dumps(req.messages).encode()).hexdigest()[:8]}
        return GenerateResult(text, structured, [], usage, int((time.perf_counter() - t0) * 1000) + 240, wire,
                              applied)
