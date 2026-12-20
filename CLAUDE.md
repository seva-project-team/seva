# CLAUDE.md

Follow [AGENTS.md](AGENTS.md): it is the single source of rules for building Seva.

Quick reminders: every change ships with unit, integration and functional tests and goes through a PR;
keep README.md current;
deterministic tools before models; `make lint && make test` before calling anything done;
simulated providers and fictional data only; every new table needs a row-level security policy; every
user-visible string goes through `t()` with a Kannada entry. Design and ADRs:
`docs/architecture/` (arc42 + C4); build only from accepted ADRs.
