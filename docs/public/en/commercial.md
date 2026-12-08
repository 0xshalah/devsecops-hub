---
title: Commercial Tiers, Capacity & Billing Boundary
shortTitle: Commercial & Sizing
summary: Workspace plan tiers, 100k-finding infrastructure sizing and cost model, and transparent billing integration boundaries.
status: partial
owner: Platform Product & Operations
audience: Engineering leaders, procurement, workspace Owners
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

This page documents the workspace plan tiers, quota controls, and measured infrastructure sizing model for running DevSecOps Hub in small, standard, or enterprise deployments, alongside an honest statement of what billing automation is not yet enabled.

> [!WARNING]
> **Status transparency (`partial`)**: Workspace plan tiers (`free`, `team`, `enterprise`), quota enforcement (`services_limit`, `findings_limit`, `retention_days`), and live usage meters (`/api/v1/platform/usage`) are **implemented**. Automated external payment checkout, invoicing, and self-service card billing (Stripe/Razorpay webhooks) are **not implemented** in this release (Wave 4 scope).

## Prerequisites {#prerequisites}

- Workspace `Owner` role to view or adjust plan entitlements via `/api/v1/platform/entitlements`.
- Access to infrastructure metrics (`docs/runbooks/performance.md`) for capacity planning.

## Sizing Tiers and Estimated Infrastructure Cost {#sizing-tiers}

Derived from the 100-service / 100,000-finding PostgreSQL benchmark (`findings` p95 `147 ms`, `services` p95 `129 ms`, `overview` p95 `483 ms`):

| Tier | Services | Findings | API Replicas | Worker Replicas | PostgreSQL Sizing | Est. Monthly Infra |
| --- | --- | --- | --- | --- | --- | --- |
| Small (`free`) | `10` | `10,000` | `1` (1 vCPU / 1 GB) | `1` (0.5 vCPU / 512 MB) | 1 vCPU / 2 GB RAM / 20 GB SSD | `$35` |
| Standard (`team`) | `100` | `100,000` | `2` (2 vCPU / 2 GB) | `1` (1 vCPU / 1 GB) | 2 vCPU / 4 GB RAM / 50 GB SSD | `$115` |
| Enterprise | `1,000` | `1,000,000` | `4` (2 vCPU / 4 GB) | `2` (1 vCPU / 2 GB) | 4 vCPU / 16 GB RAM / 250 GB SSD | `$420` |

### Inspect or Update Workspace Plan Limits

```bash title="Query current workspace plan and adjust entitlements as Owner"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/platform/entitlements"

curl -fsS -X PATCH -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/entitlements" \
  -d '{"plan":"team","services_limit":100,"findings_limit":100000,"retention_days":90}'
```

## Expected Output {#expected-output}

`PATCH /api/v1/platform/entitlements` returns HTTP `200` with the updated limits, writes an immutable audit log entry, and immediately applies the new caps to `/api/v1/platform/usage` and `/api/v1/ingest/sarif`.

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Recovery |
| --- | --- | --- |
| Non-Owner gets `403` updating entitlements | Requires `settings:write_security` (`Owner` only) | Have a workspace Owner perform the entitlement update. |
| Storage costs grow faster than expected | Large raw SARIF archives retained indefinitely | Lower `raw_sarif_retention_days` (default `90`) and ensure scheduled retention cron runs. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Plan limits isolate resource consumption per `workspace_id`, complementing per-tenant API rate limits (`1200` req / `60s`).
- Related guides: [Platform & Entitlements](/docs/platform-entitlements), [Performance & Quotas](/docs/performance), and [Data Governance](/docs/data-governance).
- Source verification: `backend/app/routes/platform.py` and `docs/runbooks/performance.md`.
