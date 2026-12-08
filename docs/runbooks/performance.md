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
