#!/usr/bin/env bash
# Smoke the running stack. Fails on the first non-2xx response or missing metric.
set -euo pipefail

BASE="${1:-http://127.0.0.1:8000}"
FRONTEND="${FRONTEND_URL:-}"

curl -fsS "$BASE/health" >/dev/null
curl -fsS "$BASE/api/v1/health/ready" >/dev/null
curl -fsS "$BASE/api/v1/status" | grep -q '"service"'
curl -fsS "$BASE/metrics" | grep -q '^db_up'

if [[ -n "$FRONTEND" ]]; then
  curl -fsS "$FRONTEND/status" | grep -q 'status\|Status'
fi

echo "smoke_ok base=$BASE${FRONTEND:+ frontend=$FRONTEND}"
