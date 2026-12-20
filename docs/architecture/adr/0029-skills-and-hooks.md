# ADR-029: Use versioned skills for agent tasks and deterministic hooks around every action

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-SKL-001 to REQ-SKL-011

**In plain words.** A skill is a tested recipe for one kind of task, such as writing a reminder for a first-time helper in Kannada on WhatsApp. A hook is an automatic checkpoint that always runs before or after an action, or when something happens, and that no AI can skip. Skills make agents consistent; hooks make them safe. We use the same two ideas for how Claude Code helps build Seva.

## Context

Lanes draft many similar messages: invitations, reminders, thank-yous, partnership notes, certificate messages, coordinator digests and Decision explanations. Writing each prompt inside lane code makes tone, length and language drift, and makes them hard to review or let NGOs customise. The Steward already checks permission, but other routine checks (quiet hours, frequency limits, redaction, both languages present, no private links in a message) were scattered across lanes. Events such as "offer accepted" or "volunteer cancelled" also need to start the right lane reliably. The project lead approved skills and hooks on 2026-12-20, including development-side hooks and skills for the team's own Claude Code use.

## Decision

**Runtime skills.**

- A skill is a versioned record: ID, version, task, supported audiences (student volunteer, first-time helper, NGO coordinator, college NSS officer), languages (English, Kannada), channels (WhatsApp short, SMS, email fuller), input schema, output constraints (maximum length, required fields, forbidden content) and template or prompt.
- Built-in skills: volunteer invitation, reminder, thank-you, NGO partnership note, certificate message, coordinator daily digest, Decision explanation.
- Skills receive only opaque, minimal facts: role, language, preferred channel, event details meant for that audience. Never phone numbers, emails or private constraints.
- Lanes choose a skill by task and audience and call the AI gateway with it; each skill has a model-free template fallback.
- NGOs can customise a skill's wording as an agency-scoped new version, checked by the same hooks. The Manager (and later the Learning lane) may propose skill changes only through the Manager suggestions flow (ADR-021).

**Runtime hooks.**

- A hook pipeline runs at three points, in a fixed order, as plain code:
  - *before an action*: Steward verdict, consent and quiet hours, frequency limits, privacy redaction, both languages present when the audience needs them;
  - *after an action*: output matches its skill (length, no promises we cannot keep, no private links), evidence recorded, activity log updated;
  - *on events*: typed events (OfferAccepted, CommitmentCancelled and others) trigger the right lane tasks.
- Hooks are registered by code, versioned, and cannot be skipped or reordered by a model. A failing before-hook blocks the action (fail closed); a failing after-hook stops further sends from that lane and raises a review item.
- The Steward stays the authority on permission; hooks wrap it rather than replace it.

**Development-side hooks and skills.**

- The repository's `.claude/` folder holds Claude Code hooks that run formatting, lint, type checks, the fast test suite, and README, STATUS and traceability checks before commits and pull requests.
- It also holds project skills for repeatable work: add a connector, add a requirement, add an ADR, add a lane or runtime skill. Each follows AGENTS.md and the docs-as-code rules (ADR-026).
- CI remains the authority: local hooks give early warnings and never replace CI checks.

## Alternatives considered

- **Prompts written inside each lane.** Fast to start, but drift, duplication and no customisation path.
- **Let the model self-check its output.** Not deterministic or testable, and can be talked out of its checks.
- **Put every check inside the Steward.** Mixes permission with formatting and evidence; the Steward would grow into a second application.
- **No development hooks, rely on CI only.** Slower feedback; more failed pull requests.

## Consequences

- Good: Consistent, reviewable messages in both languages, tuned to each audience and channel.
- Good: Safety checks run on every action and are easy to test.
- Good: NGOs can adjust wording without code changes, and improvements are measured through accept rates.
- Good: Contributors get the same checks locally that CI runs.
- Cost: A skill registry, versioning and a hook pipeline to build and maintain.
- Cost: Each new skill needs a template fallback, tests in both languages and output constraints.
- Cost: Local hooks add a few seconds to commits.
