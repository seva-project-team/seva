---
name: add-requirement
description: Add or change a numbered requirement in docs/requirements and keep traceability green. Use when a feature needs a new REQ id or acceptance criterion.
---
# Add a requirement

1. Pick the area file in `docs/requirements/` (identity, scheduling, ai-providers, ...). Use the next free id, `REQ-<AREA>-NNN`.
2. Write it in the house format:
   - `## REQ-XXX-NNN: Short title`
   - `- **Priority:** M1|M2|M3|...` and `- **Source:** ...`, naming who asked and the ADR
   - One "The system shall ..." sentence.
   - `**Acceptance criteria**` as Given / When / Then bullets.
3. Update the count in `docs/requirements/README.md` (the area table and the total) and the count in `docs/architecture/arc42.md` §1.
4. Name the id in the tests that prove it: `# Covers: REQ-XXX-NNN` (Python) or `// Covers: ...` (TypeScript).
5. Run `python3 scripts/trace.py`.
   - If it says an M1 id is now covered, run `python3 scripts/trace.py --write-baseline`. The baseline only ever shrinks.
   - Always refresh the matrix: `python3 scripts/trace.py --markdown docs/requirements/TRACEABILITY.md`.
6. Never tag a test with an id it doesn't actually prove.
