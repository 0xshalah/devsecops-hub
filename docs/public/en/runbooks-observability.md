---
title: "Runbook: Observability & Incident Response"
shortTitle: Observability Runbook
summary: On-call alert triage checklist, maintenance mode rollback, trace lookup commands, and incident guardrails.
status: implemented
owner: Site Reliability Engineering
audience: On-call SREs, platform operators
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

Step-by-step response procedure for backend outages, database errors, 5xx spikes, cron failures, connector auth errors, and SLO error-budget burn alerts. Derived directly from the operational runbook `docs/runbooks/observability.md`.

## Prerequisites {#prerequisites}

- Terminal access to backend logs (`app.access` JSON stdout) and `/metrics` (with `METRICS_TOKEN` if configured).
- Authenticated session with `audit:read` for `/api/v1/platform/observability/traces/{trace_id}`.

## Operator Checklist and Triage Commands {#checklist-and-commands}

- Assign severity and incident owner, and state customer impact in one sentence.
- Record start time, detection time, affected `workspace_id`, `request_id`, and `trace_id`.
- Check liveness, readiness, status, and Prometheus `db_up` / `http_requests_total` series.
- Apply mitigation (maintenance mode or release rollback) and verify recovery on `/metrics`.
- Rule out or confirm data loss, and document timeline within 24 hours.

```bash title="Run rapid health, DB, and error-rate diagnostics"
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -fsS http://127.0.0.1:8000/api/v1/status
curl -fsS -H "Authorization: Bearer $METRICS_TOKEN" http://127.0.0.1:8000/metrics | grep -E '^(db_up|http_requests_total|cron_runs_total|db_pool_connections)'
```

## Mitigation and Rollback {#rollback}

When writes must be paused during a database outage or severe 5xx burn, enable maintenance mode or roll back the last deploy:

```bash title="Enable maintenance mode (pauses mutations with HTTP 503 + Retry-After: 60)"
# Set MAINTENANCE_MODE=true in service environment and restart backend:
MAINTENANCE_MODE=true

# Or roll back staging container image immediately:
export IMAGE_TAG=<previous_short_sha>
docker compose -f compose.staging.yml up -d --wait
```

Health, status, metrics, auth, ingest, webhooks, and cron endpoints stay reachable during maintenance mode. Disable `MAINTENANCE_MODE` only after `/api/v1/health/ready` and `db_up 1` are green.

## Do Not Do This {#do-not-do-this}

> [!CAUTION]
> - **Do not** restart the backend blindly while a database migration is actively running.
> - **Do not** paste connector tokens, session cookies, or `METRICS_TOKEN` into incident chat or logs.
> - **Do not** treat a single worker's in-process `/metrics` counter as the cluster global total across multiple replicas.
> - **Do not** mark a stale cron alert resolved until `cron_last_success_timestamp_seconds` advances.

## Expected Output and Failure Modes {#expected-output}

After mitigation, `GET /api/v1/health/ready` returns `200`, `db_up` equals `1`, and `GET /api/v1/platform/observability/summary` confirms 5xx error rates dropped back within the 99.5% 30-day SLO budget (`14.4x` fast burn / `6x` slow burn thresholds).

## Security, Tenant Notes, and Related Links {#security-and-links}

- Trace inspection is tenant-isolated; cross-tenant `trace_id` queries return `404`.
- Related docs: [Observability](/docs/observability), [Release Runbook](/docs/runbooks-release), and [Backup & Restore Runbook](/docs/runbooks-backup-restore).
- Source verification: `docs/runbooks/observability.md` and `docs/runbooks/slo.md`.
