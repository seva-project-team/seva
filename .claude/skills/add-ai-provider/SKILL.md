---
name: add-ai-provider
description: Add an AI model provider to Seva's catalogue or as a working adapter (ADR-013, ADR-027). Use for any new LLM, translation or speech vendor.
---
# Add an AI provider

Catalogue entry only (status Planned):
1. Check the vendor's **official docs** today: endpoint, auth header, model ids, reasoning or effort control, limits, region. Never guess. Write "not stated" when the docs don't say.
2. Add a `CatalogueEntry` in `backend/app/providers/registry.py` with endpoint, region, capabilities, `kannada` fit, `origin` and `docs_url`.
3. Add its host to the default `ai_endpoint_allowlist` in `app/config.py` only if custom providers may point at it.
4. Tests: extend `tests/unit/test_custom_provider.py::test_catalogue_*` and `tests/functional/test_ai_catalogue.py`. It must show as Planned, not implemented.

Working adapter (needs Siri Sanicum's go-ahead before any live key or cost):
1. Subclass `ProviderAdapter` (`app/providers/base.py`): discovery, validate_credentials, generate, normalised errors. Effort is passed only if the model supports it, and is never mapped to max tokens.
2. For any user-supplied URL, re-run `custom.check_base_url`, connect to the checked IP, and turn redirects off (SSRF, ADR-027).
3. Contract tests run on recorded fixtures. CI never calls a real model.
4. `register(adapter, entry, reviewed=True)` only after platform review.
