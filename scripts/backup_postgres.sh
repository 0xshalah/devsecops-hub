#!/usr/bin/env bash
# Logical PostgreSQL backup with checksum, optional encryption, and retention.
# Usage:
#   DATABASE_URL='postgresql://user:pass@host:5432/db' bash scripts/backup_postgres.sh
#   BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops bash scripts/backup_postgres.sh
# Optional:
#   BACKUP_DIR=backups BACKUP_RETENTION_DAYS=14 BACKUP_ENCRYPTION_PASSPHRASE='...'
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"

if [[ -n "${BACKUP_DOCKER_CONTAINER:-}" ]]; then
  PGUSER="${PGUSER:-postgres}"
  PGDATABASE="${PGDATABASE:-devsecops}"
  RAW_FILE="$BACKUP_DIR/devsecops-$STAMP.dump"
  docker exec -i "$BACKUP_DOCKER_CONTAINER" pg_dump -U "$PGUSER" -d "$PGDATABASE" -Fc > "$RAW_FILE"
elif [[ -n "${DATABASE_URL:-}" ]]; then
  URL="${DATABASE_URL/postgresql+asyncpg:\/\//postgresql:\/\/}"
  RAW_FILE="$BACKUP_DIR/devsecops-$STAMP.dump"
  pg_dump "$URL" -Fc -f "$RAW_FILE"
else
  echo "Set DATABASE_URL or BACKUP_DOCKER_CONTAINER + PGUSER/PGDATABASE" >&2
  exit 2
fi

FINAL_FILE="$RAW_FILE"
if [[ -n "${BACKUP_ENCRYPTION_PASSPHRASE:-}" ]]; then
  if ! command -v openssl >/dev/null 2>&1; then
    echo "openssl is required for BACKUP_ENCRYPTION_PASSPHRASE" >&2
    exit 2
  fi
  openssl enc -aes-256-cbc -pbkdf2 -salt -in "$RAW_FILE" -out "$RAW_FILE.enc" \
    -pass env:BACKUP_ENCRYPTION_PASSPHRASE
  rm -f "$RAW_FILE"
  FINAL_FILE="$RAW_FILE.enc"
fi

sha256sum "$FINAL_FILE" | awk '{print $1}' > "$FINAL_FILE.sha256"
SIZE_BYTES="$(wc -c < "$FINAL_FILE" | tr -d ' ')"
echo "backup=$FINAL_FILE size_bytes=$SIZE_BYTES sha256=$(cat "$FINAL_FILE.sha256")"

find "$BACKUP_DIR" -maxdepth 1 -type f \( -name '*.dump' -o -name '*.dump.enc' \) \
  -mtime "+$RETENTION_DAYS" -print -delete
