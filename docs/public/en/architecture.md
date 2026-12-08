---
title: Architecture and Trust Boundaries
shortTitle: Architecture
summary: System architecture, five canonical domain entities, trust boundaries, multi-tenant isolation, and CI/CD control plane flow.
status: implemented
owner: Platform Architecture Team
audience: Security architects, platform engineers, auditors, backend developers
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

This document explains how DevSecOps Hub separates untrusted CI runners, coding agents, browser clients, and storage from the core PostgreSQL database. Security architects and platform operators use it to review trust boundaries before deploying or auditing the platform.

DevSecOps Hub models all posture and enforcement around five canonical domain entities across PostgreSQL, FastAPI, TypeScript, and MCP:

| Canonical Entity | Primary Table | Responsibility |
| --- | --- | --- |
| `Service` | `services` | Tracked repository or microservice with exposure tier (`internet_facing`, `internal_prod`, `staging_dev`) |
| `ScanRun` | `scan_runs` | Immutable CI execution record linked to `git_sha`, scanner, raw SARIF archive key, and gate verdict |
| `Finding` | `findings` | Deduplicated vulnerability keyed by `sha256(rule_id \| file_path \| start_line \| service_id)` |
| `RiskScore` | `risk_scores` | Normalized 0-100 RBVM breakdown combining CVSS, FIRST EPSS, CISA KEV, and service exposure |
| `PolicyGate` | `policy_gates` | Workspace rule evaluated fail-closed on every scan run (`PASS`, `WARN`, or `FAIL`) |

## Prerequisites {#prerequisites}

- Familiarity with PostgreSQL 16, FastAPI (`backend/app`), Next.js 16 (`frontend/src`), and Docker Compose.
- Read-only access to the repository root if you want to inspect `compose.staging.yml`, `Jenkinsfile`, and `docs/security/threat-model.md`.

## System Topology and Request Flow {#topology}

All untrusted callers terminate at the FastAPI API boundary (`backend/app/main.py`). Neither the frontend nor the MCP server accesses PostgreSQL directly.

```text title="Control plane trust boundaries"
Browser (/dashboard, /docs) ---> Next.js 16 (:3000) --[/api/backend/*]--> FastAPI (:8000) ---> PostgreSQL 16
CI Runners (Jenkins/GHA/GL) ----[Bearer + HMAC-SHA256]-----------------> FastAPI (:8000) ---> Object Storage (SARIF/SBOM)
AI Coding Agents (MCP) ---------[Bearer dsh_mcp_*]---> MCP Server (:8001) ---> FastAPI (:8000)
```

Verify the running service boundaries locally or against staging:

```bash title="Inspect running staging topology and health"
docker compose -f compose.staging.yml ps
curl -fsS http://127.0.0.1:8010/api/v1/status
```

## Expected Output {#expected-output}

All four staging services (`postgres`, `migrate` exited `0`, `backend`, `frontend`) report healthy status and `/api/v1/status` returns `database: "ok"`.

```text title="Expected staging service states"
backend    Up (healthy)   127.0.0.1:8010->8000/tcp
frontend   Up (healthy)   127.0.0.1:3010->3000/tcp
postgres   Up (healthy)
```

## Failure Modes and Recovery {#failure-modes}

| Failure Mode | Impact | Recovery |
| --- | --- | --- |
| Next.js proxy cannot reach `BACKEND_INTERNAL_URL` | Dashboard API calls return `502` | Verify backend container health (`GET /api/v1/health/ready`) and `BACKEND_INTERNAL_URL` env var. |
| PostgreSQL connection pool exhausted | Latency spikes and `500`/`503` responses | Check `db_pool_connections` on `/metrics` and follow [Performance Runbook](/docs/runbooks-performance). |
| External CI connector unreachable or SSRF blocked | Connector probe marks `degraded` | Inspect `/api/v1/connectors/health-slo`; private/metadata IPs are intentionally blocked by `backend/app/core/ssrf.py`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- **Anti-BOLA**: Every domain table (except explicitly allowlisted global caches such as `threat_intel_cache`) includes `workspace_id` and is verified in CI by `backend/tests/test_tenant_isolation.py`.
- **Credential encryption**: Connector secrets, webhook secrets, and TOTP seeds are encrypted with AES-256-GCM bound to `(workspace_id, connector_id)` AAD.
- **SSRF protection**: Outbound HTTP calls use `safe_request` with DNS pinning, metadata IP blocking, and `follow_redirects=False`.
- Related guides: [Security Assurance](/docs/security-assurance), [Capstone Pipeline](/docs/capstone-pipeline), and [Release & Deploy](/docs/release-deploy).
- Evidence references: `docs/capstone/architecture.md` and `docs/security/threat-model.md`.
