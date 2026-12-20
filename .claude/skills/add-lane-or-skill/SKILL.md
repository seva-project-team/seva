---
name: add-lane-or-skill
description: Add an agent lane or a runtime message skill (ADR-009, ADR-029) with its hooks, fallback template and tests. Use when agents need a new kind of work or a new kind of message.
---
# Add a lane or a runtime skill

## A runtime skill (a new kind of message)

1. Add a `Skill(...)` to `SKILLS` in `backend/app/engine/skills.py`: id, version 1, task, gateway purpose, the only `fields` it may see, the `required` facts that must appear in the text, an English **and** a Kannada `body`, a prompt that ends with `_RULES`, the audiences it supports, and fictional `sample` facts.
2. Never put phone numbers, email addresses, other NGOs' data or private constraints in `fields` (REQ-SKL-003). The volunteer's name stays a `{name}` placeholder.
3. To change wording later, bump `version`: the activity log records which version wrote each message.
4. `tests/unit/test_skills_and_hooks.py` already checks every audience × language × channel variant against its own output check; add a case for anything special.
5. Add the user-facing strings it needs to the frontend through `t()` with a Kannada entry (`npm run i18n:check`).

## A lane (a new kind of work)

1. Write a handler in `backend/app/engine/lanes.py` that walks observe → plan → authorize → execute → validate → reconcile → report, never sleeps, and records when it wants to be woken (`Ctx.wait`). Register it in `HANDLERS` and declare the steps it uses in `lifecycle.LANE_STEPS` (`backend/app/engine/lifecycle.py`). Use only `c.step(...)` for steps and the waiting states in `lifecycle.WAITING`; if the pass executes anything, call `c.step("validate")` and check authoritative records (database rows or provider evidence) before it ends, or the worker rolls the pass back and retries it.
2. Every side effect goes through `actions.propose(...)`, which runs the before-hooks (Steward first), writes the outbox row and runs the after-hooks. Pass `skill=draft.ref()` and `facts=` for messages. Never call a connector directly.
3. Messages come from `skills.draft(...)`, never an inline prompt.
4. If an event should start the lane, add a handler to `EVENT_HOOKS` in `backend/app/engine/broker.py`. It must be idempotent: wake an existing task or use a `dedupe_key`.
5. Never add or reorder hooks from a lane. Changing the hook pipeline needs an ADR (`add-adr` skill).
6. Tests: a unit test for any pure rule, an integration test that drives the lane through `worker.drain()`, and a functional test for any API it adds. Tag each with `# Covers: REQ-...`.
