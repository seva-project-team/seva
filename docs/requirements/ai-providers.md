# AI providers, models and effort

Area code `AIP`. Status of every requirement: Accepted, 2026-12-20.

## REQ-AIP-001: No vendor SDK in domain code

- **Priority:** M1
- **Source:** V2 §5; ADR-013

No workflow or lane shall import a vendor SDK or depend on a fixed model name; all model calls go through the AI gateway and a provider adapter.

**Acceptance criteria**

- Given a new test provider, when it is registered, then no lane file changes.

## REQ-AIP-002: Settings precedence within scope

- **Priority:** M1
- **Source:** V2 §5

The gateway shall resolve run override, then lane override, agency default and platform default, within the authenticated scope only, never falling back between personal and agency credentials.

**Acceptance criteria**

- Given a lane override exists, when that lane calls the gateway, then the override's model is used.

## REQ-AIP-003: Honest effort controls

- **Priority:** M1
- **Source:** V2 §5

The UI shall offer only the effort levels the selected model supports, with native names, disable the control with a reason for models without effort, and omit unsupported fields from requests.

**Acceptance criteria**

- Given a model without effort, when selected, then the control is disabled and the adapter request has no effort field.

## REQ-AIP-004: Pinned, versioned config and budgets

- **Priority:** M1
- **Source:** V2 §5

Settings shall be versioned, pinned per run, rechecked for revocation before calls, and enforce per-scope quotas and budgets with bounded retries and only explicitly permitted fallbacks.

**Acceptance criteria**

- Given settings change, when the worker restarts, then new runs use the new version and old runs keep their pinned version.

## REQ-AIP-005: Provider catalogue and accounts

- **Priority:** M1 (two simulators), M3 (real adapters)
- **Source:** V2 §5

The system shall show a provider catalogue with honest states (Available, Requires setup, Connected, Unhealthy, Disabled, Planned), let admins add named accounts with write-only secrets, test, rotate, disable and delete them, and list discovered models with verified capabilities.

**Acceptance criteria**

- Given an unimplemented provider, when listed, then it shows Planned, not Available.

## REQ-AIP-006: Traces and cost

- **Priority:** M1
- **Source:** V2 §5

Each model call shall record provider, account label, model, requested and applied effort, tokens, cost when known and a sanitized trace, with no raw secrets.

**Acceptance criteria**

- Given a call, when its trace is viewed, then no credential appears.

