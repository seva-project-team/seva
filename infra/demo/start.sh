#!/bin/sh
# Starts the one-container review demo (ADR-032, REQ-OPS-007). Runs as the postgres user.
#   start.sh prepare   at image build time: create the database, its two roles and the schema
#   start.sh           at every start: PostgreSQL, fresh fictional demo data, the worker, then the API on $PORT
# The database lives inside the container, so a restart (a redeploy, or a free host waking up) brings back
# the original demo state. Nothing a reviewer types is kept, and only fictional data is ever in it.
set -eu

# The API and worker use the non-owner role, so row-level security applies exactly as in the pilot.
export SEVA_DATABASE_URL="postgresql+psycopg://seva_app:seva_app@127.0.0.1:5432/seva"
export SEVA_MIGRATION_DATABASE_URL="postgresql+psycopg://seva_owner:seva_owner@127.0.0.1:5432/seva"
# Link previews need the public address; Render sets RENDER_EXTERNAL_URL to it.
export SEVA_PUBLIC_BASE_URL="${SEVA_PUBLIC_BASE_URL:-${RENDER_EXTERNAL_URL:-}}"

# Small settings: free hosts give about 512 MB of memory to the whole container.
pg_start() {
  pg_ctl -D "$PGDATA" -w -l /tmp/postgres.log \
    -o "-c listen_addresses=127.0.0.1 -c shared_buffers=32MB -c max_connections=40 -c work_mem=2MB" start
}

if [ "${1:-}" = "prepare" ]; then
  pwfile=$(mktemp)
  echo postgres > "$pwfile"
  # Local socket (superuser setup only) is trusted; TCP connections, which the app uses, need a password.
  initdb -D "$PGDATA" -U postgres --auth-local=trust --auth-host=scram-sha-256 --pwfile="$pwfile" >/dev/null
  rm -f "$pwfile"
  pg_start
  psql -q -v ON_ERROR_STOP=1 -U postgres -f /app/demo/db-init.sql
  (cd /app && alembic upgrade head)
  pg_ctl -D "$PGDATA" -w stop
  exit 0
fi

pg_start
(cd /app && python -m app.seed --reset)
# The worker restarts itself if it ever stops, as compose's restart policy would do.
(cd /app && while true; do python -m app.worker || true; sleep 2; done) &
cd /app
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --proxy-headers --forwarded-allow-ips='*'
