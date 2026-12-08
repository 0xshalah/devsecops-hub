---
title: "Runbook: Performance Triage & 100k Benchmark"
shortTitle: Performance Runbook
summary: Diagnose p95 latency spikes, N+1 query regressions, rate-limit bursts, and job queue DLQ backlogs safely.
status: implemented
owner: Platform Performance Team
audience: SREs, backend engineers
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

Use this runbook when `/api/v1/platform/observability/summary` or Prometheus shows p95 latency exceeding the 500 ms endpoint budget, when `rate_limit_rejections_total` spikes, or when `DevSecOpsHubJobQueueDLQ` alerts fire.

## Prerequisites {#prerequisites}

- Access to `/metrics`, `/api/v1/platform/observability/summary`, and `/api/v1/jobs?status=dead_letter`.
- Local `dsh-pg` container if running the disposable 100k-finding benchmark.

## Triage Checklist and Commands {#checklist}

- Identify the slowest route template via `GET /api/v1/platform/observability/summary` and `http_request_duration_seconds_bucket`.
- Check `db_pool_connections{state="checkedout"}` for pool saturation.
- Check `rate_limit_rejections_total{scope=...}` (`tenant`, `token`, or `backpressure`).
- Inspect `job_queue_dlq_depth` and `GET /api/v1/jobs?status=dead_letter`.
- Reproduce query plans against a disposable database with `EXPLAIN (ANALYZE, BUFFERS)`.

```bash title="Run N+1 query budget tests and disposable 100k PostgreSQL benchmark"
cd backend && python -m pytest tests/test_query_budgets.py tests/test_rate_limit_backpressure.py -q
cd .. && bash scripts/perf_100k_bench.sh
```

## Mitigation and Rollback {#rollback}

- If a newly deployed filter or sort caused a >20% p95 regression, roll back the release image ([Release Runbook](/docs/runbooks-release)) or disable the feature flag (`PUT /api/v1/platform/feature-flags/{flag_key}` with `enabled: false`).
- If a single workspace or token is flooding the API, verify per-tenant (`1200/60s`) and per-token (`300/60s`) limiters are isolating the blast radius while `/api/v1/health/ready` stays `200 OK`.
- After fixing a transient downstream failure causing DLQ jobs, replay them with `POST /api/v1/jobs/{job_id}/replay`.

## Do Not Do This {#do-not-do-this}

> [!CAUTION]
> - **Do not** run `scripts/seed_100k.sql` against the live `devsecops` database.
> - **Do not** restart the backend to hide an unbounded query; capture the slow query and `trace_id` first.
> - **Do not** disable health-endpoint immunity when tuning rate limits or `MAX_IN_FLIGHT_REQUESTS`.

## Expected Output and Related Links {#expected-output}

- `test_query_budgets.py` passes with exact `O(1)` query counts (`q_count(10x) == q_count(2x)`).
- `perf_100k_bench.sh` reports all endpoints under `500 ms` p95 (`100 ms` for `/api/v1/health/ready`) and drops `devsecops_perf_100k` cleanly.
- Related docs: [Performance & Quotas](/docs/performance), [Observability Runbook](/docs/runbooks-observability), and [Migration Policy Runbook](/docs/runbooks-migration-policy).
- Source verification: `docs/runbooks/performance.md` and `scripts/perf_100k_bench.sh`.
