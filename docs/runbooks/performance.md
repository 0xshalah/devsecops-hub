# Performance Budgets & 100k-Finding Load Harness

## Agreed p95 Latency Budgets (100 services / 100,000 findings tenant)

| Endpoint | p95 Budget | Notes |
|---|---:|---|
| `GET /api/v1/findings?page_size=50` | **500 ms** | Default risk-sorted triage table page |
| `GET /api/v1/findings?kev_only=true&page_size=50` | **500 ms** | Filtered KEV queue backed by partial index `idx_findings_kev` |
| `GET /api/v1/services` | **500 ms** | 100 services with aggregated open/KEV counts |
| `GET /api/v1/metrics/overview` | **500 ms** | Executive KPI summary aggregated in SQL |
| `GET /api/v1/health/ready` | **100 ms** | Lightweight DB `SELECT 1` readiness probe |

**Regression policy**: Any p95 regression exceeding **20%** above the recorded baseline or exceeding the endpoint budget blocks promotion until indexes or queries are optimized.

## Running the One-Command 100k Benchmark

The harness creates a disposable database (`devsecops_perf_100k`), seeds 100 deterministic services and 100,000 deterministic findings via PostgreSQL `generate_series`, starts an isolated backend on port `8002`, measures `p50`/`p95`/`p99` latency per endpoint, fails non-zero on any budget violation or 5xx, and drops `devsecops_perf_100k` on exit:

```bash
bash scripts/perf_100k_bench.sh
```

Never run `scripts/seed_100k.sql` directly against the primary `devsecops` database.

## Query-Plan & N+1 Guard (P2)

- Automated CI guard: `backend/tests/test_query_budgets.py` executes all 19 list/overview endpoints against small (`2x`) and scaled (`10x`) workspace datasets and asserts both strict per-endpoint SELECT query budgets and exact `O(1)` constant query count (`q_count(10x) == q_count(2x)`).
- Partial covering indexes in `migrations/20261208090000_query-plan-indexes.sql` eliminate sort / heap-recheck bottlenecks for `findings` (`idx_findings_ws_active_risk_id`), MTTR (`idx_findings_ws_resolved_mttr`), `scan_runs` (`idx_scan_runs_ws_active_started_desc`), and `sbom_documents` (`idx_sbom_documents_ws_active_created_desc`).
- Re-run `EXPLAIN (ANALYZE, BUFFERS)` whenever adding a new filter or sort key to any list endpoint.

## Job Queue DLQ

- Heavy jobs (`evidence`, `archive`, `digest`, `retest`) are persisted in `background_jobs` (workspace-scoped) and enqueued asynchronously via `POST /api/v1/jobs` or `POST /api/v1/evidence/export/async` returning `202 Accepted`.
- Workers claim due jobs with `FOR UPDATE SKIP LOCKED` on PostgreSQL via `POST /api/v1/cron/jobs`, `POST /api/v1/jobs/worker/run`, or `python scripts/job_worker.py`.
- Each job enforces `timeout_seconds` (`asyncio.wait_for`), bounded exponential backoff between retries up to `max_attempts`, and transitions exhausted jobs to `dead_letter` (DLQ).
- Inspect DLQ entries via `GET /api/v1/jobs?status=dead_letter`, monitor `job_queue_depth{job_type,status}` and `job_queue_dlq_depth` on `/metrics` (alert `DevSecOpsHubJobQueueDLQ`), and replay repaired jobs via `POST /api/v1/jobs/{job_id}/replay`.

## Rate Limiting & Backpressure (P4)

- **Per-tenant sliding window**: `TENANT_RATE_LIMIT_REQUESTS` (default `1200` req / `60s` per `workspace_id`). Exceeding the limit returns HTTP `429` with `Retry-After`, `X-RateLimit-Limit`, and `X-RateLimit-Remaining: 0`, and increments `rate_limit_rejections_total{scope="tenant"}`. Noisy neighbors never throttle other workspaces.
- **Per-token sliding window**: `TOKEN_RATE_LIMIT_REQUESTS` (default `300` req / `60s` per MCP or service-account token). Exceeding the limit returns HTTP `429` and increments `rate_limit_rejections_total{scope="token"}`.
- **In-flight backpressure**: `MAX_IN_FLIGHT_REQUESTS` (default `256` concurrent requests per worker). Saturated workers shed excess traffic immediately with HTTP `503` + `Retry-After: 5` and increment `rate_limit_rejections_total{scope="backpressure"}`.
- **Health immunity**: `/health`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/status`, and `/metrics` bypass both rate limiting and in-flight backpressure so liveness/readiness probes and Prometheus scrapes remain `200 OK` during burst storms.

## Capacity & Cost Model (P4)

Sizing targets derived from the P1/P2 100-service / 100,000 findings PostgreSQL benchmark (`findings` p95 `147 ms`, `services` p95 `129 ms`, `overview` p95 `483 ms`, MTTR index scan `0.142 ms`):

| Tier | Services | Findings | API Replicas | Worker Replicas | PostgreSQL Sizing | Est. Monthly Infra |
|---|---:|---:|---:|---:|---|---:|
| Small (`free`) | 10 | 10,000 | 1 (1 vCPU / 1 GB) | 1 (0.5 vCPU / 512 MB) | 1 vCPU / 2 GB RAM / 20 GB SSD | $35 |
| Standard (`team`) | 100 | 100,000 | 2 (2 vCPU / 2 GB) | 1 (1 vCPU / 1 GB) | 2 vCPU / 4 GB RAM / 50 GB SSD | $115 |
| Enterprise | 1,000 | 1,000,000 | 4 (2 vCPU / 4 GB) | 2 (1 vCPU / 2 GB) | 4 vCPU / 16 GB RAM / 250 GB SSD | $420 |

### Cost per 1,000 findings (Standard 100,000 findings tier)

| Component | Basis (100k findings) | Est. Monthly Cost | Cost per 1,000 findings |
|---|---|---:|---:|
| PostgreSQL rows + partial indexes | ~1.8 KB/row + ~0.9 KB indexes (~270 MB total) | $45.00 | $0.45 |
| Compressed SARIF + SBOM object storage | ~15 KB gzipped per scan run (~500 MB/mo) | $5.00 | $0.05 |
| API + async job worker compute | 2 API + 1 worker replica | $55.00 | $0.55 |
| Automated encrypted backups + logs | 30-day nightly encrypted pg_dump retention | $10.00 | $0.10 |
| **Total** | **100,000 findings baseline** | **$115.00** | **$1.15** |
