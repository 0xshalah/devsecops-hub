---
title: Connect Your Coding Agent (MCP)
shortTitle: Connect Coding Agent
summary: Attach Claude Code, Cursor, Codex, Windsurf, Cline, or OpenCode using least-privilege SHA-256 hashed MCP tokens.
status: implemented
owner: AI Governance & Developer Experience
audience: Developers, AppSec engineers, AI coding agents
lastVerifiedCommit: 877996c
---

## Purpose and Audience {#purpose}

Attach Claude Code, Cursor, Codex, Windsurf, Cline, or OpenCode to DevSecOps Hub over the Model Context Protocol (MCP). The MCP server (`mcp/server.py`) is a strict thin wrapper over `/api/v1/*`: it never connects to PostgreSQL directly, so RBAC, `workspace_id` isolation, rate limits, and immutable audit logs are always enforced centrally.

## Prerequisites {#prerequisites}

- A workspace member with permission to mint scoped tokens in `/dashboard/mcp-tokens` (Owner or AppSec).
- A scoped Bearer token (`dsh_mcp_...`) stored in your local environment variable `DEVSECOPS_HUB_TOKEN` (never committed to Git).
- For `stdio` transport: Python 3.12 with `mcp` and `httpx` installed.
- Confirm the workspace kill switch (`MCP_ENABLED`) is `true` (default).

## Supported Transports and Clients {#mcp-transports}

Issue a scoped token in **Dashboard -> MCP & API Tokens**, export it as `DEVSECOPS_HUB_TOKEN`, and configure your coding agent with either Streamable HTTP or local `stdio`.

```bash title="Claude Code CLI (Streamable HTTP)"
export DEVSECOPS_HUB_TOKEN="dsh_mcp_replace_with_your_token"
claude mcp add --transport http devsecops-hub {{MCP_URL}} --header "Authorization: Bearer $DEVSECOPS_HUB_TOKEN"
```

```json title="Cursor / Windsurf / Cline / OpenCode (mcp.json - HTTP)"
{
  "mcpServers": {
    "devsecops-hub": {
      "url": "{{MCP_URL}}",
      "headers": {
        "Authorization": "Bearer ${DEVSECOPS_HUB_TOKEN}"
      }
    }
  }
}
```

```json title="Local stdio Transport (mcp.json - stdio)"
{
  "mcpServers": {
    "devsecops-hub": {
      "command": "python3",
      "args": ["mcp/server.py", "--transport", "stdio"],
      "env": {
        "DEVSECOPS_HUB_API_URL": "{{ORIGIN}}",
        "DEVSECOPS_HUB_TOKEN": "${DEVSECOPS_HUB_TOKEN}"
      }
    }
  }
}
```

## 7 MCP Tools and Least-Privilege Scopes {#mcp-tools-catalog}

Every MCP token is bound to one workspace, expires automatically (maximum 365 days), and grants only the selected scopes. `mcp/server.py` exposes 7 tools:

| Tool Name | Required Scope | Control Plane Endpoint | Capability |
| --- | --- | --- | --- |
| `get_overview_kpi` | `mcp:read` | `GET /api/v1/metrics/overview` | Fetch executive RBVM security posture KPIs (MTTR, Policy Gate pass rate, KEV backlog). |
| `list_findings` | `mcp:read` | `GET /api/v1/findings` | List prioritized findings sorted by composite RBVM risk score (filterable by KEV, SLA overdue, status). |
| `get_finding_detail` | `mcp:read` | `GET /api/v1/findings/{finding_id}` | Retrieve full finding context including file location, CVSS/EPSS/KEV breakdown, and remediation hint. |
| `search_sbom_cve` | `mcp:read` | `GET /api/v1/sbom/search` | Search packages, PURLs, or CVE IDs across all tracked microservice SBOMs. |
| `list_scan_runs` | `mcp:read` | `GET /api/v1/scan-runs` | List recent CI/CD security scan runs and fail-closed policy gate verdicts. |
| `trigger_scan_run` | `mcp:trigger` | `POST /api/v1/scan-runs/trigger` | Trigger a scan-only CI security run for a tracked microservice (never triggers deployments). |
| `propose_finding_triage` | `mcp:triage_propose` | `PATCH /api/v1/findings/{finding_id}/triage` | Propose remediation status (`in_progress` or `resolved` only; `risk_accepted` and `false_positive` are blocked). |

## Expected Output {#expected-output}

Verify connectivity from your coding agent by calling `get_overview_kpi(window="30d")` and `list_findings(status="open", kev_only=true)`. A healthy connection returns JSON scoped to the token's workspace without returning cross-tenant data.

## Failure Modes and Recovery {#failure-modes}

| Error | Cause | Recovery |
| --- | --- | --- |
| `HTTP 401` on every tool call | Token expired, revoked, or `MCP_ENABLED=false` kill switch active | Check `/dashboard/mcp-tokens` or contact a workspace Owner to verify `MCP_ENABLED`. |
| `HTTP 403` calling `propose_finding_triage` | Token missing `mcp:triage_propose` or status is `risk_accepted`/`false_positive` | Issue a token with `mcp:triage_propose` for `in_progress`/`resolved` only; escalate waivers to human AppSec. |
| `HTTP 429 Too Many Requests` | Per-token sliding limit (`TOKEN_RATE_LIMIT_REQUESTS=300/60s`) exceeded | Respect `Retry-After` and batch queries using `page_size`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- **Segregation of Duties**: AI agents can inspect posture, search SBOMs, trigger scan-only runs (`DEPLOY=false`), and propose `in_progress` or `resolved`. Agents are strictly blocked from setting `risk_accepted` or `false_positive`.
- **Audit trail**: Every MCP mutation writes `actor_type="mcp"` and the token label to `audit_logs`.
- Related guides: [AI & MCP Governance](/docs/ai-mcp-governance), [API & SDK](/docs/api-sdk), and [RBAC & Audit Evidence](/docs/rbac-audit-evidence).
- Source verification: `mcp/server.py` and `backend/app/routes/mcp_tokens.py`.
