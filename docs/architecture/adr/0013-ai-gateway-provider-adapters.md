# ADR-013: Reach models only through an AI gateway and provider adapters

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-AIP-001, REQ-AIP-002, REQ-AIP-003, REQ-AIP-004

**In plain words.** No part of Seva talks to an AI company directly. Everything goes through one gateway that picks the right model and settings, like a travel desk that books whichever airline the policy allows.

## Context

Principle 7: provider-independent model and effort. V2 forbids vendor SDKs and fixed model names in workflows, and asks for per-scope configuration, budgets and honest capability display.

## Decision

A ProviderAdapter interface covers discovery, credential validation, capabilities, generation, structured output, tool calling, usage, cancellation and normalised errors. Adapters live in a versioned registry with contract tests. Settings resolve run override, lane override, agency default, platform default, inside the authenticated scope only, never crossing personal and NGO credentials. Effort controls show only what the model supports. Config is pinned per run. The demo ships two simulated providers (Lantern and Banyan) with different effort levels.

## Alternatives considered

- **Call one vendor SDK directly.** Locks Seva to one vendor and breaks the free demo.
- **A third-party routing service only.** Adds a dependency and hides capability differences.

## Consequences

- Good: Adding a provider needs no change to any lane.
- Good: Tests run deterministically on simulators.
- Cost: Each new provider needs its own adapter and contract tests.
- Cost: Capability data must be kept honest; unknown stays unknown.
