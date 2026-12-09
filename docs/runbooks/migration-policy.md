# Database Migration Safety & Expand/Contract Policy

## Expand/Contract Pattern (Zero-Downtime Rule)

Every schema change must keep the previous application version working during rolling deploys and emergency rollbacks:

1. **Expand (Release N)**:
   - Add new tables (`CREATE TABLE IF NOT EXISTS`), nullable columns or columns with fast defaults (`ADD COLUMN IF NOT EXISTS`), and non-blocking indexes (`CREATE INDEX IF NOT EXISTS`).
   - Dual-write in application code if migrating values from an old column to a new column.
2. **Backfill (Release N / async job)**:
   - Backfill historical rows in bounded batches (never a single lock-holding `UPDATE` across 100k+ rows).
   - Validate row parity before switching reads.
3. **Switch Reads (Release N+1)**:
   - Point application reads to the new schema after verifying the backfill and canary stability.
4. **Contract (Release N+2 or later)**:
   - Drop obsolete columns/tables only after the old application version is no longer deployable for rollback.
   - **Never rename or drop a live column in the same release that removes its references.**

## Mandatory Rollback Plan Per Migration

Every new migration (`migrations/<YYYYMMDDHHMMSS>_<slug>.sql`, starting from `20261205090000`) MUST ship with a matching rollback script:

- Path: `migrations/rollback/<YYYYMMDDHHMMSS>_<slug>.down.sql`
- Required first line: `-- rollback-for: <YYYYMMDDHHMMSS>_<slug>.sql`
- Required comments: explicit **data-loss notes** documenting what data must be exported before rollback and what conditions block rollback (e.g., active legal holds).
- Required DDL: idempotent `DROP ... IF EXISTS` / safe inverse statements.

## Checksum Workflow

`ops/migrations-checksums.json` stores CRLF-normalized (`\r\n` -> `\n`) SHA-256 hashes of every `migrations/*.sql` file (kept outside `migrations/` so SQL-only migration tools such as `insforge db migrations up` never reject a non-SQL JSON file).

- When adding a **new** migration:
  ```bash
  python scripts/migration_checksums.py --update
  python scripts/migration_checksums.py --verify
  ```
- **Never** run `--update` to hide edits to an already-applied migration. Fix forward with a new timestamped migration file instead.

## Dry-Run Verification Before Production Apply

Restore the latest backup into a disposable database and test both forward idempotency (`up`) and rollback/re-apply (`down-up` or `up-down`) inside a rolled-back transaction:

```bash
# On an already-migrated copy (proves rollback + clean re-apply):
MIGRATION_DRY_RUN_MODE=down-up \
  MIGRATION_ROLLBACK_FILE=migrations/rollback/20261205090000_platform-controls.down.sql \
  MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_migration_drill PGUSER=postgres \
  bash scripts/migration_dry_run.sh migrations/20261205090000_platform-controls.sql

# Plain idempotent forward check:
MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_migration_drill PGUSER=postgres \
  bash scripts/migration_dry_run.sh migrations/20261205090000_platform-controls.sql
```

## CI Enforcement

`backend/tests/test_migration_safety.py` runs automatically inside Jenkins (`Backend: ASVS + unit tests` stage) and fails the build if:

1. Any `migrations/*.sql` file is missing from `ops/migrations-checksums.json` or its SHA-256 differs from the recorded checksum.
2. Any migration at or after `20261205090000` lacks a non-empty `migrations/rollback/<stem>.down.sql` with the `-- rollback-for:` header.
3. Any migration at or after `20261205090000` contains `CREATE TABLE`, `CREATE [UNIQUE] INDEX`, or `ADD COLUMN` without `IF NOT EXISTS`.
