# Service Level Objectives (SLO) and Error Budget Policy

## SLO Table

| Service / Flow | SLI | Target | Window | Error Budget | Alert / Rule Source |
|---|---|---:|---|---|---|
| Core API availability | Ratio of non-5xx responses (`http_requests_total`) | 99.5% | 30 days | 0.5% (3.6h equivalent) | `ops/prometheus/slo.rules.yml` |
| Findings list latency | `p95` duration on `GET /api/v1/findings` (`http_request_duration_seconds_bucket`) | < 500 ms | 5m rolling / 30d review | < 5% over budget | `ops/prometheus/alerts.yml` / P1 budget |
| SARIF ingestion success | Ratio of non-5xx responses on `POST /api/v1/ingest/sarif` | 99.0% | 30 days | 1.0% | `http_requests_total{route="/api/v1/ingest/sarif"}` |
| Scheduled cron reliability | Ratio of `status="ok"` runs in `cron_runs_total` (`retention`, `evidence`, `automation`) | 99.0% | 30 days | 1.0% | `ops/prometheus/alerts.yml` (`DevSecOpsHubCronFailed`) |

## Multi-Window Burn Rate Alerts

For the 99.5% 30-day API availability SLO (`error_budget = 0.005`), Prometheus evaluates:

- **Fast burn (`DevSecOpsHubErrorBudgetFastBurn`, critical)**: `slo:api_error_ratio:rate1h > 14.4 * 0.005` (`7.2%`) AND `slo:api_error_ratio:rate5m > 14.4 * 0.005` for `2m`. Consumes ~2% of the 30-day budget in 1 hour.
- **Slow burn (`DevSecOpsHubErrorBudgetSlowBurn`, warning)**: `slo:api_error_ratio:rate6h > 6 * 0.005` (`3.0%`) AND `slo:api_error_ratio:rate30m > 6 * 0.005` for `15m`. Consumes ~5% of the 30-day budget in 6 hours.

## Error Budget Policy

1. **Budget healthy (> 25% remaining)**: Normal feature velocity and scheduled releases continue.
2. **Budget warning (0% to 25% remaining)**: Require reliability review on every schema/API change and resolve open P1/P2 observability defects before new features.
3. **Budget exhausted (<= 0% remaining)**: **Feature freeze**. Pause non-critical feature releases; dedicate engineering work to root-cause remediation, automated tests, and operational hardening until the trailing error rate stays below target for 7 consecutive days or the rolling window recovers.

## Review Cadence

- **Weekly**: On-call lead checks burn rate alerts, `cron_runs_total{status="error"}`, and `GET /api/v1/platform/observability/summary`.
- **Monthly**: Review 30-day SLO compliance alongside the game-day postmortem (`docs/runbooks/game-day.md`) and adjust targets or alert thresholds only with documented justification.
