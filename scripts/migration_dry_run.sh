#!/usr/bin/env bash
# Apply one migration (and optional rollback pair) inside a transaction and roll it back,
# against a disposable database.
# Usage (Docker):
#   MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_restore_test PGUSER=postgres \
#     bash scripts/migration_dry_run.sh migrations/foo.sql
#   MIGRATION_DRY_RUN_MODE=down-up MIGRATION_ROLLBACK_FILE=migrations/rollback/foo.down.sql \
#     MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_migration_drill PGUSER=postgres \
#     bash scripts/migration_dry_run.sh migrations/foo.sql
# Modes: up (default) | up-down | down-up
# Notes:
#   CREATE INDEX CONCURRENTLY cannot run inside a transaction; keep it out of this dry run.
set -euo pipefail

FILE="${1:-}"
MODE="${MIGRATION_DRY_RUN_MODE:-up}"
ROLLBACK_FILE="${MIGRATION_ROLLBACK_FILE:-}"

if [[ -z "$FILE" || ! -f "$FILE" ]]; then
  echo "Usage: bash scripts/migration_dry_run.sh <file.sql>" >&2
  exit 2
fi
if [[ "$MODE" != "up" && "$MODE" != "up-down" && "$MODE" != "down-up" ]]; then
  echo "Invalid MIGRATION_DRY_RUN_MODE=$MODE (expected up|up-down|down-up)" >&2
  exit 2
fi
if [[ "$MODE" != "up" && ( -z "$ROLLBACK_FILE" || ! -f "$ROLLBACK_FILE" ) ]]; then
  echo "MIGRATION_ROLLBACK_FILE must point to an existing file for mode=$MODE" >&2
  exit 2
fi

to_host_path() {
  local p
  p="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
  if command -v cygpath >/dev/null 2>&1; then
    cygpath -w "$p"
  else
    echo "$p"
  fi
}

ABS_UP="$(to_host_path "$FILE")"
ABS_DOWN=""
if [[ -n "$ROLLBACK_FILE" ]]; then
  ABS_DOWN="$(to_host_path "$ROLLBACK_FILE")"
fi

if [[ -n "${MIGRATION_DRY_RUN_DOCKER_CONTAINER:-}" ]]; then
  TARGET_DB="${TARGET_PGDATABASE:-${PGDATABASE:-}}"
  if [[ -z "$TARGET_DB" ]]; then
    echo "TARGET_PGDATABASE is required with MIGRATION_DRY_RUN_DOCKER_CONTAINER" >&2
    exit 2
  fi
  STAMP="$(date +%s)_$$"
  REMOTE_UP="/tmp/dsh_migration_up_${STAMP}.sql"
  REMOTE_DOWN="/tmp/dsh_migration_down_${STAMP}.sql"

  cleanup_docker() {
    MSYS_NO_PATHCONV=1 docker exec "$MIGRATION_DRY_RUN_DOCKER_CONTAINER" rm -f "$REMOTE_UP" "$REMOTE_DOWN" >/dev/null 2>&1 || true
  }
  trap cleanup_docker EXIT

  MSYS_NO_PATHCONV=1 docker cp "$ABS_UP" "${MIGRATION_DRY_RUN_DOCKER_CONTAINER}:${REMOTE_UP}"
  if [[ -n "$ABS_DOWN" ]]; then
    MSYS_NO_PATHCONV=1 docker cp "$ABS_DOWN" "${MIGRATION_DRY_RUN_DOCKER_CONTAINER}:${REMOTE_DOWN}"
  fi

  echo "dry_run mode=$MODE file=$FILE${ROLLBACK_FILE:+ rollback=$ROLLBACK_FILE} container=$MIGRATION_DRY_RUN_DOCKER_CONTAINER target=$TARGET_DB"
  {
    echo "BEGIN;"
    if [[ "$MODE" == "up" ]]; then
      echo "\\i $REMOTE_UP"
    elif [[ "$MODE" == "up-down" ]]; then
      echo "\\i $REMOTE_UP"
      echo "\\i $REMOTE_DOWN"
    else
      echo "\\i $REMOTE_DOWN"
      echo "\\i $REMOTE_UP"
    fi
    echo "ROLLBACK;"
  } | MSYS_NO_PATHCONV=1 docker exec -i "$MIGRATION_DRY_RUN_DOCKER_CONTAINER" psql -U "${PGUSER:-postgres}" -d "$TARGET_DB" -v ON_ERROR_STOP=1
  echo "dry_run_ok mode=$MODE file=$FILE"
  exit 0
fi

if [[ -z "${MIGRATION_DRY_RUN_DATABASE_URL:-}" ]]; then
  echo "Set MIGRATION_DRY_RUN_DATABASE_URL or MIGRATION_DRY_RUN_DOCKER_CONTAINER" >&2
  exit 2
fi

URL="${MIGRATION_DRY_RUN_DATABASE_URL/postgresql+asyncpg:\/\//postgresql:\/\/}"
TMP="$(mktemp)"
cleanup_local() { rm -f "$TMP"; }
trap cleanup_local EXIT

UP_POSIX="$(cd "$(dirname "$FILE")" && pwd)/$(basename "$FILE")"
DOWN_POSIX=""
if [[ -n "$ROLLBACK_FILE" ]]; then
  DOWN_POSIX="$(cd "$(dirname "$ROLLBACK_FILE")" && pwd)/$(basename "$ROLLBACK_FILE")"
fi

{
  echo "\\set ON_ERROR_STOP on"
  echo "BEGIN;"
  if [[ "$MODE" == "up" ]]; then
    printf "\\i '%s'\n" "$UP_POSIX"
  elif [[ "$MODE" == "up-down" ]]; then
    printf "\\i '%s'\n" "$UP_POSIX"
    printf "\\i '%s'\n" "$DOWN_POSIX"
  else
    printf "\\i '%s'\n" "$DOWN_POSIX"
    printf "\\i '%s'\n" "$UP_POSIX"
  fi
  echo "ROLLBACK;"
} > "$TMP"

echo "dry_run mode=$MODE file=$FILE target=$URL"
psql "$URL" -v ON_ERROR_STOP=1 -f "$TMP"
echo "dry_run_ok mode=$MODE file=$FILE"
