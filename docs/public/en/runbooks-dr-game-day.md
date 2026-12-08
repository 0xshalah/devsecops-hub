---
title: "Runbook: Disaster Recovery Game Day"
shortTitle: DR Game Day Runbook
summary: Quarterly end-to-end PostgreSQL and object-storage disaster recovery rehearsal, pass criteria, and local measured RTO.
status: local
owner: Infrastructure & SRE Team
audience: Incident leads, database operators, application operators
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

Run this disaster recovery rehearsal quarterly or before major schema migrations. The objective is to verify every recovery command under time pressure and expose undocumented steps before a real outage occurs.

> [!WARNING]
> **Status transparency (`local`)**: Local DR rehearsals (`scripts/dr_drill.sh` and the 2026-12-08 game day against encrypted `pg_dump` + local storage stub) achieved a measured **6-second DB RTO** and **10-second total logical RTO**. Multi-host network failover and live InsForge bucket restore remain unverified on this single host.

## Prerequisites {#prerequisites}

- Roles assigned: Incident lead, Database operator, Application operator, Scribe.
- Latest encrypted PostgreSQL backup + `.sha256` sidecar and object-storage backup directory (`backups/storage`).
- Clean throwaway database name (`devsecops_dr_drill`); never target the live database.

## Game Day Checklist and Commands {#checklist}

- Declare the drill start time (`T0`) and snapshot current source row counts.
- Restore the latest verified dump into a clean throwaway database (`RESTORE_CONFIRM=YES`).
- Compare `workspaces`, `findings`, and `audit_logs` counts against source.
- Start a secondary backend pointing at the restored DB and verify `/api/v1/status` and `db_up 1`.
- Dry-run and execute object-storage restore (`scripts/restore_storage.py`), verifying SHA-256 checksums.
- Record total RTO, drop the throwaway database, and rotate any temporary credentials used.

```bash title="Execute automated local DR drill or manual game day steps"
bash scripts/dr_drill.sh

# Manual verification queries against throwaway database:
docker exec -i dsh-pg psql -U postgres -d devsecops_dr_drill -v ON_ERROR_STOP=1 -c \
  "SELECT 'workspaces' AS tbl, count(*) FROM workspaces
   UNION ALL SELECT 'findings', count(*) FROM findings
   UNION ALL SELECT 'audit_logs', count(*) FROM audit_logs;"
```

## Rollback and Drill Cleanup {#rollback}

Because drills operate strictly on throwaway databases (`devsecops_dr_drill` / `devsecops_dr_gameday`) and a secondary port (`8001`), rollback means stopping the secondary backend process and dropping the drill database:

```bash title="Clean up disposable drill database"
docker exec -i dsh-pg dropdb -U postgres --if-exists devsecops_dr_drill
```

## Do Not Do This {#do-not-do-this}

> [!CAUTION]
> - **Do not** point the live production/staging backend at a drill database or vice versa.
> - **Do not** run a drill without verifying the `.sha256` sidecar first.
> - **Do not** leave disposable drill databases or temporary credentials behind after the game day finishes.

## Expected Output and Related Links {#expected-output}

```text title="Verified local DR drill output"
source_counts=2,57,89
drill_counts=2,57,89
dr_drill_ok
```

- Related docs: [Backup & DR](/docs/backup-dr) and [Backup & Restore Runbook](/docs/runbooks-backup-restore).
- Source verification: `docs/runbooks/dr-game-day.md` and `scripts/dr_drill.sh`.
