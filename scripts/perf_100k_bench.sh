#!/usr/bin/env bash
# One-command 100-service / 100,000-finding deterministic seed + load report harness.
# Always runs against a disposable database (`devsecops_perf_100k`) and drops it on exit.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON_BIN:-C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe}"
CONTAINER="${PERF_DOCKER_CONTAINER:-dsh-pg}"
PGUSER="${PGUSER:-postgres}"
SOURCE_DB="${PERF_SOURCE_DB:-devsecops}"
PERF_DB="devsecops_perf_100k"
PORT="${PERF_BACKEND_PORT:-8002}"
ITERATIONS="${PERF_ITERATIONS:-25}"
BUDGET_P95_MS="${PERF_BUDGET_P95_MS:-500}"
WS_ID="11111111-1111-4111-8111-111111111111"
BENCH_UID="22222222-2222-4222-8222-222222222222"
UV_PID=""
SCHEMA_TMP="$(mktemp)"

cleanup() {
  if [[ -n "$UV_PID" ]]; then
    kill "$UV_PID" 2>/dev/null || true
    wait "$UV_PID" 2>/dev/null || true
  fi
  docker exec -i "$CONTAINER" psql -U "$PGUSER" -d postgres -v ON_ERROR_STOP=1 \
    -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$PERF_DB' AND pid <> pg_backend_pid();" >/dev/null 2>&1 || true
  docker exec -i "$CONTAINER" psql -U "$PGUSER" -d postgres -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS \"$PERF_DB\";" >/dev/null 2>&1 || true
  rm -f "$SCHEMA_TMP"
}
trap cleanup EXIT

cleanup
docker exec -i "$CONTAINER" createdb -U "$PGUSER" "$PERF_DB"
docker exec -i "$CONTAINER" pg_dump -U "$PGUSER" -d "$SOURCE_DB" --schema-only > "$SCHEMA_TMP"
docker exec -i "$CONTAINER" psql -U "$PGUSER" -d "$PERF_DB" -v ON_ERROR_STOP=1 < "$SCHEMA_TMP" >/dev/null

SEED_T0="$(date -u +%s)"
docker exec -i "$CONTAINER" psql -U "$PGUSER" -d "$PERF_DB" -v ON_ERROR_STOP=1 < "$ROOT_DIR/scripts/seed_100k.sql" | tail -n 5
SEED_T1="$(date -u +%s)"
echo "seed_elapsed_seconds=$((SEED_T1 - SEED_T0))"

cd "$ROOT_DIR"
PERF_DB_URL="$("$PY" -c "from pathlib import Path; from urllib.parse import urlsplit, urlunsplit; env=Path('backend/.env').read_text(encoding='utf-8'); raw=[l.split('=',1)[1].strip().strip('\"').strip(\"'\") for l in env.splitlines() if l.startswith('DATABASE_URL=')][0]; p=urlsplit(raw); print(urlunsplit((p.scheme, p.netloc, '/$PERF_DB', p.query, p.fragment)))")"

DRILL_JWT_SECRET="$(openssl rand -hex 32)"
PERF_TOKEN="$(BENCH_UID="$BENCH_UID" DRILL_JWT_SECRET="$DRILL_JWT_SECRET" "$PY" -c "import os,time,jwt; print(jwt.encode({'sub': os.environ['BENCH_UID'], 'exp': int(time.time())+600, 'iat': int(time.time())}, os.environ['DRILL_JWT_SECRET'], algorithm='HS256'))")"

cd "$ROOT_DIR/backend"
DATABASE_URL="$PERF_DB_URL" INSFORGE_JWT_SECRET="$DRILL_JWT_SECRET" INSFORGE_JWKS_URL="" \
  "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >/dev/null 2>&1 &
UV_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then break; fi
  sleep 0.5
done

# Warm up connection pool once
curl -fsS -H "Authorization: Bearer $PERF_TOKEN" -H "X-Workspace-ID: $WS_ID" \
  "http://127.0.0.1:$PORT/api/v1/findings?page_size=20" >/dev/null

cd "$ROOT_DIR"
PERF_TOKEN="$PERF_TOKEN" "$PY" "$ROOT_DIR/scripts/load_test.py" \
  --base-url "http://127.0.0.1:$PORT" \
  --bearer-token-env PERF_TOKEN \
  --workspace-id "$WS_ID" \
  --iterations "$ITERATIONS" \
  --budget-p95-ms "$BUDGET_P95_MS" \
  --fail-on-budget \
  --paths "/api/v1/findings?page_size=50,/api/v1/findings?kev_only=true&page_size=50,/api/v1/services,/api/v1/metrics/overview"
