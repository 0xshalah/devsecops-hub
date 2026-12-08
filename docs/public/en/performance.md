---
title: Performance, Rate Limits & Background Jobs
shortTitle: Performance
summary: 100k-finding p95 latency budgets, O(1) query-plan CI guards, async job DLQ, and per-tenant rate limits with health immunity.
status: implemented
owner: Platform Performance Team
audience: Backend engineers, SREs, capacity planners
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

DevSecOps Hub enforces strict latency budgets, constant-query (`O(1)`) SQL plans, asynchronous job queues with Dead-Letter Queues (DLQ), and multi-layer rate limiting so one busy workspace or burst scan never degrades other tenants or health probes.

## Prerequisites {#prerequisites}

- Local PostgreSQL container (`dsh-pg`) for running the disposable 100k-finding benchmark.
- Backend test environment (`pytest`) to run `backend/tests/test_query_budgets.py`.

## Latency Budgets and Traffic Protections {#budgets-and-limits}

Agreed p95 latency budgets on a 100-service / 100,000-finding tenant:

| Endpoint | p95 Budget | Guard / Index |
| --- | --- | --- |
| `GET /api/v1/findings?page_size=50` | `500 ms` | Partial index `idx_findings_ws_active_risk_id` |
| `GET /api/v1/findings?kev_only=true&page_size=50` | `500 ms` | Partial index `idx_findings_kev` |
| `GET /api/v1/services` | `500 ms` | Aggregated SQL counts (`O(1)` queries) |
| `GET /api/v1/metrics/overview` | `500 ms` | SQL MTTR index `idx_findings_ws_resolved_mttr` |
| `GET /api/v1/health/ready` | `100 ms` | Lightweight `SELECT 1`; immune to rate limits |

### Multi-Layer Rate Limits and Backpressure

- **Per-tenant sliding window**: `TENANT_RATE_LIMIT_REQUESTS` (default `1200` req / `60s` per `workspace_id`) -> HTTP `429` with `Retry-After`.
- **Per-token sliding window**: `TOKEN_RATE_LIMIT_REQUESTS` (default `300` req / `60s` per MCP or service-account token) -> HTTP `429`.
- **In-flight backpressure**: `MAX_IN_FLIGHT_REQUESTS` (default `256` concurrent requests per worker) -> HTTP `503` with `Retry-After: 5`.
- **Health immunity**: `/health`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/status`, and `/metrics` always bypass rate limiting and backpressure.

```bash title="Run query-plan CI guard and 100k disposable benchmark"
cd backend && python -m pytest tests/test_query_budgets.py tests/test_rate_limit_backpressure.py tests/test_job_queue.py -q
bash scripts/perf_100k_bench.sh
```

```bash title="Inspect async job DLQ and replay a failed job"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/jobs?status=dead_letter"
curl -fsS -X POST -b cookies.txt "{{ORIGIN}}/api/v1/jobs/<JOB_ID>/replay"
```

## Expected Output {#expected-output}

- `test_query_budgets.py` verifies `q_count(10x) == q_count(2x)` across all 19 list/overview endpoints (zero N+1 regressions).
- `perf_100k_bench.sh` seeds a disposable `devsecops_perf_100k` database, reports `p50`/`p95`/`p99` below budget, and drops `devsecops_perf_100k` on exit.

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Recovery |
| --- | --- | --- |
| `429 Too Many Requests` on valid client | Burst polling exceeded per-tenant or per-token quota | Respect `Retry-After` and paginate rather than polling tightly. |
| `DevSecOpsHubJobQueueDLQ` alert fires | Background job exhausted `max_attempts` retries | Query `GET /api/v1/jobs?status=dead_letter`, resolve root cause, and call `POST /api/v1/jobs/{job_id}/replay`. |
| p95 regression > 20% in benchmark | Missing composite/partial index on new filter | Run `EXPLAIN (ANALYZE, BUFFERS)` and add an index via [Migration Policy](/docs/runbooks-migration-policy). |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Never run `scripts/seed_100k.sql` against the live `devsecops` database.
- Background jobs (`background_jobs`) and rate-limit buckets are strictly partitioned by `workspace_id`.
- Related guides: [Performance Runbook](/docs/runbooks-performance), [Observability](/docs/observability), and [Commercial & Sizing](/docs/commercial).
- Source verification: `docs/runbooks/performance.md` and `backend/tests/test_query_budgets.py`.
