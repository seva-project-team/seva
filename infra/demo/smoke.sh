#!/bin/sh
# Checks a running review demo (ADR-032, REQ-OPS-007):  infra/demo/smoke.sh https://<your-demo-address>
# Health, the web page, a demo sign-in, then the demo clock. Prints the demo clock's time as its last line,
# so a caller can compare it before and after a restart (a restart must bring back today's date).
set -eu
URL="${1:?usage: smoke.sh <base url>}"
jar=$(mktemp)
trap 'rm -f "$jar"' EXIT
curl -fsS "$URL/api/health" | grep -q '"ok":true' && echo "ok  API and database"
curl -fsS "$URL/" | grep -q '<div id="root"' && echo "ok  web page"
curl -fsS -o /dev/null -c "$jar" -H 'Content-Type: application/json' -H 'X-Seva: 1' \
  -d '{"email":"asha@seva.demo","password":"seva-demo"}' "$URL/api/auth/login" && echo "ok  demo sign-in"
if [ "${2:-}" = "--advance-week" ]; then
  curl -fsS -o /dev/null -b "$jar" -H 'Content-Type: application/json' -H 'X-Seva: 1' \
    -d '{"seconds":604800}' "$URL/api/demo/clock" && echo "ok  demo clock moved a week ahead"
  # Sessions last 12 hours of demo time, so moving the clock signs everyone out: sign in again.
  curl -fsS -o /dev/null -c "$jar" -H 'Content-Type: application/json' -H 'X-Seva: 1' \
    -d '{"email":"asha@seva.demo","password":"seva-demo"}' "$URL/api/auth/login"
fi
curl -fsS -b "$jar" -H 'X-Seva: 1' "$URL/api/demo/status" | python3 -c 'import json,sys; print(json.load(sys.stdin)["now"][:10])'
