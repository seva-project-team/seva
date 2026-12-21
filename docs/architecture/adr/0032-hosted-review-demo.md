# ADR-032: Host a review demo as one container on a free web host

- Status: Accepted
- Date: 2026-12-21
- Requirements: REQ-OPS-007 (and REQ-OPS-001, REQ-OPS-004 for what it is not)

**In plain words.** The project lead wants to send people a link so they can try Seva without installing
anything. We pack the whole demo (database, API and worker) into one container and run it on Render's free
plan. It only ever holds fictional demo data, and every restart puts that data back to the start.

## Context

Until now Seva ran only on a laptop with `make up` (REQ-OPS-001). Reviewers (teachers, NGO staff, other
students) need a web address instead. The hosted pilot in REQ-OPS-004 (managed PostgreSQL, a separate worker,
backups, alerts) is M5 stretch work and costs money every month; it is for real data, which a review demo
must never hold. Free web hosts give one container with about 512 MB of memory and no persistent disk, and
they put it to sleep when nobody visits.

## Decision

- `Dockerfile.demo` builds one image from the same pinned PostgreSQL 16.16, Python 3.13.18, Node and uv
  versions as the main image. PostgreSQL's schema is created at build time; `infra/demo/start.sh` starts
  PostgreSQL, reseeds the fictional demo data (`app.seed --reset`), runs the worker in the background and the
  API in the foreground on `$PORT`.
- The API and worker still connect as `seva_app`, the non-owner role, so row-level security works exactly as
  in every other environment. The database listens only inside the container.
- `SEVA_ENV=demo`: demo sign-in and simulation controls are on, and the banner says nothing is real. No real
  credentials are configured, and all AI providers and connectors stay simulated.
- `render.yaml` is a Render Blueprint: free plan, Singapore region (closest to Karnataka), health check on
  `/api/health`, a secret key generated and kept by Render, and a redeploy on every merge to `main` once its CI checks pass.
- Data is thrown away on every restart, redeploy or wake-up. That is a feature: each reviewer starts from the
  known demo state, and nothing a reviewer types is kept.
- CI builds the image, starts it with a 512 MB memory limit, runs `infra/demo/smoke.sh` and checks that a
  restart brings back the original demo (REQ-OPS-007).

## Alternatives considered

- **Render with managed PostgreSQL and a worker service.** Closer to the pilot, but the worker needs a paid
  plan and the free database expires after 30 days. Kept for the hosted pilot (REQ-OPS-004).
- **A tunnel from a laptop** (for example Cloudflare Tunnel). No hosting account, but the link works only
  while the laptop is on and running Docker. Fine for one live session; not for reviewers who open the link
  later.
- **Fly.io, Railway or Koyeb.** Similar one-container setups, but they need a card or a CLI to start. Render
  deploys from the GitHub repository in the browser, which the project lead can do alone.

## Consequences

Good
- One link, no install, the same code as `main`, and nothing to clean up after a review.
- The demo cannot leak real data, because none can get in and nothing survives a restart.

Cost
- On the free plan the first visit after 15 idle minutes waits about a minute while the container starts.
  The paid Starter plan removes that.
- Work a reviewer does is lost at the next restart. Reviewers who need to share a state should do it in one
  sitting.
- Render has no India region. Singapore adds roughly a tenth of a second per page for reviewers in India,
  which the project lead accepted for the demo (2026-12-21); the hosted pilot moves to an India region.
- A second Dockerfile must track the first; a unit test checks that their base images stay the same.
