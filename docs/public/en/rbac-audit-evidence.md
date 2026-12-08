---
title: RBAC, Custom Roles/ABAC & Audit Evidence
shortTitle: RBAC & Audit Evidence
summary: Enforce base roles, custom roles with ABAC conditions, owner-only ceiling, Segregation of Duties, and SHA-256 evidence exports.
status: implemented
owner: Security Governance Team
audience: Workspace Owners, AppSec leads, compliance auditors
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

DevSecOps Hub enforces deny-by-default authorization across multi-tenant workspaces using four built-in base roles plus workspace-scoped **custom roles and ABAC conditions** (`backend/app/core/rbac.py`, `backend/app/routes/roles.py`). Auditors and Owners also export tamper-evident SHA-256 Markdown or PDF compliance packages.

## Prerequisites {#prerequisites}

- Workspace `Owner` role to create/edit custom roles (`POST /api/v1/roles`) or modify member roles (`PATCH /api/v1/members/{member_id}`).
- Step-up MFA header when mutating memberships or purging records if MFA is enabled on your account (see [Identity, MFA & SCIM](/docs/identity-mfa-scim)).
- `evidence:export` permission (`Owner`, `AppSec`, `Auditor`, or an authorized custom role) for generating compliance bundles.

## Base Roles, Custom Roles, and ABAC Ceiling {#rbac-matrix}

Built-in base roles cover common operating models:

| Base Role | Findings & Triage | Risk Acceptance / False Positive | Connectors, Policy & MCP Tokens | Audit & Evidence Export |
| --- | --- | --- | --- | --- |
| `Owner` | Full read/write | Approve and revoke | Full workspace administration and security settings | Read logs and export MD/PDF |
| `AppSec` | Full read/write | Approve and revoke | Manage connectors, policies, and MCP tokens | Read logs and export MD/PDF |
| `Developer` | Read and propose `in_progress`/`resolved` | Blocked (Segregation of Duties) | Read-only visibility | No audit admin export |
| `Auditor` | Read-only | Blocked (read-only) | Read-only | Full audit log read and MD/PDF export |

### Custom Roles and ABAC Conditions

Workspace Owners can define custom roles (`custom:<slug>`) with explicit permission grants and attribute-based conditions (`conditions_json`, such as restricting access by service exposure tier). Three permissions remain strictly restricted to `Owner` (`OWNER_ONLY_PERMISSIONS` ceiling) and can never be granted to a custom role:

- `settings:write_security`
- `members:write`
- `records:purge`

```bash title="Create a workspace custom role and export a SHA-256 evidence bundle"
curl -fsS -X POST "{{ORIGIN}}/api/v1/roles" \
  -H "Content-Type: application/json" \
  -b cookies.txt \
  -d '{"slug":"triage-lead","name":"Triage Lead","permissions":["findings:read","findings:triage_fix","scans:read"]}'

curl -fsS -b cookies.txt \
  "{{ORIGIN}}/api/v1/evidence/export?format=markdown&window=30d" \
  -o evidence-30d.md
```

## SHA-256 Verified Evidence Bundles {#evidence-export}

Authorized users can generate synchronous or asynchronous (`POST /api/v1/evidence/export/async`) evidence bundles from `/dashboard/evidence` or via scheduled jobs (`/api/v1/evidence/schedules`). Every export includes executive KPIs, active KEV posture, policy gate verdicts, risk-acceptance justifications, SBOM/attestation summaries, PII redaction, and a deterministic SHA-256 integrity digest.

## Expected Output {#expected-output}

- `POST /api/v1/roles` returns HTTP `201` with the created role and writes `custom_role.created` to `audit_logs`.
- Attempting to include `members:write`, `settings:write_security`, or `records:purge` in a custom role returns HTTP `403`.
- Deleting a custom role currently assigned to members returns HTTP `409 Conflict`.

## Failure Modes and Recovery {#failure-modes}

| HTTP Code | Cause | Recovery |
| --- | --- | --- |
| `403` with `X-Step-Up-Required: true` | MFA-enrolled Owner changing membership without fresh step-up token | Complete `POST /api/v1/auth/mfa/step-up` and retry with the step-up header. |
| `403 Forbidden` on `risk_accepted` | Developer or MCP agent tried to waive risk (Segregation of Duties) | Escalate waiver approval to a human AppSec or Owner. |
| `409 Conflict` deleting custom role | Active workspace members still hold `custom:<slug>` | Reassign affected members via `PATCH /api/v1/members/{member_id}` first. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- `audit_logs` is append-only, excluded from soft-delete Trash, and retained for at least 365 days.
- Outbound evidence exports automatically redact detected emails, tokens, and PII patterns.
- Related guides: [Identity, MFA & SCIM](/docs/identity-mfa-scim), [Data Governance](/docs/data-governance), and [Security Assurance](/docs/security-assurance).
- Source verification: `backend/app/core/rbac.py`, `backend/app/routes/roles.py`, and `backend/app/routes/evidence.py`.
