---
title: AI & MCP Governance and Kill Switch
shortTitle: AI & MCP Governance
summary: Enforce thin-wrapper MCP architecture, scoped Bearer tokens, Segregation of Duties guardrails, and instant MCP kill switch.
status: implemented
owner: AI Security Governance Team
audience: AppSec leads, workspace Owners, platform security teams
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

AI coding agents accelerate remediation when they can query prioritized findings and SBOM exposure directly, but unconstrained agent access creates unacceptable governance risk. DevSecOps Hub enforces strict least privilege, Segregation of Duties, per-token rate limits, and a global kill switch for all MCP traffic.

## Prerequisites {#prerequisites}

- Workspace `Owner` or `AppSec` role to issue or bulk-revoke MCP tokens in `/dashboard/mcp-tokens`.
- Backend environment configuration access (`MCP_ENABLED`) for emergency kill-switch operation.

## Governance Controls and Scope Matrix {#mcp-governance-controls}

Every `dsh_mcp_...` token is hashed with SHA-256 at rest, bound to a single `workspace_id`, capped to explicit scopes, and subject to `TOKEN_RATE_LIMIT_REQUESTS` (`300` req / `60s`).

| MCP Scope | Granted Backend Permissions | Allowed Actions | Strictly Forbidden |
| --- | --- | --- | --- |
| `mcp:read` | `metrics:read`, `findings:read`, `scans:read`, `sbom:read`, `policies:read` | Query KPIs, findings, SBOMs, scan runs | Any write or state mutation |
| `mcp:trigger` | `scans:trigger` | Trigger scan-only runs (`DEPLOY=false`) | Production deploys or connector edits |
| `mcp:triage_propose` | `findings:triage_fix` | Propose `in_progress` or `resolved` with reason | `risk_accepted` and `false_positive` waivers |

### Emergency MCP Kill Switch and Bulk Token Revocation

To halt all MCP agent traffic immediately across the control plane, set `MCP_ENABLED=false` on the backend (`backend/app/core/auth.py` checks `settings.mcp_enabled` before resolving any `dsh_mcp_` Bearer token):

```bash title="Activate global MCP kill switch or bulk-revoke workspace tokens"
# Global emergency kill switch (backend env + restart):
MCP_ENABLED=false

# Workspace-scoped bulk revocation via API:
curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/mcp-tokens/bulk-revoke" \
  -d '{"token_ids":["<TOKEN_ID_1>","<TOKEN_ID_2>"]}'
```

## Expected Output {#expected-output}

- When `MCP_ENABLED=false`, every `dsh_mcp_` request fails immediately with HTTP `401`/`403` while human browser sessions and CI health probes remain unaffected.
- When an agent calls `propose_finding_triage` with `status="risk_accepted"` or `"false_positive"`, both `mcp/server.py` and the FastAPI RBAC layer reject it.

## Failure Modes and Recovery {#failure-modes}

| Scenario | Observed Behavior | Operator Recovery |
| --- | --- | --- |
| Compromised developer workstation with `DEVSECOPS_HUB_TOKEN` | Unexpected MCP tool calls in `/dashboard/audit-logs` (`actor_type="mcp"`) | Revoke the token immediately via `DELETE /api/v1/mcp-tokens/{token_id}` or `bulk-revoke`. |
| Runaway agent loop saturating API | Token receives HTTP `429` (`rate_limit_rejections_total{scope="token"}`) | Other workspaces remain unaffected; revoke or pause the offending token. |
| Kill switch left enabled after drill | All MCP agents report auth errors | Restore `MCP_ENABLED=true`, restart backend, and verify with `get_overview_kpi`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- `mcp/server.py` never opens a PostgreSQL socket; zero control-plane bypass is enforced by architecture.
- Every MCP token creation, revocation, and tool mutation is logged to immutable `audit_logs` with `actor_type="mcp"`.
- Related guides: [Connect Coding Agent](/docs/connect-coding-agent), [RBAC & Audit Evidence](/docs/rbac-audit-evidence), and [Security Assurance](/docs/security-assurance).
- Source verification: `mcp/server.py`, `backend/app/core/auth.py`, and `backend/app/core/rbac.py`.
