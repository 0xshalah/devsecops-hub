---
title: Backup, Restore & Disaster Recovery
shortTitle: Backup & DR
summary: Encrypted PostgreSQL backups, object-storage manifest sync, single-tenant pruned restores, and verified local DR drills.
status: local
owner: Infrastructure & Database Team
audience: Database operators, SREs, compliance auditors
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

This guide covers how DevSecOps Hub backs up PostgreSQL and SARIF/SBOM object storage, verifies archives via SHA-256 checksums, restores single workspaces without cross-tenant leakage, and validates recovery times in local DR drills.

> [!WARNING]
> **Status transparency (`local`)**: Encrypted `pg_dump`, checksum verification, tenant-scoped restore pruning, and local DR game day drills (measured logical RTO of **10 seconds**) are implemented and verified against local `dsh-pg` and `scripts/dev/storage_stub.py`. Automated WAL/PITR, multi-region failover, and live InsForge bucket backup execution remain unverified in this single-host environment.

## Prerequisites {#prerequisites}

- PostgreSQL 16 client tools (`pg_dump`, `pg_restore`, `psql`) or access to the `dsh-pg` Docker container.
- `openssl` available in PATH when `BACKUP_REQUIRE_ENCRYPTION=1` is enabled.
- `BACKUP_ENCRYPTION_PASSPHRASE` supplied exclusively through the environment or secret manager (never stored in scripts or Git).

## Scope, RPO, and RTO Targets {#targets}

| Component | Mechanism | Encryption & Integrity | Target RPO | Target RTO |
| --- | --- | --- | --- | --- |
| PostgreSQL (`devsecops`) | `scripts/backup_postgres.sh` (`pg_dump -Fc`) | AES-256-CBC PBKDF2 + `.sha256` | 24 hours (daily) | < 15 min logical restore |
| Object storage (SARIF/SBOM) | `scripts/backup_storage.py` | Bucket SSE + manifest SHA-256 | 24 hours | < 30 min logical restore |
| Secrets & `.env.prod` | External secret manager only | Managed KMS | 0 (declarative) | < 15 min |

## Backup and Tenant-Scoped Restore Commands {#backup-commands}

```bash title="Run encrypted PostgreSQL backup and verify TOC"
BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops \
  BACKUP_DIR=backups BACKUP_RETENTION_DAYS=14 \
  BACKUP_REQUIRE_ENCRYPTION=1 BACKUP_VERIFY=1 \
  bash scripts/backup_postgres.sh
```

```bash title="Back up object storage and perform single-tenant pruned restore"
python scripts/backup_storage.py --out backups/storage
bash scripts/tenant_restore.sh <WORKSPACE_UUID> backups/devsecops-YYYYMMDDTHHMMSSZ.dump.enc
```

## Expected Output {#expected-output}

- `backup_postgres.sh` writes `*.dump.enc` and `*.sha256`, atomically updates `BACKUP_STATUS_FILE` (exposed via `/metrics` as `backup_last_status 1`), and prints archive size and digest.
- `tenant_restore.sh` restores into a disposable `devsecops_tenant_restore_*` database, executes `scripts/sql/tenant_prune.sql`, verifies `foreign == 0` via `scripts/sql/tenant_verify.sql`, exports the pruned dump, and drops disposable databases on exit.

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Recovery |
| --- | --- | --- |
| Restore script refuses to run | Missing explicit `RESTORE_CONFIRM=YES` or non-disposable DB name | Set `RESTORE_CONFIRM=YES` and target a clean database; never overwrite live `devsecops`. |
| Checksum mismatch on `.sha256` | Truncated or corrupted dump file | Do not restore the corrupted archive; fall back to the previous verified dump. |
| Object storage 404 after DB restore | SQL dump does not include SARIF/SBOM blobs | Run `python scripts/restore_storage.py --from backups/storage --dry-run` then restore for real. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Non-tenant table pruning rules (`auth.users`, `webhook_deliveries`, `threat_intel_cache`) are enforced in CI by `backend/tests/test_tenant_tables.py` so tenant restores never leak another workspace's users or data.
- Related runbooks: [Backup & Restore Runbook](/docs/runbooks-backup-restore), [DR Game Day Runbook](/docs/runbooks-dr-game-day), and [Migration Policy Runbook](/docs/runbooks-migration-policy).
- Source verification: `docs/runbooks/backup-restore.md` and `docs/runbooks/dr-game-day.md`.
