#!/usr/bin/env bash
# Fail-closed release migration gate: verifies checksums, rollback pairs, idempotent DDL,
# and runs a transactional dry-run on the latest migration when a Postgres target is set.
set -euo pipefail

PYTHON_BIN="${PYTHON:-python}"
"$PYTHON_BIN" scripts/release_migration_gate.py

if [[ -n "${MIGRATION_DRY_RUN_DOCKER_CONTAINER:-}" || -n "${MIGRATION_DRY_RUN_DATABASE_URL:-}" ]]; then
  LATEST="$(ls -1 migrations/*.sql | sort | tail -n 1)"
  bash scripts/migration_dry_run.sh "$LATEST"
fi
