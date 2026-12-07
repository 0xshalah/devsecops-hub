# Runbook: observability and incident response

## What exists

| Signal | Where | Notes |
|---|---|---|
| Liveness | `GET /health`, `GET /api/v1/health/live` | Process is accepting requests |
| Readiness | `GET /api/v1/health/ready` | Executes `SELECT 1` |
| Status | `GET /api/v1/status` | Version, uptime, maintenance flag, DB component |
| Metrics | `GET /metrics` | Prometheus text; optional Bearer token via `METRICS_TOKEN` |
| Request timing | `Server-Timing` response header | Per request, useful for a single trace |
| Request ID | `X-Request-ID` / logs | Use it to correlate an error response with logs |
| Access log | `app.access` JSON stdout | Per-request contract with `request_id`, `workspace_id`, `actor_type`, `route`, `status`, `duration_ms` |
| Connector probes | `GET /metrics` series `connector_probe_total` | Jenkins background probes |

Metrics are **per process**. If the backend runs with multiple workers, scrape every worker or put a
real collector in front. Do not treat one worker's counter as the global total.

## Log contract

Every HTTP request emits a single-line JSON record from the `app.access` logger via `JsonLogFormatter`:

```json
{"ts":"2026-12-07T00:00:00+00:00","level":"INFO","logger":"app.access","msg":"http_request","request_id":"...","method":"GET","route":"/api/v1/services","status":200,"duration_ms":12.4,"workspace_id":"...","actor_type":"human"}
```

Rules enforced in `backend/app/core/request_context.py`:

- Incoming `X-Request-ID` values are accepted only when matching `^[A-Za-z0-9._-]{1,64}$`; otherwise a 32-hex ID is generated and echoed in `X-Request-ID`.
- `route` uses the FastAPI route template (`normalize_route`), never raw query strings or tokens.
- `actor_type` is `human`, `mcp`, or `anonymous`; `workspace_id` is populated on authenticated workspace context resolution.
- Request headers, cookies, Authorization bearers, SARIF bodies, and PII are never serialized into access logs.
- Maintenance mode `503` and unhandled `500` responses pass through the same logging and metrics path.

## Prometheus scrape

```yaml
scrape_configs:
  - job_name: devsecops-hub
    metrics_path: /metrics
    authorization:
      credentials_file: /etc/prometheus/devsecops-hub-metrics-token
    static_configs:
      - targets: ["devsecops-hub-backend:8000"]
```

Load `ops/prometheus/alerts.yml` into Prometheus and import `ops/grafana/dashboard.json` into
Grafana. Both are baseline dashboards, not a replacement for an on-call rotation.

## Alert first actions

### Backend down
1. Check the container/process and recent logs by `request_id`.
2. `GET /health` and `GET /api/v1/health/ready`.
3. If the database is also down, follow `backup-restore.md`; do not restart blindly if a migration
   is in progress.
4. Open an incident if the outage exceeds 5 minutes.

### Database down
1. Check the database host/container and connection pool.
2. Confirm `db_up 0` and `GET /api/v1/health/ready` return failure.
3. Stop writes with `MAINTENANCE_MODE=true` if the API is still accepting mutations.
4. Restore only after confirming the last backup checksum.

### High error rate
1. Find the top route in the `http_requests_total{status=~"5.."}` series.
2. Correlate 5xx requests with `request_id` in logs.
3. Check whether the failure is isolated to a connector, storage, or a single workspace.
4. If a deploy caused it, use the release rollback procedure; otherwise patch forward.

### High latency
1. Identify the route from `http_request_duration_seconds_bucket`.
2. Check DB pool saturation, slow query, connector timeout, or large SARIF/SBOM upload.
3. For a single tenant, check whether the query is unbounded; do not restart the API to hide it.

### Cron stale
1. `GET /api/v1/status` and check the scheduler/caller.
2. Check `cron_last_success_timestamp_seconds{job="..."}` for the affected job.
3. Run the job manually with the configured secret and inspect the response.
4. Do not mark the schedule healthy until a new success timestamp appears.

### Pool saturated
1. `db_pool_connections{state="checkedout"}` near `size`.
2. Look for long-running requests, missing indexes, or a stuck transaction.
3. Reduce concurrency or restart only after capturing the current queries.

### Connector auth error
1. Open Connectors and run `Test connection`.
2. Rotate the API token if it expired; do not paste the token into chat or logs.
3. Confirm the probe counter drops after a successful test.

## Maintenance mode

Set `MAINTENANCE_MODE=true` and restart the backend. Mutating requests return `503` with
`Retry-After: 60`; health, status, metrics, auth, ingest, webhooks, and cron remain available.
Turn it off only after the database and migration checks are green.

## Incident checklist

- [ ] Severity and owner assigned.
- [ ] Customer impact stated in one sentence.
- [ ] Start time, detection time, and affected workspace recorded.
- [ ] Mitigation applied and verified with a health/metrics check.
- [ ] Data loss ruled out or confirmed.
- [ ] Timeline and follow-up actions written within 24 hours.

## Known gaps

- No distributed tracing yet; `Server-Timing` is per request only.
- No external alert delivery; Prometheus/Alertmanager must be supplied.
- No status page UI; `/api/v1/status` is the machine-readable source.
- Metrics are in-process and reset on restart.
