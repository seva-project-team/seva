# Agent skills and hooks

Area code `SKL`. Status of every requirement: Accepted, 2026-12-20. Decision record: [ADR-029](../architecture/adr/0029-skills-and-hooks.md).

## REQ-SKL-001: Versioned skill library

- **Priority:** M2
- **Source:** Project decision 2026-12-20; ADR-029

The system shall provide a versioned library of agent skills, each with an ID, version, task, audiences, languages, channels, input schema, output constraints and a model-free template fallback, including at least volunteer invitation, reminder, thank-you, NGO partnership note, certificate message, coordinator daily digest and Decision explanation.

**Acceptance criteria**

- Given the seed, when the skill library is listed, then all seven built-in skills appear with a version and their supported audiences, languages and channels.
- Given the AI gateway is unavailable, when a lane uses a skill, then the template fallback produces a valid message.

## REQ-SKL-002: Audience, language and channel adaptation

- **Priority:** M2
- **Source:** ADR-029

A skill shall adapt tone, length, language (English or Kannada) and channel (WhatsApp short, SMS, email fuller) to its audience: student volunteer, first-time helper, NGO coordinator or college NSS officer.

**Acceptance criteria**

- Given a reminder for a first-time helper who prefers Kannada on WhatsApp, when drafted, then it is in Kannada and within the skill's WhatsApp length limit.
- Given the same reminder for an NSS officer by email, when drafted, then it uses the email form and the officer's language.

## REQ-SKL-003: Opaque, minimal inputs

- **Priority:** M2
- **Source:** ADR-029; REQ-PRV-006

Skills shall receive only opaque, minimal facts (role, language, preferred channel, audience-appropriate event details) and never phone numbers, email addresses or private constraints.

**Acceptance criteria**

- Given any skill call, when its sanitized input is inspected, then it contains no phone number, email address or other NGO's data.

## REQ-SKL-004: NGO customisation of skills

- **Priority:** M2
- **Source:** ADR-029

An NGO admin shall be able to customise a skill's wording as an agency-scoped new version, which passes the same hooks and can be rolled back, without affecting other NGOs.

**Acceptance criteria**

- Given NGO A customises the invitation skill, when NGO B sends an invitation, then B uses the platform version.
- Given a customised version that removes a required field, when saved, then it is rejected with the reason.

## REQ-SKL-005: Skill improvements through Manager suggestions

- **Priority:** M2 (suggestions), M5 (Learning lane)
- **Source:** ADR-029; ADR-021

Changes to a skill proposed by the Manager or the Learning lane shall go through the Manager suggestions flow (Steward check, then owner accepts, edits or dismisses) and be evidenced by observed outcomes such as reply rates.

**Acceptance criteria**

- Given a proposed skill change, when the owner has not accepted it, then lanes keep using the current version.

## REQ-SKL-006: Before-action hooks

- **Priority:** M2
- **Source:** ADR-029; ADR-010

Before every side effect, the system shall run, in a fixed order, the Steward verdict, consent and quiet-hours checks, frequency limits, privacy redaction and a check that both languages are present when the audience needs them; any failure blocks the action.

**Acceptance criteria**

- Given a reminder scheduled inside the volunteer's quiet hours, when the before-hooks run, then it is deferred and not sent.
- Given a bilingual audience and a message only in English, when the before-hooks run, then the action is blocked with the reason.

## REQ-SKL-007: After-action hooks

- **Priority:** M2
- **Source:** ADR-029

After every side effect, the system shall check the output against its skill (length, no promises the NGO has not authorised, no private links), record evidence and update the activity log; a failed check stops further sends from that lane and raises a review item.

**Acceptance criteria**

- Given a sent message containing a private meeting link to a public audience, when the after-hooks run, then the lane pauses and a review item appears.
- Given any sent message, when the activity log is opened, then the skill ID and version, the hooks run and the evidence are listed.

## REQ-SKL-008: Event hooks trigger lanes

- **Priority:** M2
- **Source:** ADR-029; REQ-AGT-007

Typed events such as OfferAccepted and CommitmentCancelled shall trigger the registered lane tasks through event hooks, exactly once per event.

**Acceptance criteria**

- Given a CommitmentCancelled event for a lead, when processed, then one replacement recruitment task is created, even if the event is delivered twice.

## REQ-SKL-009: Hooks are deterministic and cannot be skipped

- **Priority:** M2
- **Source:** ADR-029

Hooks shall be plain code registered and versioned by the platform, run in a fixed order, and impossible for a model, skill or prompt to skip, reorder or disable.

**Acceptance criteria**

- Given a model output that asks to skip a check, when processed, then all hooks still run and the attempt is logged.
- Given the hook registry, when tests run, then each hook has unit tests for pass and fail cases.

## REQ-SKL-010: Development hooks for Claude Code

- **Priority:** Dev tooling (build next, not an M1 product gate)
- **Source:** ADR-029; REQ-OPS-002

The repository shall include Claude Code hooks in `.claude/` that run formatting, lint, type checks, the fast test suite, and README, STATUS and traceability checks before commits and pull requests; CI remains the authority.

**Acceptance criteria**

- Given a change with a formatting error, when Claude Code tries to commit, then the hook reports it before the commit.
- Given a new requirement with no traceability entry, when the pre-PR hook runs, then it warns.

## REQ-SKL-011: Development skills for repeatable work

- **Priority:** Dev tooling (build next, not an M1 product gate)
- **Source:** ADR-029; ADR-026

The repository shall include Claude Code project skills for adding a connector, a requirement, an ADR, and a lane or runtime skill, each following AGENTS.md and the docs-as-code rules.

**Acceptance criteria**

- Given the "add a requirement" skill, when used, then the new requirement gets the next free ID in its area file, Given/When/Then criteria and a traceability entry.
