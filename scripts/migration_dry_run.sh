#!/usr/bin/env bash
# Apply one migration inside a transaction and roll it back, against a disposable database.
# Usage (native psql):
#   MIGRATION_DRY_RUN_DATABASE_URL='postgresql://.../restore_db' bash scripts/migration_dry_run.sh migrations/foo.sql
# Usage (Docker):
#   MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_restore_test PGUSER=postgres \
#     bash scripts/migration_dry_run.sh migrations/foo.sql
# Notes:
#   CREATE INDEX CONCURRENTLY cannot run inside a transaction; keep it out of this dry run.
set -euo pipefail

FILE="${1:-}"
if [[ -z "$FILE" || ! -f "$FILE" ]]; then
  echo "Usage: bash scripts/migration_dry_run.sh <file.sql>" >&2
  exit 2
fi
ABS_FILE="$(cd "$(dirname "$FILE")" && pwd)/$(basename "$FILE")"
if command -v cygpath >/dev/null 2>&1; then
  ABS_FILE="$(cygpath -w "$ABS_FILE")"
fi

if [[ -n "${MIGRATION_DRY_RUN_DOCKER_CONTAINER:-}" ]]; then
  TARGET_DB="${TARGET_PGDATABASE:-${PGDATABASE:-}}"
  if [[ -z "$TARGET_DB" ]]; then
    echo "TARGET_PGDATABASE is required with MIGRATION_DRY_RUN_DOCKER_CONTAINER" >&2
    exit 2
  fi
  REMOTE="/tmp/dsh_migration_$(date +%s).sql"
  docker cp "$ABS_FILE" "${MIGRATION_DRY_RUN_DOCKER_CONTAINER}:${REMOTE}"
  echo "dry_run file=$FILE container=$MIGRATION_DRY_RUN_DOCKER_CONTAINER target=$TARGET_DB"
  docker exec -i "$MIGRATION_DRY_RUN_DOCKER_CONTAINER" psql -U "${PGUSER:-postgres}" -d "$TARGET_DB" -v ON_ERROR_STOP=1 <<SQL
BEGIN;
\i $REMOTE
ROLLBACK;
SQL
  docker exec "$MIGRATION_DRY_RUN_DOCKER_CONTAINER" rm -f "$REMOTE"
  echo "dry_run_ok file=$FILE"
  exit 0
fi

if [[ -z "${MIGRATION_DRY_RUN_DATABASE_URL:-}" ]]; then
  echo "Set MIGRATION_DRY_RUN_DATABASE_URL or MIGRATION_DRY_RUN_DOCKER_CONTAINER" >&2
  exit 2
fi

URL="${MIGRATION_DRY_RUN_DATABASE_URL/postgresql+asyncpg:\/\//postgresql:\/\/}"
TMP="$(mktemp)"
cleanup() { rm -f "$TMP"; }
trap cleanup EXIT

{
  echo "\\set ON_ERROR_STOP on"
  echo "BEGIN;"
  printf "\\i '%s'\n" "$(cd "$(dirname "$FILE")" && pwd)/$(basename "$FILE")"
  echo "ROLLBACK;"
} > "$TMP"

echo "dry_run file=$FILE target=$URL"
psql "$URL" -v ON_ERROR_STOP=1 -f "$TMP"
echo "dry_run_ok file=$FILE"
