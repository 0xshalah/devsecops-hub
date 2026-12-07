#!/usr/bin/env bash
# Tenant-scoped restore drill and single-tenant export verification.
# Restores a backup into a disposable DB, prunes all other workspaces, compares per-table counts
# against the source DB, exports the single-tenant dump, re-restores that export into a second
# disposable DB to prove zero foreign rows, and drops both drill DBs on exit.
#
# Usage:
#   bash scripts/tenant_restore.sh <WORKSPACE_ID> [archive.dump|archive.dump.enc]
set -euo pipefail

WORKSPACE_ID="${1:-}"
ARCHIVE="${2:-}"
if [[ -z "$WORKSPACE_ID" || ! "$WORKSPACE_ID" =~ ^[0-9a-fA-F-]{36}$ ]]; then
  echo "Usage: bash scripts/tenant_restore.sh <WORKSPACE_UUID> [archive]" >&2
  exit 2
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="${RESTORE_DOCKER_CONTAINER:-dsh-pg}"
PGUSER="${PGUSER:-postgres}"
SOURCE_DB="${SOURCE_PGDATABASE:-devsecops}"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
STAMP_LC="$(echo "$STAMP" | tr '[:upper:]' '[:lower:]')"
WS8="$(echo "${WORKSPACE_ID:0:8}" | tr '[:upper:]' '[:lower:]')"
TARGET_DB="${TARGET_PGDATABASE:-devsecops_tenant_restore_${WS8}_${STAMP_LC}}"
VERIFY_DB="${TARGET_DB}_verify"

if [[ "$TARGET_DB" != devsecops_tenant_restore_* || "$TARGET_DB" == "$SOURCE_DB" || "$TARGET_DB" == "devsecops" ]]; then
  echo "Refusing unsafe target DB name: $TARGET_DB (must start with devsecops_tenant_restore_)" >&2
  exit 2
fi

START_EPOCH="$(date -u +%s)"
SRC_COUNTS_FILE="$(mktemp)"
TGT_COUNTS_FILE="$(mktemp)"
EXP_COUNTS_FILE="$(mktemp)"

drop_safe_db() {
  local db="$1"
  if [[ "$db" == devsecops_tenant_restore_* ]]; then
    docker exec -i "$CONTAINER" psql -U "$PGUSER" -d postgres -v ON_ERROR_STOP=1 \
      -c "DROP DATABASE IF EXISTS \"$db\";" >/dev/null 2>&1 || true
  fi
}

cleanup() {
  drop_safe_db "$VERIFY_DB"
  drop_safe_db "$TARGET_DB"
  rm -f "$SRC_COUNTS_FILE" "$TGT_COUNTS_FILE" "$EXP_COUNTS_FILE"
}
trap cleanup EXIT

EXISTS="$(docker exec -i "$CONTAINER" psql -U "$PGUSER" -d "$SOURCE_DB" -tAc \
  "SELECT count(*) FROM public.workspaces WHERE id::text = '$WORKSPACE_ID';" | tr -d '[:space:]')"
if [[ "$EXISTS" != "1" ]]; then
  echo "Workspace $WORKSPACE_ID does not exist in source DB $SOURCE_DB" >&2
  exit 2
fi

mkdir -p "$BACKUP_DIR"
if [[ -z "$ARCHIVE" ]]; then
  BACKUP_OUT="$(BACKUP_DIR="$BACKUP_DIR" BACKUP_DOCKER_CONTAINER="$CONTAINER" PGUSER="$PGUSER" PGDATABASE="$SOURCE_DB" \
    bash "$ROOT_DIR/scripts/backup_postgres.sh")"
  echo "$BACKUP_OUT"
  ARCHIVE="$(echo "$BACKUP_OUT" | sed -nE 's/^backup=([^ ]+) .*/\1/p' | tail -n 1)"
fi
if [[ -z "$ARCHIVE" || ! -f "$ARCHIVE" ]]; then
  echo "Backup archive not found: $ARCHIVE" >&2
  exit 2
fi

run_verify() {
  local db="$1"
  local out_file="$2"
  docker exec -i "$CONTAINER" psql -q -A -t -F '|' -U "$PGUSER" -d "$db" -v ON_ERROR_STOP=1 -v ws="$WORKSPACE_ID" \
    < "$ROOT_DIR/scripts/sql/tenant_verify.sql" | tr -d '\r' > "$out_file"
}

compare_counts() {
  local label="$1"
  local tgt_file="$2"
  echo "=== VERIFY ($label) ==="
  printf "%-36s %8s %8s %8s\n" "table" "source" "target" "foreign"
  local failed=0
  while IFS='|' read -r tbl src_ws _src_for; do
    [[ -z "$tbl" ]] && continue
    local line
    line="$(grep -F "${tbl}|" "$tgt_file" | head -n 1 || true)"
    local tgt_ws tgt_for
    tgt_ws="$(echo "$line" | cut -d'|' -f2)"
    tgt_for="$(echo "$line" | cut -d'|' -f3)"
    printf "%-36s %8s %8s %8s\n" "$tbl" "$src_ws" "${tgt_ws:-ERR}" "${tgt_for:-ERR}"
    if [[ "$tgt_ws" != "$src_ws" || "$tgt_for" != "0" ]]; then
      failed=1
    fi
  done < "$SRC_COUNTS_FILE"
  if [[ "$failed" != "0" ]]; then
    echo "tenant_restore_failed stage=$label" >&2
    exit 3
  fi
}

run_verify "$SOURCE_DB" "$SRC_COUNTS_FILE"

drop_safe_db "$TARGET_DB"
docker exec -i "$CONTAINER" createdb -U "$PGUSER" "$TARGET_DB"
RESTORE_CONFIRM=YES RESTORE_DOCKER_CONTAINER="$CONTAINER" TARGET_PGDATABASE="$TARGET_DB" PGUSER="$PGUSER" \
  bash "$ROOT_DIR/scripts/restore_postgres.sh" "$ARCHIVE" >/dev/null

docker exec -i "$CONTAINER" psql -U "$PGUSER" -d "$TARGET_DB" -v ON_ERROR_STOP=1 -v ws="$WORKSPACE_ID" \
  < "$ROOT_DIR/scripts/sql/tenant_prune.sql" >/dev/null

run_verify "$TARGET_DB" "$TGT_COUNTS_FILE"
compare_counts "pruned_target" "$TGT_COUNTS_FILE"

EXPORT_FILE="$BACKUP_DIR/tenant-${WS8}-${STAMP}.dump"
docker exec -i "$CONTAINER" pg_dump -U "$PGUSER" -d "$TARGET_DB" -Fc > "$EXPORT_FILE"
EXPORT_SHA="$(sha256sum "$EXPORT_FILE" | awk '{print $1}')"
echo "$EXPORT_SHA" > "$EXPORT_FILE.sha256"

drop_safe_db "$VERIFY_DB"
docker exec -i "$CONTAINER" createdb -U "$PGUSER" "$VERIFY_DB"
RESTORE_CONFIRM=YES RESTORE_DOCKER_CONTAINER="$CONTAINER" TARGET_PGDATABASE="$VERIFY_DB" PGUSER="$PGUSER" \
  bash "$ROOT_DIR/scripts/restore_postgres.sh" "$EXPORT_FILE" >/dev/null

run_verify "$VERIFY_DB" "$EXP_COUNTS_FILE"
compare_counts "exported_dump_reimport" "$EXP_COUNTS_FILE"

ELAPSED="$(( $(date -u +%s) - START_EPOCH ))"
echo "workspace_id=$WORKSPACE_ID export=$EXPORT_FILE sha256=$EXPORT_SHA elapsed_seconds=$ELAPSED"
echo "tenant_restore_ok"
