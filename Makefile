# Run the whole app in Docker:  make up   (then open http://localhost:8000)
# Every target can be run again safely. Versions come from lock files and image digests, never "latest".
export UV_FROZEN := 1
# Build attestations record the build time, so an unchanged rebuild would look new and restart the app.
export BUILDX_NO_DEFAULT_ATTESTATIONS := 1
COMPOSE := docker compose
URL     := http://localhost:8000

.DEFAULT_GOAL := help
.PHONY: help doctor build deploy up smoke status logs logs-once down fresh \
        setup db reset api worker web test test-unit test-integration test-functional trace lint demo e2e

help:             ## list the commands
	@grep -hE '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-17s %s\n", $$1, $$2}'

# ---- The whole app in Docker ----

doctor:           ## check that Docker and Compose are installed and running
	@command -v docker >/dev/null || { echo "Docker is missing. Install Docker Desktop: https://docs.docker.com/get-started/get-docker/"; exit 1; }
	@docker info >/dev/null 2>&1 || { echo "Docker is installed but not running. Start Docker Desktop, then try again."; exit 1; }
	@$(COMPOSE) version >/dev/null 2>&1 || { echo "Docker Compose is missing. Update Docker Desktop."; exit 1; }

build: doctor     ## build the app image from pinned images and locked dependencies
	$(COMPOSE) build

deploy: doctor    ## start the built image: migrate, seed, serve, wait until healthy, check (keeps data)
	$(COMPOSE) up --detach --no-build --remove-orphans --wait --wait-timeout 180 api worker
	@$(MAKE) --no-print-directory smoke
	@echo "Seva is running at $(URL) (password for every demo person: seva-demo)"

up: build         ## build and deploy in one step; safe to run again
	@$(MAKE) --no-print-directory deploy

smoke:            ## check the running app: health, web page and a demo sign-in
	@curl -fsS $(URL)/api/health >/dev/null && echo "ok  API and database"
	@curl -fsS $(URL)/ | grep -q '<div id="root"' && echo "ok  web page"
	@curl -fsS -o /dev/null -H 'Content-Type: application/json' -H 'X-Seva: 1' \
	  -d '{"email":"asha@seva.demo","password":"seva-demo"}' $(URL)/api/auth/login && echo "ok  demo sign-in"

status:           ## show the containers
	$(COMPOSE) ps --all

logs:             ## follow the logs (Ctrl+C to stop watching)
	$(COMPOSE) logs --follow --tail 100

logs-once:        ## print the logs and exit
	$(COMPOSE) logs --no-color

down:             ## stop the app, keep its data
	$(COMPOSE) down --remove-orphans

fresh:            ## DELETE this app's local data, then build and start from the original demo state
	$(COMPOSE) down --volumes --remove-orphans
	@$(MAKE) --no-print-directory up

# ---- Development without Docker (PostgreSQL 16 must be running; see README) ----

setup:            ## install backend and frontend dependencies
	cd backend && uv sync --frozen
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
