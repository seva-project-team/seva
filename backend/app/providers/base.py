"""The AI provider contract.

Workflows never import a vendor SDK. They talk to `ProviderAdapter`, and each
vendor (or simulator) implements it. Think of it like a phone charger with a
standard plug: the wall socket (our lanes) doesn't care which brand of charger
(provider) is plugged in, as long as the plug shape (this interface) matches.

Important: reasoning effort is *not* the same as max output tokens. A model
either supports a reasoning control (named levels like "low/medium/high", or a
token budget) or it doesn't. If it doesn't, we omit the field entirely rather
than silently translating it into something else.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReasoningSpec:
    kind: str  # "levels" | "budget"
    native_name: str  # what the vendor calls it, e.g. "reasoning_effort" or "thinking.budget_tokens"
    levels: tuple[str, ...] = ()
    min_budget: int = 0
    max_budget: int = 0
    unit: str = ""  # e.g. "tokens"
    default: str = ""

    def accepts(self, value: str) -> bool:
        if self.kind == "levels":
            return value in self.levels
        try:
            n = int(value)
        except (TypeError, ValueError):
            return False
        return self.min_budget <= n <= self.max_budget


@dataclass(frozen=True)
class ModelInfo:
    id: str
    display_name: str
    context_tokens: int | None = None  # None = unknown; we never guess
    max_output_tokens: int | None = None
    tool_calling: bool | None = None
    structured_output: bool | None = None
    modalities: tuple[str, ...] = ("text",)
    reasoning: ReasoningSpec | None = None
    price_in_inr_per_mtok: float | None = None
    price_out_inr_per_mtok: float | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["modalities"] = list(self.modalities)
        if self.reasoning:
            d["reasoning"]["levels"] = list(self.reasoning.levels)
        return d


@dataclass
class GenerateRequest:
    model: str
    messages: list[dict[str, str]]
    effort: str | None = None  # native value, or None for provider default
    max_output_tokens: int = 800
    response_schema: dict | None = None
    tools: list[dict] | None = None
    timeout_s: float = 30
    metadata: dict[str, Any] = field(default_factory=dict)  # non-sensitive hints for simulators


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass
class GenerateResult:
    text: str
    structured: dict | None
    tool_calls: list[dict]
    usage: Usage
    latency_ms: int
    wire_request: dict  # exactly what the adapter sent (credentials removed)
    applied_effort: str  # what the provider actually applied, or "not_supported"/"provider_default"


class ProviderError(Exception):
    """Normalized error. `kind`: auth | rate_limit | unavailable | timeout | bad_request | budget."""

    def __init__(self, kind: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.kind = kind
        self.retryable = retryable


@dataclass(frozen=True)
class Credentials:
    secret: str
    endpoint: str = ""


class ProviderAdapter(ABC):
    id: str
    name: str
    version: str = "1.0.0"
    auth_doc: str = ""
    supports_streaming: bool = False
    simulated: bool = False

    @abstractmethod
    def validate_credentials(self, creds: Credentials) -> str:
        """Return a masked identity (e.g. account name) or raise ProviderError(kind='auth')."""

    @abstractmethod
    def discover_models(self, creds: Credentials) -> list[ModelInfo]: ...

    @abstractmethod
    def build_wire_request(self, req: GenerateRequest, model: ModelInfo) -> dict:
        """Pure function: the exact request body this adapter would send. Testable without network."""

    @abstractmethod
    def generate(self, creds: Credentials, req: GenerateRequest) -> GenerateResult: ...

    def cancel(self, request_id: str) -> None:  # pragma: no cover - simulators finish synchronously
        return None
