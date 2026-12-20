# ADR-016: Run the whole demo on deterministic, clearly labelled simulators

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-OPS-003, REQ-QA-002

**In plain words.** Fake but realistic stand-ins for AI, mail, calendar and meetings let anyone run the full demo without accounts or money, and the screens say clearly when something is simulated.

## Context

M1 and M2 must run without external credentials, and V2 says never to imply an external action succeeded without evidence. Tests need to inject timeouts, duplicate webhooks and disconnected accounts.

## Decision

Simulators implement the same adapter interfaces as real providers: simulated AI providers, mail, calendar, meetings, a sample SMS connector and a forms MCP server. They are deterministic, support fault injection, store records in sim tables and are labelled 'Simulated' in the UI. Live and simulated credentials, data and paths are kept apart.

## Alternatives considered

- **Use real free-tier accounts in the demo.** Needs credentials, can contact real people, and is not repeatable.
- **Mock only inside unit tests.** The demo and integration tests would not exercise the real flows.

## Consequences

- Good: Repeatable demo and CI.
- Good: Failure scenarios are easy to show.
- Cost: Simulators can drift from real provider behaviour; contract tests are needed in M3.
