# Local development without Docker (PostgreSQL 16 must be running; see README).
.PHONY: setup db reset api worker web test lint demo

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

test:             ## backend tests, frontend typecheck, Kannada coverage
	cd backend && uv run pytest -q
	cd frontend && npm run typecheck && npm run i18n:check

lint:
	cd backend && uv run ruff check .

demo:             ## live M1 walkthrough against a running API (stop the worker first)
	cd backend && uv run python -m app.seed --reset && uv run python scripts/walkthrough.py
