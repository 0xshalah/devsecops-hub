# Monthly Observability & Incident Game Day Runbook

## Cadence

Run once per month (first business Tuesday) in staging or local rehearsal before enabling new automation or schema changes. Rotate the Incident Lead and Scribe roles across engineers so no single person holds tribal recovery knowledge.

## Roles

- **Incident Lead**: Declares scenario start, enforces safety boundaries, decides maintenance-mode activation, and signs off recovery.
- **Operator**: Runs mitigation commands, inspects `/api/v1/status`, `/metrics`, traces, and logs.
- **Scribe**: Records UTC timestamps, observed HTTP codes, alert firing times, RTO, and postmortem action items.
- **Observer (second person)**: Follows `docs/runbooks/observability.md` independently to identify missing steps or ambiguous wording.

## Severity Matrix

| Severity | Definition | Response Target | Communication Cadence |
|---|---|---|---|
| **SEV1** | Complete API outage, database unavailable, or cross-tenant data integrity risk | Immediate (< 15 min) | Status page + stakeholder update every 15 min |
| **SEV2** | Core workflow degraded (e.g., SARIF ingest failing, elevated 5xx > 5%, cron stuck) | < 30 min | Update every 30 min |
| **SEV3** | Single connector degraded, non-blocking automation failure, latency above p95 budget | Next business hour | Summary on resolution |
| **SEV4** | Cosmetic issue, non-critical alert noise, documentation gap | Normal sprint triage | Post-fix changelog |

## Communication Protocol

1. Declare incident in the team channel with severity, one-sentence user impact, and Incident Lead name.
2. Enable `MAINTENANCE_MODE=true` if writes must pause while mitigating database or storage faults; verify `/status` reflects maintenance.
3. Never paste tokens, passwords, `.env` snippets, cookies, or raw SARIF payloads into incident channels or postmortems.
4. Publish an all-clear update only after `/api/v1/health/ready` returns `200`, `db_up` is `1`, and firing alerts return to inactive.
5. Complete a blameless postmortem using `docs/runbooks/postmortem-template.md` within 24 hours for SEV1/SEV2 or any game day.

## Scenarios

### 1. Database container / primary unavailable
- Run `BASE_URL=http://127.0.0.1:8000 GAME_DAY_CONTAINER=dsh-pg OUTAGE_SECONDS=60 bash scripts/game_day.sh`.
- Verify `/api/v1/health/ready` transitions `200 -> 503 -> 200`, `db_up` transitions `1 -> 0 -> 1`, and `DevSecOpsHubDatabaseDown` fires if outage exceeds 1 minute.
- Confirm zero data loss (`workspaces`, `findings`, `audit_logs` counts unchanged).

### 2. Scheduled cron failure
- Trigger `/api/v1/cron/retention` while DB is unreachable or with a simulated failure.
- Confirm `cron_runs_total{status="error"}` increments, `cron_last_failure_timestamp_seconds` updates, and `DevSecOpsHubCronFailed` fires.
- Recover dependency, re-run cron manually, and verify `cron_last_success_timestamp_seconds` advances.

### 3. CI connector unreachable / auth error
- Point a non-production connector at an unreachable or unauthorized stub target.
- Confirm `connector_probe_total` records `degraded` or `auth_error` without leaking credentials in logs.
- Restore valid connector credentials and confirm probe recovery.

### 4. Notification channel down
- Simulate webhook/notifier 5xx or timeout in staging.
- Confirm bounded timeout/retry behavior does not stall API request threads or health checks.

### 5. Maintenance mode activation
- Start backend with `MAINTENANCE_MODE=true`.
- Verify mutating endpoints (e.g., `POST /api/v1/views`) return `503` with `Retry-After: 60` and `X-Request-ID`.
- Verify `GET /api/v1/status` reports `"maintenance": true` while health, metrics, auth, ingest, webhooks, and cron remain reachable.
- Disable `MAINTENANCE_MODE=false` and confirm normal operation resumes.
