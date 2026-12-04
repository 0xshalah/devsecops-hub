# Wave 1 verification: observability and backup/restore

Date: 2026-12-04. Baseline before this batch: `a1a56b4`.

## What shipped

### Observability

- `GET /metrics` Prometheus text endpoint with optional `METRICS_TOKEN` Bearer guard.
- `http_requests_total{method,route,status}` and `http_request_duration_seconds` histogram.
- `db_up` and `db_pool_connections{state}` gauges.
- `connector_probe_total{provider,status}` counter from the Jenkins health loop.
- `cron_runs_total{job,status}`, `cron_duration_seconds`, and
  `cron_last_success_timestamp_seconds{job}` for retention, evidence, and automation cron.
- `GET /api/v1/status` with version, uptime, maintenance flag, and DB component.
- `MAINTENANCE_MODE` blocks mutations except auth, ingest, webhooks, cron, health, metrics, status.
- `ops/prometheus/alerts.yml` and `ops/grafana/dashboard.json`.
- Runbooks: `docs/runbooks/observability.md`, `docs/runbooks/backup-restore.md`.

### Backup and restore

- `scripts/backup_postgres.sh`: `pg_dump -Fc`, checksum, optional AES-256-CBC encryption,
  retention.
- `scripts/restore_postgres.sh`: checksum verification, `RESTORE_CONFIRM=YES` guard, Docker or
  native restore, row-count verification.
- `scripts/migration_dry_run.sh`: applies a migration in `BEGIN`/`ROLLBACK` on a disposable DB.

## Evidence

### Tests

```text
pytest tests/test_observability.py -q
3 passed

pytest -q
230 passed, 355 warnings in 87.78s
```

The observability tests assert:

- `/metrics` contains `http_requests_total` for `/health`.
- `db_up 1` is exposed.
- `/metrics` returns `401` without the Bearer token when `METRICS_TOKEN` is set.
- `/api/v1/status` reports `ok`, `database=up`, and `maintenance=false`.
- `MAINTENANCE_MODE` returns `503` with `Retry-After: 60` for a mutation.

### Backup

```text
backup=scratch/backups/devsecops-20261204T170748Z.dump
size_bytes=138666
sha256=f91540247bccb460004c922a1f5b2246bb5800f30e8dab712eb308afe90c3717
```

### Restore drill

Restored into a disposable `devsecops_restore_test` database:

```text
restore_complete container=dsh-pg target=devsecops_restore_test
 workspaces | 2
 findings   | 57
 audit_logs | 89
```

Source database returned the same counts: `2 | 57 | 89`. The test database was dropped after
verification.

### Migration dry-run

```text
dry_run file=migrations/20261202150000_automation-and-approvals.sql
target=devsecops_migration_test
BEGIN
CREATE TABLE
CREATE INDEX
CREATE TABLE
CREATE INDEX
ROLLBACK
dry_run_ok
```

`to_regclass('public.automation_rules')` was `NULL` after the rollback, confirming the migration
did not persist.

### Prometheus rule tests

```text
docker run --rm --entrypoint promtool ... prom/prometheus:v2.55.1 test rules alerts.test.yml
SUCCESS
```

All five tested alerts matched expected labels and annotations: backend down, DB down, high error
rate, cron stale, and connector auth errors.

### Live Prometheus / Alertmanager drill

- Prometheus target `devsecops-hub` scraped `/metrics` as `up`.
- Eight rule groups loaded from `ops/prometheus/alerts.yml`.
- Backend stopped for >2 minutes: `DevSecOpsHubDown` reached `firing` and appeared in Alertmanager
  as `active`.
- Backend restarted with the database stopped: `db_up 0`, `DevSecOpsHubDatabaseDown` reached
  `firing` and appeared in Alertmanager as `active`.
- Database restarted: `db_up 1`; both alerts cleared from Prometheus after the configured hold.
- A temporary Prometheus instance was used for the drill because the local Docker bridge could not
  reach the host; the committed config keeps `host.docker.internal` for normal Docker Desktop use.

### Object storage script dry-run

A synthetic manifest with one 11-byte object passed checksum and dry-run validation:

```text
would_restore bucket=bucket key=obj.bin bytes=11
objects=1 dry_run=True
```

No live InsForge bucket was available in this environment.

### DR drill

`scripts/dr_drill.sh` created a throwaway database, restored the latest dump, compared core row
counts, and dropped the database:

```text
source_counts=2,57,89
drill_counts=2,57,89
dr_drill_ok
```

This is a local logical-restore drill, not a network or primary-host failover.

### Status page

`/status` is a public, server-rendered page. It reads `/api/v1/status` with no auth and renders
`Operational`/`Operasional` plus database, maintenance, uptime, and version. Verified with:

```text
status_page:200
Service status
Operational
```

With `dsh_locale=id` it rendered `Status layanan` and `Operasional`.

## Honest gaps

- The Prometheus/Alertmanager stack was run for the drill, but it is not a persistent production
  deployment here; the rules and dashboard are committed as files.
- Metrics are per process and reset on restart.
- No distributed tracing yet.
- The backup covers PostgreSQL; the SARIF/SBOM object-storage scripts exist but have not been run
  against a live InsForge bucket in this environment.
- The backup sidecar is defined in `compose.prod.yml`, but it was not started here because
  `.env.prod` is not present in this workspace.
- No scheduled game day; the local DR drill covers logical restore, not primary/network failover.

## Jenkins

Build #82 SUCCESS on `dafd3bd69691c8251a067936f7f9a9668d0c6468`, duration 146681 ms.

## Next

1. Run Prometheus + Alertmanager locally against `/metrics`, verify two alerts fire.
2. Add object-storage backup/restore.
3. Add backup schedule to deployment (sidecar or external cron).
4. Then start the performance baseline for Wave 2.
