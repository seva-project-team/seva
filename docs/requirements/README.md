# Seva requirements

These files are the source of truth for what Seva must do. They replace SEVA_MASTER_PROMPT_V2.md, which was broken down into the requirements below on 2026-12-20, together with the project decisions made that day. The architecture that meets them is in [../architecture/](../architecture/).

## Conventions

- **ID**: `REQ-<AREA>-<NNN>`, stable forever. A removed requirement keeps its ID with status Withdrawn.
- **Statement**: one "shall" sentence.
- **Priority**: M1 and M2 are committed; "First after M1" marks the passport and Insights priority; M3 to M5 are stretch; "Next" marks planned features not yet built; "After pilot" is parked.
- **Acceptance**: Given/When/Then criteria a test can check.
- **Traceability**: each test names the REQ IDs it covers (for example in its docstring); ADRs and pull requests list the IDs they touch; CI builds a coverage matrix (REQ-QA-005).
- Changes go through pull requests only.

## Product principles

1. One volunteer identity across many NGOs. 2. Isolated NGO workspaces. 3. Personal volunteer agents and NGO management agents. 4. Manager and Steward orchestration. 5. Autonomous plan, execute and validate. 6. Humans only when needed. 7. Provider-independent model and effort. 8. MCP and a connector catalogue. 9. Evidence-based improvement. 10. A production-grade lifecycle.

## Project decisions (2026-12-20)

- M1 and M2 are committed; M3 to M5 are stretch.
- Volunteer-first identity wins where V2 conflicted.
- Personal agents are recommend-only by default; auto-apply later behind consent; never auto-accept.
- NGO verification is manual by a platform reviewer, simulated in the demo.
- NGOs issue and revoke only their own certificates; volunteers own share links.
- Fictional data only; deleted accounts purged after 30 days with anonymised hours.
- English and Kannada everywhere, Kannada flagged for native review; phone-first.
- Approved: agent skills and hooks, including development-side Claude Code hooks and skills (ADR-029).
- Approved: a bounded, recursive self-learning loop with hard limits in code (ADR-030).
- Approved: Manager suggestions; NGO discovery agent with human-approved first contact.
- Priority after M1: passport and simple Insights (both built).
- Un-parked (2026-12-20, ADR-031): social sharing, NGO discovery agent, NGO network and marketplace map are planned next, one PR each.

## Areas

| File | Area | Requirements |
| --- | --- | --- |
| [identity.md](identity.md) | Identity, accounts and roles | 8 (REQ-IDN-001 to REQ-IDN-008) |
| [ngo-workspace.md](ngo-workspace.md) | Agency workspace and lifecycle | 9 (REQ-NGO-001 to REQ-NGO-009) |
| [marketplace.md](marketplace.md) | Marketplace and matching | 7 (REQ-MKT-001 to REQ-MKT-007) |
| [scheduling.md](scheduling.md) | Scheduling and commitments | 7 (REQ-SCH-001 to REQ-SCH-007) |
| [agents.md](agents.md) | Agents: Manager, lanes, Steward, personal agents | 12 (REQ-AGT-001 to REQ-AGT-012) |
| [ai-providers.md](ai-providers.md) | AI providers, models and effort | 7 (REQ-AIP-001 to REQ-AIP-007) |
| [connectors.md](connectors.md) | Connectors and MCP | 6 (REQ-CON-001 to REQ-CON-006) |
| [privacy-security.md](privacy-security.md) | Privacy and security | 8 (REQ-PRV-001 to REQ-PRV-008) |
| [reliability.md](reliability.md) | Reliability | 6 (REQ-REL-001 to REQ-REL-006) |
| [passport.md](passport.md) | Hours, passport and certificates | 6 (REQ-PAS-001 to REQ-PAS-006) |
| [ui.md](ui.md) | User interface, languages and accessibility | 7 (REQ-UIX-001 to REQ-UIX-007) |
| [insights.md](insights.md) | Insights and metrics | 3 (REQ-INS-001 to REQ-INS-003) |
| [operations.md](operations.md) | Deployment, operations and documentation | 6 (REQ-OPS-001 to REQ-OPS-006) |
| [verification.md](verification.md) | Verification, demos and field evaluation | 5 (REQ-QA-001 to REQ-QA-005) |
| [skills-hooks.md](skills-hooks.md) | Agent skills and hooks | 11 (REQ-SKL-001 to REQ-SKL-011) |
| [learning.md](learning.md) | Self-learning loop | 12 (REQ-LRN-001 to REQ-LRN-012) |

Total: 120 requirements.
