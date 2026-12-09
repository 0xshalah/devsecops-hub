---
title: "Runbook: Database Migration Policy"
shortTitle: Migration Policy Runbook
summary: Zero-downtime expand/contract rules, mandatory rollback scripts, CRLF-safe SHA-256 checksums, and transactional dry-runs.
status: implemented
owner: Database & Backend Engineering
audience: Backend developers, database reviewers, release engineers
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

Every PostgreSQL schema change in DevSecOps Hub must preserve backward compatibility during rolling deploys and emergency rollbacks. CI enforces these rules automatically via `backend/tests/test_migration_safety.py` and `scripts/release_migration_gate.py`.

## Prerequisites {#prerequisites}

- Local `dsh-pg` container with a restored copy (`devsecops_migration_drill`) for transactional dry-runs.
- Python 3.12 to run `scripts/migration_checksums.py` and `scripts/release_migration_gate.py`.

## Expand/Contract Checklist and Commands {#checklist}

- **Expand (Release N)**: Add tables (`CREATE TABLE IF NOT EXISTS`), nullable/defaulted columns (`ADD COLUMN IF NOT EXISTS`), and non-blocking indexes (`CREATE INDEX IF NOT EXISTS`).
- **Backfill**: Update historical rows in bounded batches (never lock 100k+ rows in one transaction).
- **Switch Reads (Release N+1)**: Read the new schema only after backfill parity is verified.
- **Contract (Release N+2)**: Drop obsolete columns only after older app versions can no longer be rolled back.
- Ship a paired rollback script at `migrations/rollback/<YYYYMMDDHHMMSS>_<slug>.down.sql` starting with `-- rollback-for: <file>.sql` and explicit data-loss notes.
- Update and verify `ops/migrations-checksums.json`, then run transactional dry-runs (`up` and `down-up`).

```bash title="Update checksums, run release migration gate, and execute transactional dry-run"
python scripts/migration_checksums.py --update
python scripts/migration_checksums.py --verify
python scripts/release_migration_gate.py

MIGRATION_DRY_RUN_MODE=down-up \
  MIGRATION_ROLLBACK_FILE=migrations/rollback/20261205090000_platform-controls.down.sql \
  MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_migration_drill PGUSER=postgres \
  bash scripts/migration_dry_run.sh migrations/20261205090000_platform-controls.sql
```

## Rollback Procedure {#rollback}

Before executing any `.down.sql` script on a live database:

1. Check active workspace legal holds (`GET /api/v1/platform/legal-holds`); active holds block destructive table/column drops.
2. Export affected data per the data-loss notes inside the `.down.sql` header.
3. Run the `.down.sql` file on a restored copy first, then apply cleanly inside a maintenance window if required.

## Do Not Do This {#do-not-do-this}

> [!CAUTION]
> - **Do not** edit an already-applied `migrations/*.sql` file and re-run `--update` to hide the diff; always fix forward with a new timestamped migration.
> - **Do not** omit `IF NOT EXISTS` on `CREATE TABLE`, `CREATE INDEX`, or `ADD COLUMN` statements.
> - **Do not** rename or drop a live column in the same release that removes application reads to it.
> - **Do not** run `CREATE INDEX CONCURRENTLY` inside a `BEGIN`/`ROLLBACK` transaction block.

## Expected Output and Related Links {#expected-output}

- `scripts/migration_checksums.py --verify` exits `0` with CRLF-normalized SHA-256 parity across Windows and Linux CI.
- `scripts/migration_dry_run.sh` prints `dry_run_ok mode=down-up` and `dry_run_ok mode=up`.
- Related docs: [Release Runbook](/docs/runbooks-release), [Backup & Restore Runbook](/docs/runbooks-backup-restore), and [Data Governance](/docs/data-governance).
- Source verification: `docs/runbooks/migration-policy.md`, `scripts/migration_dry_run.sh`, and `ops/migrations-checksums.json`.
