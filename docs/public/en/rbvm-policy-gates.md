---
title: RBVM Scoring & Policy Gates
shortTitle: RBVM & Policy Gates
summary: Prioritize real exploit risk by combining CVSS, FIRST EPSS, CISA KEV, and service exposure tiers with honest MTTR accounting.
status: implemented
owner: AppSec Engineering Team
audience: AppSec engineers, engineering managers, developers
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

Risk-Based Vulnerability Management (RBVM) ensures engineering teams fix actively exploited, internet-facing vulnerabilities first instead of chasing theoretical CVSS scores. AppSec engineers configure workspace thresholds in `/dashboard/policy-gates`, and developers triage prioritized queues in `/dashboard/findings`.

## Prerequisites {#prerequisites}

- At least one tracked service with an accurate exposure tier (`internet_facing`, `internal_prod`, or `staging_dev`) configured in `/dashboard/services`.
- Threat intel sync (`POST /api/v1/threat-intel/sync`) or SARIF ingestion with CVE identifiers so FIRST EPSS and CISA KEV enrichment applies.

## Composite Risk Formula and Policy Bands {#rbvm-formula}

Each finding receives a normalized `0-100` composite risk score weighted across four inputs: base severity (`CVSS`), exploit probability (`FIRST EPSS`), active exploitation (`CISA KEV`), and `Service.exposure`.

| Priority Band | Default SLA Target | Gate Behavior (Fail-Closed) |
| --- | --- | --- |
| `CISA KEV` (Active Exploit) | `3-7 days` (override) | Blocks release immediately unless formally risk-accepted by AppSec/Owner |
| `P0_CRITICAL` | `7 days` | Blocks release when count exceeds workspace threshold |
| `P1_HIGH` | `14-30 days` | Blocks on high EPSS (`>= 0.70`) or verified secret leaks |
| `P2_MEDIUM` | `30-90 days` | Tracked with SLA burn-down and weekly backlog metrics |
| `P3_LOW` | `90-180 days` | Tracked without blocking CI pipelines |

Query prioritized open KEV findings or inspect workspace policy gates via the API:

```bash title="Query prioritized KEV findings and active policy gates"
curl -fsS -H "Authorization: Bearer $DEVSECOPS_HUB_TOKEN" \
  "{{ORIGIN}}/api/v1/findings?status=open&kev_only=true&page=1&page_size=20"

curl -fsS -H "Authorization: Bearer $DEVSECOPS_HUB_TOKEN" \
  "{{ORIGIN}}/api/v1/policies"
```

## Honest MTTR Accounting {#honest-mttr}

Repeated CI scans update `last_seen_at` without ever resetting `first_seen_at`. Findings marked as `false_positive` or `risk_accepted` are excluded from MTTR calculations so remediation velocity metrics cannot be artificially inflated.

## Expected Output {#expected-output}

`GET /api/v1/metrics/overview?window=30d` returns `mttr_hours`, `policy_gate_pass_rate`, `kev_open_count`, `sla_overdue_count`, and daily vulnerability burn-down points computed directly in SQL.

## Failure Modes and Recovery {#failure-modes}

| Symptom | Cause | Recovery |
| --- | --- | --- |
| KEV count shows `0` despite known CVEs | Threat intel cache has not been refreshed | Trigger `POST /api/v1/threat-intel/sync` (requires `intel:sync`). |
| Gate returns `FAIL` on a verified false positive | Finding still `open` | Have a human AppSec or Owner review and apply `false_positive` with mandatory reason via `PATCH /api/v1/findings/{id}/triage`. |
| Unexpected SLA breach count | Service exposure misclassified as `internet_facing` | Update the service tier via `PATCH /api/v1/services/{id}`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Every triage mutation writes an immutable `audit_logs` record capturing `actor_type`, `actor_id`, `reason`, and optional `expires_at` for temporary risk acceptances.
- Related guides: [CI/CD Policy Gate](/docs/ci-policy-gate), [RBAC & Audit Evidence](/docs/rbac-audit-evidence), and [Performance & Quotas](/docs/performance).
- Source verification: `backend/app/routes/findings.py` and `backend/app/routes/metrics.py`.
