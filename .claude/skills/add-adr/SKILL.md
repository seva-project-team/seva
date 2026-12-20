---
name: add-adr
description: Record a new architecture decision in docs/architecture/adr and link it everywhere it must appear. Use before building anything an accepted ADR does not already cover.
---
# Add an architecture decision record (ADR)

Seva builds only from accepted ADRs (AGENTS.md, ADR-026). Never rewrite an accepted ADR: to change a decision, add a new one that supersedes it.

1. Take the next free number from `docs/architecture/adr/` (`NNNN-short-slug.md`, four digits).
2. Use the house layout, in plain words first:
   - `# ADR-NNN: <decision as a verb phrase>`
   - `- Status: Proposed` (the project lead accepts it; then `Accepted`), `- Date:`, `- Requirements:` the REQ ids it serves
   - `**In plain words.**` two or three sentences a student volunteer could follow
   - `## Context`, `## Decision`, `## Alternatives considered`, `## Consequences` (Good / Cost bullets)
3. Add a row to the table in `docs/architecture/adr/README.md`.
4. In `docs/architecture/arc42.md`: add it to the §9 list, and touch the sections it changes (building blocks §5, runtime §6, crosscutting concepts §8, risks §11).
5. If it needs new requirements, use the `add-requirement` skill, and name the ADR in each requirement's Source line.
6. If it needs a diagram, add a Mermaid file under `docs/architecture/diagrams/` and link it from arc42.
7. Open the PR with the `open-pr` skill. A Proposed ADR can merge; code that depends on it waits until it is Accepted.
