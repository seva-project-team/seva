# Seva

Seva is a volunteer management system for NGOs, built as a VTU project in Shivamogga.
One volunteer keeps **one account** and can help **many NGOs**. Each NGO works in its own
isolated workspace, and background **agents** do routine staffing work, asking a person only
when a decision falls outside the NGO's rules.

Everything in this repository uses **fictional data** and **simulated** AI providers and
connectors. No real email, booking, payment or AI call happens.

## Run it

**With Docker (one command):**

```bash
docker compose up --build
# open http://localhost:8000 and pick a demo identity (password for all: seva-demo)
```

This starts PostgreSQL, runs migrations and the repeatable demo seed, then starts the API
(which also serves the web app) and the background worker.

**Without Docker** (needs Python 3.13, [uv](https://docs.astral.sh/uv/), Node 22, PostgreSQL 16):

```bash
sudo -u postgres psql -f infra/db-init.sql     # roles + database (once)
make setup && make reset                        # dependencies, migrations, seed
make api      # terminal 1: http://localhost:8000
make worker   # terminal 2: background agents
make test     # unit + integration + functional suites, coverage gate, traceability, frontend checks
```

## The M1 demo story

| Who (demo identity) | What to try |
|---|---|
| Asha, `asha@seva.demo` | Volunteer. Join the second NGO, apply to both Saturday shifts, accept one, then see the **private conflict** on the other. Check *My calendar* and *Passport*. |
| Lakshmi, `lakshmi@seva.demo` | Coordinator of Malnad Learning Trust. Offer places, ask the agent to staff a shift, record attendance. |
| Farah, `farah@seva.demo` | Admin of Tunga Digital Seva. Sees only her NGO's roster: never Asha's other NGO. |
| Ravi, `ravi@seva.demo` | Volunteers at one NGO and coordinates the other: switch workspace from the side menu. |
| Nikhil, `nikhil@seva.demo` | New person with no NGO yet. |
| Priya, `reviewer@seva.demo` | Platform reviewer: verifies new NGOs (simulated). |

The yellow bar at the top is demo-only: it moves the demo clock forward and runs the worker on demand.

To replay the whole story automatically, including killing the worker mid-invitation and proving
no duplicate email is sent: `make demo` (with the API running and the worker stopped).

## Repository map

```
backend/   FastAPI app, SQLAlchemy models, Alembic migrations, agents, tests
  app/domain/placement.py   apply → offer → accept → attend, with private overlap checks
  app/engine/               Manager, Steward, lanes, broker, outbox, AI gateway
  app/providers/            AI provider adapters (two simulated ones)
  app/connectors/           connector manifests, simulated mail/calendar/meet, MCP client
  migrations/security.py    row-level security policies and private SQL functions
frontend/  React + TypeScript web app (English and Kannada)
infra/     database bootstrap
docs/      specification (V2 is authoritative), status, backlog
```

## Where to read more

- `docs/requirements/`: the authoritative requirements (REQ IDs, Given/When/Then).
- `docs/STATUS.md`: what works today, test results, what's next.
- `docs/BACKLOG.md`: frozen priority order.
- `docs/architecture/`: the arc42 design document, C4 diagrams and ADRs.
