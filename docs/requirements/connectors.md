# Connectors and MCP

Area code `CON`. Status of every requirement: Accepted, 2026-12-20.

## REQ-CON-001: Manifest-driven catalogue

- **Priority:** M1
- **Source:** V2 §6; ADR-014

Connectors shall be declared by manifests (ID, version, category, auth, config schema, actions, scopes, schemas, risk, rate limits, webhook and idempotency support, health check), and adding a conforming manifest shall make it visible without UI or domain changes.

**Acceptance criteria**

- Given a new manifest file, when the app restarts, then it appears in Settings, Connectors.

## REQ-CON-002: Definition versus account grant

- **Priority:** M1
- **Source:** V2 §6

The system shall distinguish catalogue entries, configured accounts and permitted actions, support several accounts per provider, and show owner, capabilities, grant expiry and disconnect effects.

**Acceptance criteria**

- Given two mail accounts, when routing is set, then each action uses its chosen account.

## REQ-CON-003: Per-action permission modes

- **Priority:** M1
- **Source:** V2 §6; ADR-014

Each connector action shall have a mode (disabled, draft only, ask when required, execute within rules) scoped by lane, audience, time, recipient count, consent, budget and activity, with a plain-language summary.

**Acceptance criteria**

- Given an action in draft-only mode, when a lane runs it, then a draft is created and nothing is sent.

## REQ-CON-004: MCP with allowlist and pinned tools

- **Priority:** M3
- **Source:** V2 §6; ADR-015

MCP servers shall be registered by admins with validated endpoints and auth; tools shall be inspected, selected and version-pinned; new or changed tools denied by default; private addresses, unsafe redirects and local commands blocked.

**Acceptance criteria**

- Given a registered server adds a tool, when an agent tries it, then the call is denied until an admin approves it.

## REQ-CON-005: Credential and webhook safety

- **Priority:** M1
- **Source:** V2 §6

Credentials shall be agency-scoped and encrypted; authorization enforced on each call outside the model; webhooks signature-checked with replay windows, deduplicated, tolerant of out-of-order updates and reconciled when missed; no raw tokens in prompts, browser storage, logs or traces.

**Acceptance criteria**

- Given a webhook with a bad signature, when received, then it is rejected.

## REQ-CON-006: Personal connectors

- **Priority:** M3
- **Source:** V2 §6

Volunteers may connect personal calendar free/busy and, with separate consent, email or calendar writes; no agency may read a volunteer's connected accounts; revocation invalidates pending calls immediately; the internal calendar works without third-party accounts.

**Acceptance criteria**

- Given Priya revokes her calendar grant, when a pending call runs, then it fails closed.

