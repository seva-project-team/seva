# ADR-027: List Indian-language and custom AI providers; guard custom addresses against SSRF

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-AIP-005, REQ-AIP-007

**In plain words.** Seva's AI menu now also shows Indian providers that are good at Kannada, an open translation model you can run yourself, and a "bring your own" option. They are on the menu so NGOs can plan, but none is switched on until Seva has a tested adapter for it. For "bring your own", Seva checks the web address first so nobody can use it to poke at Seva's own servers.

## Context

Siri Sanicum asked for OpenRouter, Indian AI providers and a custom provider. Seva's users write in Kannada and English, and the Kannada strings in the UI are machine-drafted and need review, so an Indian-language translation provider is useful. ADR-013 already requires every provider to go through an adapter in the gateway, and REQ-AIP-005 requires honest states (Planned for anything without an adapter).

Facts checked against official docs on 2026-12-20:

| Provider | Endpoint | Auth | Notes |
|---|---|---|---|
| OpenRouter | `https://openrouter.ai/api/v1` | Bearer key | Many vendors in the OpenAI chat format; `reasoning.effort` (none to max) or `reasoning.max_tokens`, by model |
| Sarvam AI chat | `https://api.sarvam.ai/v1/chat/completions` | `api-subscription-key` | `sarvam-105b` (128K, reasoning_effort none–max), `sarvam-105b-conversations` (32K, no reasoning) |
| Sarvam Translate | `https://api.sarvam.ai/translate` | `api-subscription-key` | `mayura:v1` (12 languages, 1000 chars), `sarvam-translate:v1` (22 languages, 2000 chars); both do kn-IN |
| Krutrim Cloud (Ola) | `https://cloud.olakrutrim.com/v1` | Key from the Krutrim console | OpenAI-compatible; model IDs from each model card |
| AI4Bharat IndicTrans2 | self-hosted | your server | MIT licence, 22 scheduled languages incl. `kan_Knda`, 1B and distilled 200M/320M; no hosted API |

None of the docs state where requests are processed, so the catalogue says "not stated" instead of guessing.

## Decision

1. Add catalogue entries with endpoint, region (when the vendor states it), capabilities, a one-line Kannada fit and a docs link. They show as Planned. AI4Bharat and Ollama are also marked as needing a server the NGO runs.
2. For the **Kannada translation lane**, the first candidates are Sarvam Translate (hosted) and IndicTrans2 (self-hosted). Sarvam's chat model is the candidate for Kannada drafting. Any of them needs a reviewed adapter and native-speaker spot checks before use.
3. **Custom provider:** an agency admin enters a name, https base URL, key header name, model IDs and capabilities. Seva checks the address before saving:
   - https on port 443, no `user:pass@`, no query or fragment, no IP literals;
   - the host is on the platform's approved-host list (`SEVA_AI_ENDPOINT_ALLOWLIST`, maintained by the platform reviewer);
   - every address the host resolves to is public (private, loopback, link-local and cloud metadata, carrier-grade NAT, multicast and reserved ranges are refused, including IPv4-mapped IPv6);
   - the header name is a plain token and not one that controls the request (Host, Cookie, Content-*, Forwarded...).

   The key is encrypted and write-only, as for other accounts. The account is saved as **Requires setup**. Seva sends nothing to the address, because the gateway only uses Connected accounts with an installed adapter.
4. The future OpenAI-compatible adapter must resolve once, re-run the address check, connect to that checked address with redirects off, and use timeouts. That way DNS can't be swapped between the check and the call (DNS rebinding). It ships only after platform review, like every executable adapter.

## Alternatives considered

- **Let admins type any URL.** Simple, but it is a textbook SSRF hole: an address like `169.254.169.254` would let someone read cloud credentials through Seva.
- **Only OpenRouter, no direct Indian providers.** One integration, but OpenRouter's Indian-model coverage changes over time, and Sarvam's translation API is not a chat model.
- **Call Sarvam now with a real key.** That would mean live accounts and cost, which need Siri Sanicum's approval. Simulated providers stay the default until that approval is given.

## Consequences

- Good: NGOs can see Indian-language options and plan for them; the translation lane has concrete candidates.
- Good: The custom provider is safe to offer before its adapter exists.
- Cost: The approved-host list needs a reviewer to keep it up to date.
- Cost: Catalogue facts go stale; recheck them against the vendor docs when an adapter is written.
