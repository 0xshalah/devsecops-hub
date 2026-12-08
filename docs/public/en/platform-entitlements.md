---
title: Workspaces, Quotas & Platform Entitlements
shortTitle: Platform & Entitlements
summary: Manage multi-tenant workspaces, finding and service quotas, plan entitlements, usage meters, and soft-delete lifecycle.
status: implemented
owner: Platform Core Team
audience: Workspace Owners, platform administrators, capacity operators
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

Every resource in DevSecOps Hub belongs to an isolated workspace (`workspace_id`). Platform administrators and workspace Owners use `/dashboard/platform` and `/dashboard/workspaces` to monitor live usage meters, enforce finding/service quotas, manage retention days, transfer ownership, and configure workspace entitlements.

## Prerequisites {#prerequisites}

- Authenticated workspace session with `settings:read` to inspect entitlements/usage, or `Owner` (`settings:write_security`) to modify plan limits or transfer ownership.
- Step-up MFA verification when transferring ownership (`POST /api/v1/workspaces/{id}/transfer-owner`) if MFA is enabled.

## Workspace and Entitlement Endpoints {#entitlement-endpoints}

| Capability | Method & Path | Permission | Purpose |
| --- | --- | --- | --- |
| Read entitlements | `GET /api/v1/platform/entitlements` | `settings:read` | Inspect plan tier, max services, max findings, retention days |
| Update entitlements | `PATCH /api/v1/platform/entitlements` | `settings:write_security` | Adjust workspace limits and retention policy |
| Usage meters | `GET /api/v1/platform/usage` | `settings:read` | View current services, findings, scan runs, and storage usage vs limits |
| Workspace lifecycle | `GET/POST /api/v1/workspaces`, `POST /api/v1/workspaces/{id}/restore` | Authenticated / Owner | Create, switch, soft-delete (30-day grace), or restore workspaces |
| Transfer ownership | `POST /api/v1/workspaces/{id}/transfer-owner` | `Owner` (+ step-up MFA) | Atomic ownership transfer with audit record |

```bash title="Check workspace entitlements and live quota usage"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/platform/entitlements"
curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/platform/usage"
```

## Expected Output {#expected-output}

`/api/v1/platform/usage` returns live counts alongside configured caps, and `/api/v1/ingest/sarif` enforces `enforce_finding_quota(db, ctx.workspace_id)` before accepting new findings.

```json title="Example usage meter response"
{
  "plan": "team",
  "services_used": 12,
  "services_limit": 100,
  "findings_used": 438,
  "findings_limit": 100000
}
```

## Failure Modes and Recovery {#failure-modes}

| HTTP Code | Cause | Recovery |
| --- | --- | --- |
| `402` or `429` on SARIF ingest | Workspace exceeded `findings_limit` entitlement | Archive/resolve stale findings or raise workspace entitlements via `PATCH /api/v1/platform/entitlements`. |
| `409 Conflict` deleting workspace | Active legal hold exists on the workspace | Release the legal hold in `/dashboard/platform` before deleting. |
| `403` on ownership transfer | Caller is not current `Owner` or missed MFA step-up | Verify current Owner role and complete `POST /api/v1/auth/mfa/step-up`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Soft-deleted workspaces remain recoverable for 30 days via `POST /api/v1/workspaces/{id}/restore` unless purged after grace expiration.
- Cross-workspace switching validates membership server-side (`POST /api/v1/auth/switch-workspace`).
- Related guides: [Data Governance](/docs/data-governance), [Commercial & Sizing](/docs/commercial), and [RBAC & Audit Evidence](/docs/rbac-audit-evidence).
- Source verification: `backend/app/routes/platform.py` and `backend/app/routes/workspaces.py`.
