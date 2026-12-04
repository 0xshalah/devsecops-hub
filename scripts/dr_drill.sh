#!/usr/bin/env bash
# Local disaster-recovery drill: back up, restore into a throwaway database, compare row counts,
# then drop the throwaway database. Never touches the source database.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONTAINER="${DRILL_DOCKER_CONTAINER:-dsh-pg}"
PGUSER="${PGUSER:-postgres}"
SOURCE_DB="${DRILL_SOURCE_DB:-devsecops}"
DRILL_DB="${DRILL_DATABASE:-devsecops_dr_drill}"
BACKUP_DIR="${DRILL_BACKUP_DIR:-$ROOT_DIR/backups/dr-drill}"

cleanup() {
  docker exec -i "$CONTAINER" psql -U "$PGUSER" -d postgres -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS \"$DRILL_DB\";" >/dev/null 2>&1 || true
}
trap cleanup EXIT

mkdir -p "$BACKUP_DIR"
BACKUP_DIR="$BACKUP_DIR" BACKUP_DOCKER_CONTAINER="$CONTAINER" PGUSER="$PGUSER" PGDATABASE="$SOURCE_DB" \
  bash "$ROOT_DIR/scripts/backup_postgres.sh"

ARCHIVE="$(find "$BACKUP_DIR" -maxdepth 1 -type f -name '*.dump' -printf '%T@ %p\n' | sort -nr | head -1 | cut -d' ' -f2-)"
if [[ -z "$ARCHIVE" ]]; then
  echo "no backup archive produced" >&2
  exit 2
fi

cleanup
docker exec -i "$CONTAINER" createdb -U "$PGUSER" "$DRILL_DB"
RESTORE_CONFIRM=YES RESTORE_DOCKER_CONTAINER="$CONTAINER" TARGET_PGDATABASE="$DRILL_DB" PGUSER="$PGUSER" \
  bash "$ROOT_DIR/scripts/restore_postgres.sh" "$ARCHIVE" >/tmp/dsh-dr-restore.log

COUNT_SQL="SELECT (SELECT count(*) FROM workspaces) || ',' || (SELECT count(*) FROM findings) || ',' || (SELECT count(*) FROM audit_logs);"
SOURCE_COUNTS="$(docker exec -i "$CONTAINER" psql -U "$PGUSER" -d "$SOURCE_DB" -tAc "$COUNT_SQL" | tr -d '[:space:]')"
DRILL_COUNTS="$(docker exec -i "$CONTAINER" psql -U "$PGUSER" -d "$DRILL_DB" -tAc "$COUNT_SQL" | tr -d '[:space:]')"

echo "backup=$ARCHIVE"
echo "source_counts=$SOURCE_COUNTS"
echo "drill_counts=$DRILL_COUNTS"
if [[ "$SOURCE_COUNTS" != "$DRILL_COUNTS" ]]; then
  echo "dr_drill_failed: row counts differ" >&2
  exit 3
fi
echo "dr_drill_ok"
