#!/usr/bin/env bash
# Logical PostgreSQL backup with checksum, optional/enforced encryption, TOC verify, retention,
# and atomic status file reporting for Prometheus monitoring.
# Usage:
#   DATABASE_URL='postgresql://user:pass@host:5432/db' bash scripts/backup_postgres.sh
#   BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops bash scripts/backup_postgres.sh
# Optional:
#   BACKUP_DIR=backups BACKUP_RETENTION_DAYS=14 BACKUP_ENCRYPTION_PASSPHRASE='...'
#   BACKUP_REQUIRE_ENCRYPTION=1 BACKUP_VERIFY=1 BACKUP_STATUS_FILE=backups/backup_status.env
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$ROOT_DIR/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
STATUS_FILE="${BACKUP_STATUS_FILE:-}"
REQUIRE_ENCRYPTION="${BACKUP_REQUIRE_ENCRYPTION:-0}"
VERIFY_BACKUP="${BACKUP_VERIFY:-0}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP_DIR"

VERIFY_TMP=""
STATUS_WRITTEN=0

prev_last_success() {
  if [[ -n "$STATUS_FILE" && -f "$STATUS_FILE" ]]; then
    grep -E '^last_success_at=' "$STATUS_FILE" | head -n 1 | cut -d= -f2 | tr -d '\r\n' || true
  fi
}

write_status_file() {
  local st="$1"
  local size_b="$2"
  local digest="$3"
  local fname="$4"
  if [[ -z "$STATUS_FILE" ]]; then
    return 0
  fi
  local now_epoch
  now_epoch="$(date -u +%s)"
  local last_ok="$now_epoch"
  if [[ "$st" != "ok" ]]; then
    last_ok="$(prev_last_success)"
    if [[ -z "$last_ok" ]]; then
      last_ok="0"
    fi
  fi
  mkdir -p "$(dirname "$STATUS_FILE")"
  local tmp_status
  tmp_status="$(mktemp "$(dirname "$STATUS_FILE")/.backup_status.XXXXXX")"
  cat > "$tmp_status" <<EOF
status=$st
finished_at=$now_epoch
last_success_at=$last_ok
size_bytes=$size_b
sha256=$digest
file=$fname
EOF
  mv -f "$tmp_status" "$STATUS_FILE"
  STATUS_WRITTEN=1
}

on_err() {
  if [[ "$STATUS_WRITTEN" == "0" ]]; then
    write_status_file "failed" "0" "" "" || true
  fi
}

cleanup() {
  if [[ -n "$VERIFY_TMP" && -f "$VERIFY_TMP" ]]; then
    rm -f "$VERIFY_TMP"
  fi
}

trap on_err ERR
trap cleanup EXIT

if [[ "$REQUIRE_ENCRYPTION" == "1" && -z "${BACKUP_ENCRYPTION_PASSPHRASE:-}" ]]; then
  echo "BACKUP_ENCRYPTION_PASSPHRASE is required when BACKUP_REQUIRE_ENCRYPTION=1" >&2
  write_status_file "failed" "0" "" ""
  exit 2
fi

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
  write_status_file "failed" "0" "" ""
  exit 2
fi

FINAL_FILE="$RAW_FILE"
if [[ -n "${BACKUP_ENCRYPTION_PASSPHRASE:-}" ]]; then
  if ! command -v openssl >/dev/null 2>&1; then
    echo "openssl is required for BACKUP_ENCRYPTION_PASSPHRASE" >&2
    write_status_file "failed" "0" "" ""
    exit 2
  fi
  openssl enc -aes-256-cbc -pbkdf2 -salt -in "$RAW_FILE" -out "$RAW_FILE.enc" \
    -pass env:BACKUP_ENCRYPTION_PASSPHRASE
  rm -f "$RAW_FILE"
  FINAL_FILE="$RAW_FILE.enc"
fi

if [[ "$VERIFY_BACKUP" == "1" ]]; then
  VERIFY_SOURCE="$FINAL_FILE"
  if [[ "$FINAL_FILE" == *.enc ]]; then
    VERIFY_TMP="$(mktemp)"
    openssl enc -d -aes-256-cbc -pbkdf2 -in "$FINAL_FILE" -out "$VERIFY_TMP" \
      -pass env:BACKUP_ENCRYPTION_PASSPHRASE
    VERIFY_SOURCE="$VERIFY_TMP"
  fi
  if [[ -n "${BACKUP_DOCKER_CONTAINER:-}" ]]; then
    TOC_COUNT="$(docker exec -i "$BACKUP_DOCKER_CONTAINER" pg_restore --list < "$VERIFY_SOURCE" | wc -l | tr -d '[:space:]')"
  else
    TOC_COUNT="$(pg_restore --list "$VERIFY_SOURCE" | wc -l | tr -d '[:space:]')"
  fi
  if [[ -z "$TOC_COUNT" || "$TOC_COUNT" -le 0 ]]; then
    echo "Backup TOC verification failed: empty pg_restore --list output" >&2
    write_status_file "failed" "0" "" ""
    exit 3
  fi
  echo "verify_entries=$TOC_COUNT"
fi

SHA256="$(sha256sum "$FINAL_FILE" | awk '{print $1}')"
echo "$SHA256" > "$FINAL_FILE.sha256"
SIZE_BYTES="$(wc -c < "$FINAL_FILE" | tr -d ' ')"
BASENAME="$(basename "$FINAL_FILE")"

write_status_file "ok" "$SIZE_BYTES" "$SHA256" "$BASENAME"
echo "backup=$FINAL_FILE size_bytes=$SIZE_BYTES sha256=$SHA256"

find "$BACKUP_DIR" -maxdepth 1 -type f \( -name '*.dump' -o -name '*.dump.enc' \) \
  -mtime "+$RETENTION_DAYS" -print -delete
