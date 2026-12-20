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

REGISTRY_VERSION = 2


@dataclass(frozen=True)
class CatalogueEntry:
    id: str
    name: str
    description: str
    auth: str
    simulated: bool = False
    platform_reviewed: bool = True
    # Facts from the vendor's official docs (checked 2026-12-20). Not evidence that Seva can call it:
    # only entries with an installed adapter are usable.
    endpoint: str = ""
    region: str = ""  # where requests are processed, when the vendor says; "" = not stated
    capabilities: tuple[str, ...] = ()  # chat, tools, json, vision, translation, speech
    kannada: str = ""  # how well it suits Seva's Kannada translation lane, in one line
    origin: str = "global"  # global | india | self-hosted | yours
    docs_url: str = ""
    # needs work outside Seva before it can be used (a hosted server, a platform allowlist entry)
    requires_setup: bool = False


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


def _planned(entry: CatalogueEntry) -> None:
    _CATALOGUE[entry.id] = entry


_CHAT_TOOLS_JSON = ("chat", "tools", "json")

for _e in [
    CatalogueEntry("openai", "OpenAI", "GPT models via the Responses API.", "API key",
                   endpoint="https://api.openai.com/v1", capabilities=_CHAT_TOOLS_JSON + ("vision",),
                   kannada="General models; Kannada quality not checked for Seva.",
                   docs_url="https://platform.openai.com/docs"),
    CatalogueEntry("anthropic", "Anthropic", "Claude models via the Messages API.", "API key",
                   endpoint="https://api.anthropic.com/v1", capabilities=_CHAT_TOOLS_JSON + ("vision",),
                   kannada="General models; Kannada quality not checked for Seva.",
                   docs_url="https://docs.anthropic.com"),
    CatalogueEntry("gemini", "Google Gemini", "Gemini models via the Gemini API.", "API key",
                   endpoint="https://generativelanguage.googleapis.com", capabilities=_CHAT_TOOLS_JSON + ("vision",),
                   kannada="General models; Kannada quality not checked for Seva.",
                   docs_url="https://ai.google.dev/gemini-api/docs"),
    CatalogueEntry("azure-openai", "Azure OpenAI", "OpenAI models hosted in your Azure subscription.",
                   "API key or Entra ID", region="The Azure region you choose",
                   capabilities=_CHAT_TOOLS_JSON, docs_url="https://learn.microsoft.com/azure/ai-services/openai/"),
    CatalogueEntry("bedrock", "Amazon Bedrock", "Models hosted in your AWS account.", "IAM role",
                   region="The AWS region you choose", capabilities=_CHAT_TOOLS_JSON,
                   docs_url="https://docs.aws.amazon.com/bedrock/"),
    CatalogueEntry("openrouter", "OpenRouter",
                   "One API key for models from many vendors, in the OpenAI chat format. Effort is set with "
                   "reasoning.effort (none to max) or reasoning.max_tokens, depending on the model.",
                   "API key (Authorization: Bearer)", endpoint="https://openrouter.ai/api/v1",
                   region="Routed to the chosen model's vendor; check each model's data policy",
                   capabilities=_CHAT_TOOLS_JSON + ("vision",),
                   kannada="Depends on the model picked; can route to Indian models where listed.",
                   docs_url="https://openrouter.ai/docs/api/reference/overview"),
    CatalogueEntry("sarvam", "Sarvam AI (India)",
                   "Indian LLMs built for Indian languages: sarvam-105b (128K context, reasoning_effort "
                   "none/low/medium/high/max) and sarvam-105b-conversations (32K, no reasoning).",
                   "API key (api-subscription-key header)", endpoint="https://api.sarvam.ai/v1/chat/completions",
                   region="India-based vendor; processing region not stated in the API docs",
                   capabilities=_CHAT_TOOLS_JSON, origin="india",
                   kannada="Strong fit: trained for Indian languages including Kannada.",
                   docs_url="https://docs.sarvam.ai/api-reference/chat/chat-completions"),
    CatalogueEntry("sarvam-translate", "Sarvam Translate (India)",
                   "Translation API: mayura:v1 (12 languages, up to 1000 characters) and sarvam-translate:v1 "
                   "(all 22 scheduled languages, formal style, up to 2000 characters).",
                   "API key (api-subscription-key header)", endpoint="https://api.sarvam.ai/translate",
                   region="India-based vendor; processing region not stated in the API docs",
                   capabilities=("translation",), origin="india",
                   kannada="Best fit for the translation lane: English to Kannada (kn-IN) on both models.",
                   docs_url="https://docs.sarvam.ai/api-reference/text/translate-text"),
    CatalogueEntry("krutrim", "Krutrim Cloud (Ola, India)",
                   "Indian cloud with OpenAI-compatible inference APIs. Model IDs come from each model card "
                   "in the Krutrim console.",
                   "API key from the Krutrim console", endpoint="https://cloud.olakrutrim.com/v1",
                   region="India-based cloud; processing region not stated in the inference docs",
                   capabilities=("chat",), origin="india",
                   kannada="Possible fit: Krutrim models target Indian languages; not checked for Seva.",
                   docs_url="https://docs.cloud.olakrutrim.com/basics/ai-studio/ai-jobs/inferencing"),
    CatalogueEntry("ai4bharat-indictrans2", "AI4Bharat IndicTrans2 (self-hosted)",
                   "Open translation models from IIT Madras for all 22 scheduled languages (MIT licence; 1B "
                   "and distilled 200M/320M sizes). No hosted API: run it on your own server.",
                   "Your server's token", region="Wherever you host it", capabilities=("translation",),
                   origin="self-hosted", requires_setup=True,
                   kannada="Good fit for the translation lane (kan_Knda); needs a GPU or CPU server you run.",
                   docs_url="https://github.com/AI4Bharat/IndicTrans2"),
    CatalogueEntry("openai-compatible", "OpenAI-compatible endpoint", "Supported compatible servers only; "
                   "verified per endpoint.", "API key", capabilities=("chat",)),
    CatalogueEntry("ollama", "Ollama", "Self-hosted models via an explicitly provisioned private route.",
                   "None / token", origin="self-hosted", requires_setup=True, capabilities=("chat",),
                   region="Wherever you host it"),
    CatalogueEntry("custom", "Custom provider",
                   "Describe any OpenAI-compatible provider: name, https address, key header, model IDs and "
                   "what the models can do. The address must be on the platform's approved-host list and "
                   "resolve to the public internet. Saved as Requires setup; Seva doesn't call it until the "
                   "compatible adapter passes platform review.",
                   "Key in a header you name", origin="yours", requires_setup=True),
]:
    _planned(_e)
