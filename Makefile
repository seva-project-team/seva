# Local development without Docker (PostgreSQL 16 must be running; see README).
.PHONY: setup db reset api worker web test test-unit test-integration test-functional trace lint demo e2e

setup:            ## install backend and frontend dependencies
	cd backend && uv sync
	cd frontend && npm ci

reset:            ## migrate, wipe and reseed the demo database
	cd backend && uv run alembic upgrade head && uv run python -m app.seed --reset

api:              ## API on :8000 (serves the built frontend too)
	cd frontend && npm run build
	cd backend && SEVA_STATIC_DIR=../frontend/dist uv run uvicorn app.main:app --port 8000

worker:           ## durable background worker
	cd backend && uv run python -m app.worker

web:              ## frontend dev server with hot reload on :5173
	cd frontend && npm run dev

test:             ## everything CI runs: all suites, coverage gate, traceability, frontend checks
	cd backend && uv run pytest -q --cov --cov-report=term
	python3 scripts/trace.py
	cd frontend && npm run typecheck && npm test && npm run i18n:check

test-unit:        ## fast: pure functions, no database
	cd backend && uv run pytest -q tests/unit

test-integration: ## domain services and worker against PostgreSQL
	cd backend && uv run pytest -q tests/integration

test-functional:  ## whole features over HTTP
	cd backend && uv run pytest -q tests/functional

trace:            ## requirements traceability matrix
	python3 scripts/trace.py --markdown docs/requirements/TRACEABILITY.md  # local copy, git-ignored

lint:
	cd backend && uv run ruff check .

e2e:              ## UI tests in Chromium against the API on :8000 serving frontend/dist (make reset, npm run build, make api first)
	cd frontend && npm run e2e

demo:             ## live M1 walkthrough against a running API (stop the worker first)
	cd backend && uv run python -m app.seed --reset && uv run python scripts/walkthrough.py
