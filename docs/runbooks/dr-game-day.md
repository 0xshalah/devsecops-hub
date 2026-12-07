# Disaster recovery game day

Run this quarterly, or before a major migration. The goal is not a perfect score; it is finding the
step that nobody wrote down.

## Scenario

The primary PostgreSQL host is gone. The last logical backup is 47 minutes old. Operators must
restore into a clean database, verify the restore, bring the app back, and prove that object storage
still matches the database keys.

## Roles

- **Incident lead** — owns the clock and the decision to fail over.
- **Database operator** — runs backup and restore commands.
- **Application operator** — switches `DATABASE_URL`, restarts backend, checks `/api/v1/status`.
- **Scribe** — records timestamps and every command that differed from this runbook.

## Preconditions

- A recent backup exists and its `.sha256` sidecar is present.
- The target database name is new and empty; never restore over the live database.
- `RESTORE_CONFIRM=YES` is intentional and typed by the database operator.
- Object storage credentials are available through the secret manager, not pasted into chat.

## Timeline

1. Declare the incident and start the clock.
2. Snapshot the failed state: last known backup, last successful cron, last alert.
3. Create an empty target database.
4. Restore the latest archive and compare row counts.
5. Start the backend against the target; check `/api/v1/status` and `/metrics`.
6. Restore object storage from `scripts/backup_storage.py` output.
7. Run one authenticated read and one write on a non-production workspace.
8. Record recovery time and every manual step.
9. Destroy the drill database and rotate any credential exposed during the exercise.

## Commands

```bash
# 1. Back up the source (or use the latest scheduled backup).
BACKUP_DOCKER_CONTAINER=dsh-pg PGUSER=postgres PGDATABASE=devsecops \
  bash scripts/backup_postgres.sh

# 2. Restore into a throwaway database.
docker exec -i dsh-pg createdb -U postgres devsecops_dr_drill
RESTORE_CONFIRM=YES RESTORE_DOCKER_CONTAINER=dsh-pg \
  TARGET_PGDATABASE=devsecops_dr_drill PGUSER=postgres \
  bash scripts/restore_postgres.sh backups/devsecops-YYYYMMDDTHHMMSSZ.dump

# 3. Verify core counts.
docker exec -i dsh-pg psql -U postgres -d devsecops_dr_drill -v ON_ERROR_STOP=1 -c \
  "SELECT 'workspaces' AS table, count(*) FROM workspaces
   UNION ALL SELECT 'findings', count(*) FROM findings
   UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;"

# 4. Object storage: dry-run, then restore.
python scripts/restore_storage.py --from backups/storage --dry-run
python scripts/restore_storage.py --from backups/storage

# 5. Application smoke.
curl -fsS http://127.0.0.1:8000/api/v1/status
curl -fsS http://127.0.0.1:8000/metrics | grep '^db_up'
```

## Pass criteria

- Restore completes without a checksum error.
- `workspaces`, `findings`, and `audit_logs` counts match the source.
- `/api/v1/status` reports `ok` and `db_up 1`.
- Object storage checksums match the manifest.
- Recovery time is recorded, and the drill database is destroyed.

## Local drill result (2026-12-04)

`scripts/dr_drill.sh` was executed against the local `dsh-pg` container:

```text
source_counts=2,57,89
drill_counts=2,57,89
dr_drill_ok
```

The script creates a disposable database, restores, compares counts, and drops the database on exit.
It does not cover a real network failover, a lost primary, or a live InsForge bucket.

## Local DR Game Day result (2026-12-08)

Full DB + object-storage loss rehearsal executed against encrypted D1 backup `devsecops-20261207T182801Z.dump.enc`, secondary backend instance on port `8001`, and local storage stub (`scripts/dev/storage_stub.py`):

- **T0 (disaster declared)**: `2026-12-07T18:51:01Z`
- **T1 (encrypted DB restored into `devsecops_dr_gameday`)**: `2026-12-07T18:51:04Z` (`source_counts=2,57,89`, `dr_counts=2,57,89`)
- **T2 (port 8001 backend smoke passed)**: `2026-12-07T18:51:07Z` (`smoke_ok`, **DB RTO = 6 seconds**)
- **T3–T5 (storage backup -> complete wipe 404 -> dry-run -> restore -> SHA-256 verified)**: `2026-12-07T18:51:11Z` (**Total logical RTO = 10 seconds**)
- **BLOCKED**: Full network/primary-host failover (single host) and live InsForge storage bucket (no service key in this environment). See `docs/evidence/waves/D4.md`.
