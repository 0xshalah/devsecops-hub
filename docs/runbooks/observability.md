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
| Correlation trace | `traceparent` + `/api/v1/platform/observability/traces` | W3C traceparent IDs with server, DB, and connector spans |
| Latency summary | `GET /api/v1/platform/observability/summary` | Process-lifetime p50/p95 and 5xx error rate per route template |
| Access log | `app.access` JSON stdout | Per-request contract with `request_id`, `trace_id`, `workspace_id`, `actor_type`, `route`, `status`, `duration_ms` |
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

## Correlation tracing and latency summary

Every request starts an in-process W3C `traceparent`-compatible correlation trace (`backend/app/core/tracing.py`):

- Incoming valid `traceparent` headers preserve `trace_id`; responses echo `traceparent: 00-<trace_id>-<root_span_id>-01`.
- SQLAlchemy `Engine` hooks record `db` spans with `db.system` and SQL keyword `db.operation` only (never statement SQL or bind parameters).
- Outbound connector requests via `safe_request` record `http_client` spans with `http.method`, `net.peer.name`, and `http.status_code` only (never URL paths, query strings, or secrets).
- Sampling is controlled by `TRACE_SAMPLE_RATE` (default `1.0`); `5xx` responses are always retained. Ring buffer capacity is bounded by `TRACE_BUFFER_SIZE` (default `1000`, max `200` spans per trace).
- `GET /api/v1/platform/observability/traces` and `/traces/{trace_id}` require `audit:read` and enforce workspace isolation (returning `404` for other tenants).
- `GET /api/v1/platform/observability/summary` requires `audit:read` and exposes process-lifetime route templates and aggregate p50/p95/error_rate only (no tenant-specific rows).

**Limitations**: traces live in per-process memory, are lost on process restart, and are not exported via OTLP across processes. Replace or bridge to an OpenTelemetry collector before multi-node production scale.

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

### Connector degraded
1. Open Connectors and inspect recent probe errors for latency spikes or timeouts.
2. Verify upstream CI controller reachability and TLS certificate validity.
3. Confirm `connector_probe_total{status="degraded"}` stops increasing after recovery.

### Server errors
1. Query `app.access` JSON logs for `status: 500` and capture `request_id` and `trace_id`.
2. Fetch `GET /api/v1/platform/observability/traces/{trace_id}` to pinpoint whether failure occurred in API, DB, or connector spans.
3. Check `db_up` and recent deploys; roll back or enable `MAINTENANCE_MODE=true` if errors persist.

### Cron failed
1. Check `cron_runs_total{status="error"}` and `cron_last_failure_timestamp_seconds` to identify the failing job (`retention`, `evidence`, or `automation`).
2. Correlate the failure timestamp with `app.access` and application error logs via `request_id`.
3. Verify database health, storage connectivity, and secret configuration, then re-run the job manually and confirm `cron_last_success_timestamp_seconds` advances.

### Error budget burn
1. Refer to `docs/runbooks/slo.md` for current burn rate thresholds (`14.4x` fast burn / `6x` slow burn against the 99.5% 30-day API availability SLO).
2. Treat `DevSecOpsHubErrorBudgetFastBurn` as a high-priority incident: mitigate active 5xx routes immediately.
3. If the 30-day error budget is exhausted, trigger a feature freeze and prioritize reliability fixes until burn normalizes.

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

- Tracing uses an in-process correlation ring buffer (lost on restart, no cross-service OTLP export).
- No external alert delivery; Prometheus/Alertmanager must be supplied.
- Metrics are in-process and reset on restart.
