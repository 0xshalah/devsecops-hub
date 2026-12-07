#!/usr/bin/env bash
# Restore a logical backup into an explicit target. Never defaults to production.
# Usage:
#   RESTORE_CONFIRM=YES TARGET_DATABASE_URL='postgresql://.../restore_db' \
#     bash scripts/restore_postgres.sh backups/devsecops-....dump
#   RESTORE_DRY_RUN=1 bash scripts/restore_postgres.sh backups/foo.dump
set -euo pipefail

ARCHIVE="${1:-}"
if [[ -z "$ARCHIVE" || ! -f "$ARCHIVE" ]]; then
  echo "Usage: RESTORE_CONFIRM=YES TARGET_DATABASE_URL=... bash scripts/restore_postgres.sh <archive>" >&2
  exit 2
fi

if [[ -f "$ARCHIVE.sha256" ]]; then
  EXPECTED="$(cat "$ARCHIVE.sha256")"
  ACTUAL="$(sha256sum "$ARCHIVE" | awk '{print $1}')"
  if [[ "$EXPECTED" != "$ACTUAL" ]]; then
    echo "Checksum mismatch: expected $EXPECTED got $ACTUAL" >&2
    exit 3
  fi
fi

if [[ "${RESTORE_DRY_RUN:-0}" == "1" ]]; then
  if [[ -n "${RESTORE_DOCKER_CONTAINER:-}" ]]; then
    docker exec -i "$RESTORE_DOCKER_CONTAINER" pg_restore --list < "$ARCHIVE" | head -n 40
  elif [[ "$ARCHIVE" == *.enc ]]; then
    echo "dry-run encrypted archive=$ARCHIVE (decryption not performed)"
  else
    pg_restore --list "$ARCHIVE" | head -n 40
  fi
  exit 0
fi

if [[ "${RESTORE_CONFIRM:-}" != "YES" ]]; then
  echo "Refusing to restore without RESTORE_CONFIRM=YES" >&2
  exit 4
fi

TMP=""
if [[ "$ARCHIVE" == *.enc ]]; then
  if [[ -z "${BACKUP_ENCRYPTION_PASSPHRASE:-}" ]]; then
    echo "BACKUP_ENCRYPTION_PASSPHRASE is required for .enc archive" >&2
    exit 2
  fi
  TMP="$(mktemp)"
  openssl enc -d -aes-256-cbc -pbkdf2 -in "$ARCHIVE" -out "$TMP" \
    -pass env:BACKUP_ENCRYPTION_PASSPHRASE
  ARCHIVE="$TMP"
fi

cleanup() { if [[ -n "$TMP" ]]; then rm -f "$TMP"; fi; }
trap cleanup EXIT

if [[ -n "${RESTORE_DOCKER_CONTAINER:-}" ]]; then
  TARGET_DB="${TARGET_PGDATABASE:-${PGDATABASE:-}}"
  if [[ -z "$TARGET_DB" ]]; then
    echo "TARGET_PGDATABASE is required with RESTORE_DOCKER_CONTAINER" >&2
    exit 2
  fi
  DOCKER_ARCHIVE="$ARCHIVE"
  if command -v cygpath >/dev/null 2>&1; then
    DOCKER_ARCHIVE="$(cygpath -w "$ARCHIVE")"
  fi
  MSYS_NO_PATHCONV=1 docker cp "$DOCKER_ARCHIVE" "$RESTORE_DOCKER_CONTAINER:/tmp/dsh_restore.dump"
  MSYS_NO_PATHCONV=1 docker exec "$RESTORE_DOCKER_CONTAINER" pg_restore -U "${PGUSER:-postgres}" --clean --if-exists --no-owner --no-privileges \
    --dbname "$TARGET_DB" /tmp/dsh_restore.dump
  MSYS_NO_PATHCONV=1 docker exec "$RESTORE_DOCKER_CONTAINER" rm -f /tmp/dsh_restore.dump
  echo "restore_complete container=$RESTORE_DOCKER_CONTAINER target=$TARGET_DB"
  docker exec "$RESTORE_DOCKER_CONTAINER" psql -U "${PGUSER:-postgres}" -d "$TARGET_DB" -v ON_ERROR_STOP=1 -c \
    "SELECT 'workspaces' AS table, count(*) FROM workspaces UNION ALL SELECT 'findings', count(*) FROM findings UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;"
  exit 0
fi

if [[ -z "${TARGET_DATABASE_URL:-}" ]]; then
  echo "TARGET_DATABASE_URL is required without RESTORE_DOCKER_CONTAINER" >&2
  exit 2
fi
URL="${TARGET_DATABASE_URL/postgresql+asyncpg:\/\//postgresql:\/\/}"
pg_restore --clean --if-exists --no-owner --no-privileges --dbname "$URL" "$ARCHIVE"

echo "restore_complete target=$URL"
psql "$URL" -v ON_ERROR_STOP=1 -c \
  "SELECT 'workspaces' AS table, count(*) FROM workspaces UNION ALL SELECT 'findings', count(*) FROM findings UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;"
