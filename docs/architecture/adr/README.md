# Architecture decision records

Each file records one decision: its context, the decision, the alternatives we rejected and the consequences. All are accepted as of 2026-12-20, when the design was frozen. To change a decision, add a new ADR that supersedes the old one; never rewrite an accepted ADR.

| ADR | Decision | Status |
| --- | --- | --- |
| [ADR-001](0001-modular-monolith.md) | Build a modular monolith with three runtime roles | Accepted |
| [ADR-002](0002-technology-stack.md) | Use Python and FastAPI, React and TypeScript, and PostgreSQL | Accepted |
| [ADR-003](0003-postgres-job-queue.md) | Use a PostgreSQL job table with leases instead of a workflow engine | Accepted |
| [ADR-004](0004-volunteer-first-identity.md) | Use one volunteer-first identity with many memberships | Accepted |
| [ADR-005](0005-tenant-isolation-rls.md) | Isolate NGOs with agency keys and PostgreSQL row-level security | Accepted |
| [ADR-006](0006-restricted-scheduling-service.md) | Check cross-NGO conflicts only through a restricted scheduling service | Accepted |
| [ADR-007](0007-matching-broker-events.md) | Match through a broker using typed events and opaque IDs | Accepted |
| [ADR-008](0008-manager-desired-state.md) | Let the Manager own the desired state and a dependency graph | Accepted |
| [ADR-009](0009-lane-lifecycle.md) | Give every lane the same seven-step lifecycle and task contract | Accepted |
| [ADR-010](0010-deterministic-steward.md) | Enforce policy with a deterministic Steward | Accepted |
| [ADR-011](0011-personal-agents-recommend-only.md) | Make personal agents recommend-only by default, never auto-accept | Accepted |
| [ADR-012](0012-transactional-outbox.md) | Send side effects through a transactional outbox with idempotency keys | Accepted |
| [ADR-013](0013-ai-gateway-provider-adapters.md) | Reach models only through an AI gateway and provider adapters | Accepted |
| [ADR-014](0014-connector-registry-manifests.md) | Describe connectors with manifests and per-action permission modes | Accepted |
| [ADR-015](0015-mcp-allowlisted-tools.md) | Use MCP for approved tools, and treat tool output as untrusted | Accepted |
| [ADR-016](0016-simulators-first.md) | Run the whole demo on deterministic, clearly labelled simulators | Accepted |
| [ADR-017](0017-manual-ngo-verification.md) | Verify NGOs by a platform reviewer, simulated in the demo | Accepted |
| [ADR-018](0018-certificates-and-share-links.md) | NGOs own their certificates; volunteers own their share links | Accepted |
| [ADR-019](0019-data-retention.md) | Use fictional data only; purge deleted accounts after 30 days | Accepted |
| [ADR-020](0020-phone-first-bilingual-pwa.md) | Build a phone-first PWA in English and Kannada | Accepted |
| [ADR-021](0021-manager-suggestions.md) | Route Manager suggestions to lane owners, checked by the Steward | Accepted |
| [ADR-022](0022-time-and-intervals.md) | Store times in UTC as half-open intervals | Accepted |
| [ADR-023](0023-authentication.md) | Sign in with phone OTP; demo identities only outside production | Accepted |
| [ADR-024](0024-insights-from-records.md) | Compute Insights from stored records, never by a model | Accepted |
| [ADR-025](0025-ngo-discovery-agent.md) | Park the NGO discovery agent; require human-approved first contact | Superseded by ADR-031 (timing) |
| [ADR-026](0026-docs-as-code.md) | Keep requirements, architecture and ADRs as markdown in the repository | Accepted |
| [ADR-027](0027-indian-and-custom-ai-providers.md) | List Indian-language and custom AI providers; guard custom addresses against SSRF | Accepted |
| [ADR-028](0028-design-system-and-headless-components.md) | Build the UI from design tokens, Radix headless primitives and Lucide icons | Accepted |
| [ADR-029](0029-skills-and-hooks.md) | Use versioned skills for agent tasks and deterministic hooks around every action | Accepted |
| [ADR-030](0030-bounded-self-learning.md) | Improve Seva through a bounded, recursive self-learning loop | Accepted |
| [ADR-031](0031-plan-growth-features.md) | Plan the growth features now: social sharing, NGO discovery, NGO network and the marketplace map | Accepted |
| [ADR-032](0032-hosted-review-demo.md) | Host a review demo as one container on a free web host | Accepted |
