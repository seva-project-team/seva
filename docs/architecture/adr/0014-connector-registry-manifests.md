# ADR-014: Describe connectors with manifests and per-action permission modes

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-CON-001, REQ-CON-002, REQ-CON-003

**In plain words.** Each outside service (mail, calendar, WhatsApp) is described by a small JSON file. Seva builds its setup screen from that file, and admins choose for each action whether agents may never, draft, ask or act.

## Context

V2 wants a catalogue of many connectors where adding a conforming one changes no navigation or domain code, and where provider permission is separate from authority delegated to agents.

## Decision

Manifests declare ID, version, category, auth, config schema, actions, scopes, input and output schemas, risk, rate limits, webhook support, idempotency support and health check. Catalogue entries, configured accounts and permitted actions are distinct; several accounts per provider are allowed. Each action has a mode: disabled, draft only, ask when required, execute within rules, scoped by lane, audience, time, recipient count, consent, budget and activity. The internal calendar works without any third-party account.

## Alternatives considered

- **Hard-coded integrations.** Every new service needs UI and domain changes.
- **A single on/off switch per connector.** Too coarse: sending a reminder and messaging a new college carry very different risk.

## Consequences

- Good: Catalogue grows without touching core code.
- Good: Plain-language permission summary per action.
- Cost: Manifest schema must be versioned and validated.
- Cost: Generated setup screens are less tailored than hand-built ones.
