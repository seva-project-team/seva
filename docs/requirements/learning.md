# Self-learning loop

Area code `LRN`. Status of every requirement: Accepted, 2026-12-20. Decision record: [ADR-030](../architecture/adr/0030-bounded-self-learning.md). These requirements detail REQ-AGT-012.

## REQ-LRN-001: Outcome store

- **Priority:** M2
- **Source:** Project decision 2026-12-20; ADR-030

The system shall record outcome signals from every run in an append-only, agency-scoped store: reply and confirmation rates, no-shows, cancellations, dismissed or edited Manager suggestions, Steward denials, hours corrections, coordinator edits to drafts, latency and cost.

**Acceptance criteria**

- Given a completed run, when the outcome store is queried for it, then each listed signal is present with its run, lane, skill version and agency.
- Given NGO A staff, when they query outcomes, then no NGO B outcomes are returned.

## REQ-LRN-002: Typed improvement proposals

- **Priority:** M3 (stretch)
- **Source:** ADR-030

The Learning lane shall create typed proposals naming the artefact, current and proposed versions, evidence, expected effect and scope (one agency or platform defaults).

**Acceptance criteria**

- Given a proposal, when viewed, then it shows its evidence in plain words and links to the outcome records behind it.

## REQ-LRN-003: Allowlisted, data-only artefacts

- **Priority:** M3 (stretch)
- **Source:** ADR-030

Proposals shall target only allowlisted, versioned, data-only artefacts (skill wording and templates, prompts, matching weights, reminder timing, standby targets, default settings) and never production code, migrations, Steward policy authority or hook order.

**Acceptance criteria**

- Given a proposal targeting a Steward rule or hook order, when validated, then it is rejected before replay.

## REQ-LRN-004: Replay against evaluations and past runs

- **Priority:** M3 (stretch)
- **Source:** ADR-030; REQ-QA-002

Each proposal shall be replayed against the agent evaluation cases and a held-out set of past runs, and pass only if it beats the current version on its target metric with zero safety violations, zero unauthorized actions and zero duplicate effects.

**Acceptance criteria**

- Given a proposal that improves replies but causes one quiet-hours violation in replay, when evaluated, then it is rejected with that reason.

## REQ-LRN-005: Staged adoption with automatic rollback

- **Priority:** M3 (stretch)
- **Source:** ADR-030

Passing low-risk proposals shall roll out to a small slice first, with guard metrics and automatic rollback, and widen only if the slice wins with a minimum sample size.

**Acceptance criteria**

- Given a slice where no-shows rise past the guard threshold, when monitored, then the change rolls back automatically and the rollback is logged.
- Given a slice below the minimum sample size, when the window ends, then the proposal stays unproven and is not widened.

## REQ-LRN-006: Human approval for sensitive changes

- **Priority:** M3 (stretch)
- **Source:** ADR-030; ADR-021

Any proposal touching permissions, spending, audiences, consent, retention or Steward policy shall never be auto-adopted; it becomes a Manager suggestion that the owner accepts, edits or dismisses.

**Acceptance criteria**

- Given a proposal to widen a recruitment audience, when it passes replay, then it appears as a Manager suggestion and is not applied.

## REQ-LRN-007: Recursive meta-learning within bounds

- **Priority:** M4 (stretch)
- **Source:** ADR-030

The loop shall record the fate of every proposal (rejected, lost in slice, adopted, rolled back) and use it to rank future proposal types and tune its own thresholds within fixed bounds; its own settings are versioned artefacts subject to the same limits.

**Acceptance criteria**

- Given a proposal type rejected repeatedly, when the next cycle plans, then that type is ranked lower.
- Given the loop tries to set its own threshold outside the fixed bounds, when validated, then the change is rejected.

## REQ-LRN-008: Hard limits enforced in code

- **Priority:** M2 (limits and tests), M3 (with the loop)
- **Source:** ADR-030

The loop shall never expand any agent's authority, audience, budget or consent scope, never change production code, and never move one agency's private data or outcomes into another agency's context; cross-agency learning uses only anonymised aggregates with a minimum group size.

**Acceptance criteria**

- Given an attempted change that raises a lane's budget, when validated, then it is rejected and logged.
- Given a cross-agency statistic with fewer agencies than the minimum, when computed, then it is not used.

## REQ-LRN-009: Explainable and reversible changes

- **Priority:** M3 (stretch)
- **Source:** ADR-030

Every adopted change shall be versioned, attributed to the loop, explained in plain words, visible in the activity log and Insights, and reversible in one step by the scope's admin.

**Acceptance criteria**

- Given an adopted change, when the admin clicks revert, then the previous version is active for new runs and the revert is audited.

## REQ-LRN-010: Pause per scope

- **Priority:** M3 (stretch)
- **Source:** ADR-030

Platform admins and NGO admins shall be able to pause the loop for their scope, stopping new proposals and rollouts without reverting adopted changes.

**Acceptance criteria**

- Given NGO A pauses learning, when the next cycle runs, then no proposal or rollout touches NGO A, and other agencies continue.
