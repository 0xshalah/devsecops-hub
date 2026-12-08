---
title: Introduction
shortTitle: Introduction
summary: Fail-closed security control plane unifying SARIF 2.1.0, EPSS/KEV risk scoring, CycloneDX/SPDX SBOMs, RBAC/ABAC, and scoped MCP tooling.
status: implemented
owner: Platform Security Team
audience: AppSec engineers, platform operators, developers, compliance auditors, AI coding agents
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

DevSecOps Hub is a fail-closed security control plane for engineering and AppSec teams. Instead of flooding developers with raw scanner output, it ingests standardized CI security artifacts, enriches vulnerabilities with exploitability data (FIRST EPSS and CISA KEV), evaluates release policy gates, and records every decision in an append-only audit log.

Every state mutation, triage update, risk waiver, and MCP agent call passes through the authenticated REST API (`/api/v1/*`) with strict `workspace_id` isolation.

- **REST API contract**: `/api/v1/*` for SARIF/SBOM/attestation ingestion, risk-based triage, SBOM search, policy gates, governance, and SHA-256 verified evidence exports.
- **Artifact standards**: SARIF 2.1.0, CycloneDX 1.4-1.7, SPDX 2.x, SLSA v1.0 provenance, and Sigstore Cosign v3 attestation records.
- **Agent-native integration**: Thin-wrapper MCP server over Streamable HTTP and stdio with SHA-256 hashed scoped tokens and an operator kill switch (`MCP_ENABLED=false`).
- **Access governance**: Base roles (Owner, AppSec, Developer, Auditor) plus workspace-scoped custom roles and ABAC conditions with an owner-only permission ceiling and Segregation of Duties.

## Prerequisites {#prerequisites}

Before integrating repositories or coding agents, confirm you have:

- A running DevSecOps Hub control plane (`{{ORIGIN}}`) or local stack started via [Quickstart](/docs/quickstart).
- A workspace membership with `AppSec` or `Owner` permissions for managing connectors, policy gates, and tokens, or `Developer` permissions for triage and scan triggers.
- Access to your CI runner (Jenkins, GitHub Actions, or GitLab CI) or a local MCP-compatible coding agent.

## Machine-Readable Endpoints {#machine-readable-endpoints}

AI coding agents and automation scripts can bootstrap integration directly from these public endpoints:

| Endpoint | Purpose | Format |
| --- | --- | --- |
| `{{ORIGIN}}/llms.txt` | Structured documentation index for LLM agents | `text/plain` (Markdown) |
| `{{ORIGIN}}/skill.md` | Executable setup playbook for MCP and CI gates | `text/markdown` |
| `{{ORIGIN}}/docs` | Interactive bilingual human and agent documentation | HTML + Copy Markdown |
| `{{ORIGIN}}/status` | Public service health and component status page | HTML |

Verify the control plane health endpoint from any terminal before running ingestion commands:

```bash title="Check control plane health and status"
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -fsS http://127.0.0.1:8000/api/v1/status
```

## Expected Output {#expected-output}

Both endpoints return HTTP `200` with JSON confirming database readiness and uptime:

```json title="Healthy status response"
{
  "status": "ok",
  "maintenance_mode": false,
  "components": {
    "database": "ok"
  }
}
```

## Failure Modes and Recovery {#failure-modes}

| Symptom | Likely Cause | Recovery Action |
| --- | --- | --- |
| `503 Service Unavailable` with `Retry-After: 60` | `MAINTENANCE_MODE=true` or in-flight backpressure | Check [Observability Runbook](/docs/runbooks-observability) and wait for maintenance window completion. |
| `401 Unauthorized` on API calls | Expired session cookie or revoked `dsh_mcp_` token | Re-authenticate via `/login` or mint a fresh token in `/dashboard/mcp-tokens`. |
| `404 Not Found` on a known resource ID | Resource belongs to another workspace (anti-BOLA) | Switch active workspace via `POST /api/v1/auth/switch-workspace` or verify token workspace binding. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- All tenant resources are strictly isolated by `workspace_id`; cross-tenant lookups return `404` instead of `403` to avoid confirming record existence.
- Public `/docs` never expose internal credentials, private hostnames, or customer data.
- Next steps: read [Architecture](/docs/architecture), [Quickstart](/docs/quickstart), [Connect Coding Agent](/docs/connect-coding-agent), and [RBAC & Audit Evidence](/docs/rbac-audit-evidence).
- Source verification: `docs/capstone/architecture.md` and `docs/security/asvs-5-mapping.md`.
