---
title: Observability, Tracing & Alerts
shortTitle: Observability
summary: Structured JSON access logs, W3C traceparent correlation traces, Prometheus metrics, and SLO burn-rate alerts.
status: implemented
owner: Site Reliability Engineering
audience: SREs, platform operators, on-call engineers
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

DevSecOps Hub exposes health probes, Prometheus metrics, structured JSON access logs, and in-process W3C `traceparent` correlation traces so operators can detect regressions, isolate failing DB or connector spans, and track 30-day API availability error budgets.

> [!NOTE]
> Metrics and correlation traces are **per process** in memory. For multi-worker or multi-node deployments, scrape every backend replica and forward traces to an external OpenTelemetry Collector.

## Prerequisites {#prerequisites}

- Backend reachable at `http://127.0.0.1:8000` (or staging `:8010`).
- Optional `METRICS_TOKEN` environment variable configured to protect `GET /metrics`.
- Authenticated user with `audit:read` permission to query `/api/v1/platform/observability/*`.

## Signals, Endpoints, and Prometheus Configuration {#signals-and-endpoints}

| Signal | Endpoint / Source | Auth / Notes |
| --- | --- | --- |
| Liveness | `GET /health`, `GET /api/v1/health/live` | Public; bypasses rate limits and backpressure |
| Readiness | `GET /api/v1/health/ready` | Public; runs PostgreSQL `SELECT 1` |
| Status | `GET /api/v1/status` | Public; version, uptime, maintenance flag, DB health |
| Prometheus metrics | `GET /metrics` | Optional `Authorization: Bearer <METRICS_TOKEN>` |
| Correlation traces | `GET /api/v1/platform/observability/traces` | Requires `audit:read`; tenant-isolated (`404` cross-tenant) |
| Route latency summary | `GET /api/v1/platform/observability/summary` | Requires `audit:read`; aggregate p50/p95 and 5xx rate |

```yaml title="Prometheus scrape configuration"
scrape_configs:
  - job_name: devsecops-hub
    metrics_path: /metrics
    authorization:
      credentials_file: /etc/prometheus/devsecops-hub-metrics-token
    static_configs:
      - targets: ["devsecops-hub-backend:8000"]
```

```bash title="Query readiness, metrics, and tenant correlation traces"
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -fsS -H "Authorization: Bearer $METRICS_TOKEN" http://127.0.0.1:8000/metrics | grep -E '^(db_up|http_requests_total)'
curl -fsS -b cookies.txt http://127.0.0.1:8000/api/v1/platform/observability/summary
```

## Expected Output {#expected-output}

Every HTTP response echoes `X-Request-ID`, `Server-Timing`, and `traceparent: 00-<trace_id>-<span_id>-01`, and emits a single-line `app.access` JSON log record:

```json title="Structured app.access log line"
{"ts":"2026-12-08T00:00:00+00:00","level":"INFO","logger":"app.access","msg":"http_request","request_id":"a1b2c3d4","method":"GET","route":"/api/v1/services","status":200,"duration_ms":12.4,"workspace_id":"ws-uuid","actor_type":"human"}
```

## Failure Modes and Recovery {#failure-modes}

| Alert / Failure | Meaning | Immediate Action |
| --- | --- | --- |
| `db_up 0` or `/api/v1/health/ready` non-200 | PostgreSQL unreachable | Enable `MAINTENANCE_MODE=true` if writes still land; follow [Observability Runbook](/docs/runbooks-observability). |
| `DevSecOpsHubErrorBudgetFastBurn` | 14.4x error budget burn against 99.5% 30d SLO | Isolate top 5xx route in `/api/v1/platform/observability/summary` and roll back if deploy-induced. |
| `backup_last_status 0` | Nightly encrypted backup failed | Inspect backup logs and run manual encrypted backup per [Backup & Restore Runbook](/docs/runbooks-backup-restore). |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Access logs and DB/HTTP spans never serialize `Authorization` headers, cookies, raw SQL bind parameters, SARIF bodies, or PII.
- `GET /api/v1/platform/observability/traces/{trace_id}` enforces strict `workspace_id` isolation and returns `404` for traces belonging to another tenant.
- Related runbook: [Observability Runbook](/docs/runbooks-observability) and [Performance & Quotas](/docs/performance).
- Source verification: `docs/runbooks/observability.md` and `backend/app/routes/observability.py`.
