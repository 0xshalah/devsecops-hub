---
title: "Runbook: Backup & Restore Operations"
shortTitle: Backup & Restore Runbook
summary: Encrypted PostgreSQL dump, SHA-256 verification, object storage restore, tenant-scoped pruning, and safety guardrails.
status: local
owner: Infrastructure & Database Team
audience: Database operators, SREs
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

Operational checklist for creating encrypted PostgreSQL logical backups, verifying `.sha256` checksums and TOC listings, restoring into disposable databases, syncing SARIF/SBOM object storage, and executing single-tenant pruned restores.

> [!WARNING]
> Verified locally on Docker `dsh-pg` and `scripts/dev/storage_stub.py`. Automated WAL/PITR and live InsForge bucket backup execution are not exercised in this single-host environment.

## Prerequisites {#prerequisites}

- Access to `dsh-pg` container or `DATABASE_URL` with read/restore privileges.
- `BACKUP_ENCRYPTION_PASSPHRASE` exported from secret manager when `BACKUP_REQUIRE_ENCRYPTION=1`.

## Backup and Restore Checklist {#checklist}

- Verify backup file exists, is non-zero, and matches its `.sha256` digest.
- Verify `pg_restore --list` displays expected application tables (`workspaces`, `findings`, `audit_logs`).
- Run a restore drill against a disposable database before trusting an archive.
- Back up SARIF/SBOM object storage separately (`scripts/backup_storage.py`), because SQL dumps do not include bucket blobs.
- Confirm `/metrics` reports `backup_last_status 1` and `backup_status_file_valid 1`.

```bash title="Create encrypted backup and test restore into a disposable database"
BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops \
  BACKUP_DIR=backups BACKUP_RETENTION_DAYS=14 \
  BACKUP_REQUIRE_ENCRYPTION=1 BACKUP_VERIFY=1 \
  bash scripts/backup_postgres.sh

docker exec dsh-pg psql -U postgres -d postgres -c "CREATE DATABASE devsecops_restore_test;"
RESTORE_CONFIRM=YES RESTORE_DOCKER_CONTAINER=dsh-pg \
  TARGET_PGDATABASE=devsecops_restore_test PGUSER=postgres \
  bash scripts/restore_postgres.sh backups/devsecops-YYYYMMDDTHHMMSSZ.dump.enc
```

## Rollback and Recovery Verification {#rollback}

If a restore fails mid-run or row counts diverge from source, drop the disposable target database, select the previous verified archive, and re-run with `RESTORE_DRY_RUN=1` first:

```bash title="Verify core row counts and restore object storage"
docker exec dsh-pg psql -U postgres -d devsecops_restore_test -c \
  "SELECT 'workspaces', count(*) FROM workspaces UNION ALL SELECT 'findings', count(*) FROM findings UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;"

python scripts/restore_storage.py --from backups/storage --dry-run
python scripts/restore_storage.py --from backups/storage
```

## Do Not Do This {#do-not-do-this}

> [!CAUTION]
> - **Do not** remove or bypass the `RESTORE_CONFIRM=YES` guard in `scripts/restore_postgres.sh`.
> - **Do not** restore directly over the live `devsecops` database; always restore into a clean database and cut over deliberately.
> - **Do not** hardcode `BACKUP_ENCRYPTION_PASSPHRASE` in shell scripts, Cron definitions, or Git commits.
> - **Do not** assume a PostgreSQL dump backs up SARIF/SBOM bucket objects.

## Expected Output and Security Notes {#expected-output}

- `workspaces`, `findings`, and `audit_logs` counts match source (`2, 57, 89` in local drill verification).
- Single-tenant exports (`scripts/tenant_restore.sh <WORKSPACE_UUID>`) guarantee `foreign == 0` across every tenant table and strip other tenants' accounts from `auth.users`.
- Related docs: [Backup & DR](/docs/backup-dr), [DR Game Day Runbook](/docs/runbooks-dr-game-day), and [Migration Policy Runbook](/docs/runbooks-migration-policy).
- Source verification: `docs/runbooks/backup-restore.md`, `scripts/backup_postgres.sh`, and `scripts/restore_postgres.sh`.
