# Runbook: backup, restore, and migration safety

## Scope and targets

| Component | Backup Mechanism | Encryption | Retention | Target RPO | Target RTO |
|---|---|---|---|---|---|
| PostgreSQL (`devsecops`) | Scheduled `pg_dump -Fc` (`scripts/backup_postgres.sh`) | AES-256-CBC PBKDF2 (`BACKUP_REQUIRE_ENCRYPTION=1`) + `.sha256` | 14 days default (`BACKUP_RETENTION_DAYS`) | 24 hours (daily; tighten after WAL/PITR) | < 15 min logical restore (measured in D4); 4h ceiling for full DR |
| Object storage (SARIF/SBOM) | Manifest + SHA-256 dump (`scripts/backup_storage.py`) | Bucket SSE + manifest SHA-256 verification | Aligned with workspace retention policy | 24 hours | < 30 min logical restore |
| Config & secrets (`.env.prod`, encryption keys) | Never included in DB/storage backups; restored exclusively from secret manager | Managed KMS / secret store | Versioned in secret manager | 0 (declarative) | < 15 min |

- **PostgreSQL**: logical backup with `pg_dump -Fc`, optional TOC verification (`BACKUP_VERIFY=1`), and atomic status reporting (`BACKUP_STATUS_FILE`) exposed via `/metrics`.
- **Object storage**: SARIF/SBOM bucket is **not** covered by the SQL dump. Back up the bucket separately before claiming a complete restore.

## Backup

### Docker Postgres

```bash
BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops \
BACKUP_DIR=backups BACKUP_RETENTION_DAYS=14 \
bash scripts/backup_postgres.sh
```

### Hosted Postgres

```bash
DATABASE_URL='postgresql://user:pass@host:5432/devsecops' \
BACKUP_DIR=backups BACKUP_ENCRYPTION_PASSPHRASE='...' \
bash scripts/backup_postgres.sh
```

The script writes `*.dump`, a `.sha256`, prints size and checksum, and deletes archives older than
`BACKUP_RETENTION_DAYS`. The passphrase is read from the environment; never put it in the script.

### Backup verification

- [ ] File exists and size is non-zero.
- [ ] `.sha256` matches.
- [ ] `pg_restore --list` shows the expected tables.
- [ ] A restore drill has been run on a disposable database.
- [ ] Failure of the backup job produces an alert.

## Object storage backup

The SQL dump does not contain SARIF/SBOM objects. Use the database keys to back up the configured
InsForge bucket:

```bash
python scripts/backup_storage.py --out backups/storage
python scripts/backup_storage.py --out backups/storage --limit 100   # smoke run
```

The script writes objects plus `manifest.json` with bucket, key, size, and SHA-256. It reads keys
from `scan_runs.sarif_storage_key` and `sbom_documents.storage_key`.

Restore without writing:

```bash
python scripts/restore_storage.py --from backups/storage --dry-run
```

Restore for real:

```bash
python scripts/restore_storage.py --from backups/storage
```

The restore verifies each checksum before uploading. It does not delete objects that are missing
from the backup; do that deliberately, never by default.

## Scheduled backup sidecar

`compose.prod.yml` includes a `backup` service based on `postgres:16`. It runs
`scripts/backup_postgres.sh` every `BACKUP_INTERVAL_SECONDS` (default 86400) and writes to the
`backup_data` volume. Set `DATABASE_URL` in `.env.prod`; the script also accepts
`BACKUP_RETENTION_DAYS` and `BACKUP_ENCRYPTION_PASSPHRASE`.

```bash
docker compose -f compose.prod.yml up -d backup
docker compose -f compose.prod.yml logs -f backup
```

A failed run is logged and atomically writes `status=failed` to `BACKUP_STATUS_FILE` while preserving the previous `last_success_at` timestamp. Backend `/metrics` reads `BACKUP_STATUS_FILE` and exposes `backup_status_file_valid`, `backup_last_status`, `backup_last_success_timestamp_seconds`, and `backup_last_size_bytes`.

### Backup failed
1. Check `docker compose -f compose.prod.yml logs --tail=100 backup` and inspect `BACKUP_STATUS_FILE` (`status`, `finished_at`, `last_success_at`).
2. Confirm disk space on `/backups`, database reachability, `openssl` availability, and `BACKUP_ENCRYPTION_PASSPHRASE` presence (never echo the passphrase).
3. Run a manual encrypted backup with `BACKUP_REQUIRE_ENCRYPTION=1 BACKUP_VERIFY=1` and confirm `backup_last_status 1` and `backup_status_file_valid 1` on `/metrics`.

### Backup stale
1. Check `backup_last_success_timestamp_seconds` and confirm whether the backup sidecar or host cron stopped running.
2. Inspect recent container restarts or OOM events on the `backup` service.
3. Trigger an immediate verified backup and verify `time() - backup_last_success_timestamp_seconds` drops below 26 hours (`93600` seconds).

## Restore drill

Create a disposable database, restore, compare counts, then drop the database.

```bash
docker exec dsh-pg psql -U postgres -d postgres -c "CREATE DATABASE devsecops_restore_test;"
RESTORE_CONFIRM=YES RESTORE_DOCKER_CONTAINER=dsh-pg \
TARGET_PGDATABASE=devsecops_restore_test PGUSER=postgres \
bash scripts/restore_postgres.sh backups/devsecops-....dump
```

Native Postgres:

```bash
RESTORE_CONFIRM=YES TARGET_DATABASE_URL='postgresql://.../restore_db' \
bash scripts/restore_postgres.sh backups/devsecops-....dump
```

Expected output includes counts for `workspaces`, `findings`, and `audit_logs`. Compare them with
the source database before declaring success:

```sql
SELECT 'workspaces', count(*) FROM workspaces
UNION ALL SELECT 'findings', count(*) FROM findings
UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;
```

Dry-run without restoring:

```bash
RESTORE_DRY_RUN=1 RESTORE_DOCKER_CONTAINER=dsh-pg \
bash scripts/restore_postgres.sh backups/devsecops-....dump
```

## Tenant-scoped restore

To restore or export a single workspace without exposing any other tenant's rows:

```bash
# Optional: pass an encrypted archive with BACKUP_ENCRYPTION_PASSPHRASE in env
bash scripts/tenant_restore.sh <WORKSPACE_UUID> [backups/devsecops-....dump.enc]
```

What `scripts/tenant_restore.sh` guarantees:

1. Refuses any target database name that does not start with `devsecops_tenant_restore_` (and never touches `devsecops`).
2. Restores into a disposable database, executes `scripts/sql/tenant_prune.sql` (`session_replication_role = replica` for safe pruning, restored to `origin` before commit), and verifies every workspace-scoped table via `scripts/sql/tenant_verify.sql` (`target == source` and `foreign == 0`).
3. Exports the pruned database to `backups/tenant-<ws8>-<stamp>.dump` (+ `.sha256`), re-imports that export into a second clean database, re-runs `tenant_verify.sql`, and drops both disposable databases on exit.

### Non-tenant table policy (enforced by `backend/tests/test_tenant_tables.py`)

| Table | Has `workspace_id` | Decision during tenant prune | Rationale |
|---|---|---|---|
| `public.workspaces` | No (`id` is workspace ID) | Keep only `id = target_ws` | Workspace root record |
| `public.account_deletion_requests` | No (`user_id`) | Keep only users with membership in `target_ws` | User PII scoped via `workspace_memberships` |
| `public.threat_intel_cache` | No | Keep | Public EPSS/CISA KEV cache with no tenant data |
| `public.webhook_deliveries` | No | Delete all rows | Ephemeral anti-replay delivery hashes across tenants |
| `auth.users` | No (external schema) | Keep only users with membership in `target_ws` | Prevents leaking other tenants' user accounts/emails |
| `realtime.messages` | No (external schema) | Delete all rows | Ephemeral realtime broadcast buffer |

## Migration safety

Before applying a migration to a real database:

```bash
MIGRATION_DRY_RUN_DOCKER_CONTAINER=dsh-pg TARGET_PGDATABASE=devsecops_restore_test \
PGUSER=postgres bash scripts/migration_dry_run.sh migrations/2026....sql
```

The script runs the file inside `BEGIN`/`ROLLBACK`, so `CREATE TABLE`/`INDEX` are rolled back.
`CREATE INDEX CONCURRENTLY` cannot run in a transaction and must be handled separately.

Rules:

1. Add columns as nullable or with defaults; do not rewrite a large table in one step.
2. Add new tables/indexes before the application depends on them.
3. Keep a forward migration for every change; do not edit an already-applied migration.
4. Run the migration on a restored copy first.
5. Record the migration filename, checksum, target, and result.

## Restore evidence log

| Date | Source | Target | Rows checked | Result | Operator |
|---|---|---|---|---|---|
| 2026-12-04 | `devsecops` logical dump | `devsecops_restore_test` | workspaces 2, findings 57, audit 89 | PASS | Hermes local drill |

## Known gaps

- No automated WAL/PITR or cross-region backup.
- Object-storage backup/restore is scripted but has not been exercised against a live InsForge
  bucket in this environment.
- The backup sidecar is defined in `compose.prod.yml`; it still needs a real `.env.prod` and a
  restore test against the production target.
- The restore script intentionally requires `RESTORE_CONFIRM=YES`; never remove that guard.
