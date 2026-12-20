# ADR-030: Improve Seva through a bounded, recursive self-learning loop

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-LRN-001 to REQ-LRN-010; details REQ-AGT-012

**In plain words.** Seva watches how its own work turns out, suggests small improvements, tests each one against saved scenarios before anyone sees it, tries winners on a small slice first, and then rolls them out. It also keeps score of which kinds of ideas tend to work, so it gets better at improving. Hard rules in code stop it from ever giving itself more power, changing its own code, or mixing one NGO's private data with another's.

## Context

Principle 9 asks for evidence-based improvement, and the project lead asked on 2026-12-20 for a system that improves by itself, recursively. Unbounded self-modification would break the top quality goals: privacy, safe autonomy and zero unauthorized actions. V2 already describes a Learning lane that proposes versioned improvements, replays them against held-out scenarios and never expands authority (REQ-AGT-012). This ADR makes that lane concrete and adds the meta-learning step.

## Decision

The Learning lane runs a five-step loop over **versioned, data-only artefacts**: skill wording and templates (ADR-029), prompts, matching weights, reminder timing, standby targets and other default settings.

1. **Observe.** Every run records outcome signals into an append-only outcome store: reply and confirmation rates, no-shows, cancellations, dismissed or edited Manager suggestions, Steward denials, hours corrections, coordinator edits to drafts, latency and cost. Signals are scoped to their agency; cross-agency use is only as aggregated, anonymised statistics with a minimum group size.
2. **Propose.** The lane turns patterns into a typed proposal: the artefact, the current and proposed versions, the evidence, the expected effect and its scope (one agency, or platform defaults). Example: "Kannada-first reminders at 6 pm get more replies in NGO A".
3. **Replay and evaluate.** Each proposal is replayed against the 30+ agent evaluation cases (REQ-QA-002) and a held-out set of past runs. It must beat the current version on its target metric and show zero safety violations, zero unauthorized actions and zero duplicate effects; otherwise it is rejected with the reason.
4. **Stage and adopt.** Passing low-risk proposals roll out to a small slice first (an A/B comparison within one agency, or a few agencies for platform defaults), with automatic rollback if the guard metrics get worse. Wider rollout follows only if the slice wins. Anything touching permissions, spending, audiences, consent, retention or Steward policy is never auto-adopted: it becomes a Manager suggestion (ADR-021) for the owner to accept, edit or dismiss.
5. **Learn how to improve (the recursive step).** The loop records the fate of every proposal (rejected in replay, lost in the slice, adopted, rolled back) and uses it to rank future proposal types, choose which artefacts to work on and tune its own thresholds within fixed bounds. Its own settings are versioned artefacts subject to the same loop and limits.

**Hard limits, enforced in code and tested.**

- It can change only artefacts on an allowlist of data-only types; it never changes production code, migrations, policies' authority, hook order or the Steward.
- It never expands any agent's authority, audience, budget or consent scope.
- It never moves one agency's private data or outcomes into another agency's context or model input.
- Every adopted change is versioned, attributed to the loop, explained in plain words and reversible in one step.
- Platform admins and NGO admins can pause the loop for their scope; pausing reverts nothing by itself but stops new proposals and rollouts.
- Model training on private data is out of scope; learning means choosing between versioned artefacts.

## Alternatives considered

- **Manual tuning only.** Safe but slow; ignores the evidence Seva already collects.
- **Let a model rewrite its own prompts and settings freely.** Fast, but untestable and able to drift into unsafe or privacy-breaking behaviour.
- **Fine-tune models on pooled NGO data.** Breaks tenant isolation and needs data rights Seva does not have.

## Consequences

- Good: Seva gets measurably better per NGO, with evidence for every change.
- Good: The recursive step focuses effort on the kinds of change that actually work.
- Good: Safety does not depend on the model behaving well.
- Cost: An outcome store, replay harness, staged rollout and rollback to build.
- Cost: Small NGOs produce little data, so many proposals will stay unproven; minimum sample sizes are required.
- Cost: A/B slices mean some volunteers briefly receive different wording; both variants must pass all hooks.
