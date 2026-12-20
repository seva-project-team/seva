"""Versioned provider registry and catalogue.

The catalogue lists what Seva *knows about*. Only entries with an adapter are
usable. A catalogue entry alone is never evidence that a provider works: the
UI shows "Planned" for entries without an adapter.

Adding a provider = write a ProviderAdapter subclass and call `register()`.
No lane or workflow code changes (see tests/test_providers.py::test_new_adapter_without_lane_changes).
"""

from __future__ import annotations

from dataclasses import dataclass

from .base import ProviderAdapter
from .sim import SimBanyan, SimLantern

REGISTRY_VERSION = 1


@dataclass(frozen=True)
class CatalogueEntry:
    id: str
    name: str
    description: str
    auth: str
    simulated: bool = False
    platform_reviewed: bool = True


_ADAPTERS: dict[str, ProviderAdapter] = {}
_CATALOGUE: dict[str, CatalogueEntry] = {}


def register(adapter: ProviderAdapter, entry: CatalogueEntry | None = None, reviewed: bool = True) -> None:
    """Install an adapter. Executable adapters require platform review (reviewed=True)."""
    if not reviewed:
        raise PermissionError("Executable provider adapters must be reviewed by the platform before install.")
    _ADAPTERS[adapter.id] = adapter
    _CATALOGUE[adapter.id] = entry or CatalogueEntry(adapter.id, adapter.name, "", "API key", adapter.simulated)


def unregister(provider_id: str) -> None:
    _ADAPTERS.pop(provider_id, None)
    _CATALOGUE.pop(provider_id, None)


def adapter(provider_id: str) -> ProviderAdapter | None:
    return _ADAPTERS.get(provider_id)


def catalogue() -> list[tuple[CatalogueEntry, bool]]:
    """(entry, implemented) pairs."""
    return [(e, e.id in _ADAPTERS) for e in _CATALOGUE.values()]


register(SimLantern(), CatalogueEntry(
    "sim-lantern", "Lantern (simulated)", "Offline demo provider. Reasoning uses a thinking budget in tokens.",
    "Demo key (any value starting with sim-)", True))
register(SimBanyan(), CatalogueEntry(
    "sim-banyan", "Banyan (simulated)", "Offline demo provider. Reasoning uses named effort levels.",
    "Demo key (any value starting with sim-)", True))

for _id, _name, _desc, _auth in [
    ("openai", "OpenAI", "GPT models via the Responses API.", "API key"),
    ("anthropic", "Anthropic", "Claude models via the Messages API.", "API key"),
    ("gemini", "Google Gemini", "Gemini models via the Gemini API.", "API key"),
    ("azure-openai", "Azure OpenAI", "OpenAI models hosted in your Azure subscription.", "API key or Entra ID"),
    ("bedrock", "Amazon Bedrock", "Models hosted in your AWS account.", "IAM role"),
    ("openrouter", "OpenRouter", "Routing service for many vendors.", "API key"),
    ("openai-compatible", "OpenAI-compatible endpoint", "Supported compatible servers only; verified per "
     "endpoint.", "API key"),
    ("ollama", "Ollama", "Self-hosted models via an explicitly provisioned private route.", "None / token"),
    ("custom", "Custom adapter", "Your own adapter, installed after platform review.", "Adapter-defined"),
]:
    _CATALOGUE[_id] = CatalogueEntry(_id, _name, _desc, _auth)
