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
