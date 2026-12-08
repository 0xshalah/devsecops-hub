---
title: Identity, TOTP MFA, SCIM 2.0 & Break-Glass
shortTitle: Identity, MFA & SCIM
summary: RFC 6238 TOTP MFA with step-up auth, SCIM 2.0 user/group provisioning, SSO enforcement, service accounts, and break-glass access.
status: implemented
owner: Identity & Access Security Team
audience: Identity administrators, workspace Owners, security auditors
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

DevSecOps Hub provides enterprise identity controls on top of workspace authentication: RFC 6238 TOTP multi-factor authentication with one-time recovery codes and step-up verification, SCIM 2.0 user/group provisioning with immediate session revocation on deprovision, workspace SSO enforcement, rotatable service accounts, and dual-control break-glass elevation.

## Prerequisites {#prerequisites}

- Workspace `Owner` permissions for managing SCIM tokens, SSO enforcement, service accounts, and break-glass approvals.
- An authenticator app supporting 6-digit 30-second RFC 6238 TOTP codes for MFA enrollment.
- A workspace IdP (or SCIM 2.0 client) capable of sending Bearer-authenticated requests to `/api/v1/scim/v2/*`.

## Endpoints and Operational Workflows {#identity-endpoints}

| Capability | Method & Path | Permission | Behavior |
| --- | --- | --- | --- |
| MFA status & enroll | `GET /api/v1/auth/mfa/status`, `POST /api/v1/auth/mfa/enroll` | `profile:self` | Generates AES-256-GCM encrypted TOTP seed and hashed single-use recovery codes |
| MFA verify & step-up | `POST /api/v1/auth/mfa/verify`, `POST /api/v1/auth/mfa/step-up` | `profile:self` | Enables MFA (anti-replay `last_used_step`) and mints short-lived step-up JWT |
| SCIM 2.0 users & groups | `GET/POST/PATCH/DELETE /api/v1/scim/v2/Users` & `/Groups` | SCIM Bearer token | Provisions/updates workspace users and revokes active sessions on `DELETE` |
| Service accounts | `POST /api/v1/service-accounts`, `POST /api/v1/service-accounts/{id}/rotate` | `members:write` | Scoped, expiring, rotatable non-human credentials |
| Break-glass access | `POST /api/v1/break-glass/request`, `/activate`, `/{id}/revoke` | Dual-control approval | Time-boxed owner elevation recorded in `audit_logs` |

```bash title="Enroll TOTP MFA and request a step-up token for sensitive Owner actions"
curl -fsS -X POST -b cookies.txt "{{ORIGIN}}/api/v1/auth/mfa/enroll"

curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/auth/mfa/step-up" \
  -d '{"code":"123456"}'
```

```bash title="Provision a user via SCIM 2.0"
curl -fsS -X POST "{{ORIGIN}}/api/v1/scim/v2/Users" \
  -H "Authorization: Bearer $SCIM_BEARER_TOKEN" \
  -H "Content-Type: application/scim+json" \
  -d '{"userName":"engineer@example.com","active":true,"name":{"formatted":"Security Engineer"}}'
```

## Expected Output {#expected-output}

- When MFA is enabled, `POST /api/v1/auth/login` returns an MFA challenge without setting session cookies until `POST /api/v1/auth/mfa/login-verify` succeeds.
- Sensitive mutations (`POST /api/v1/records/bulk-purge`, `PATCH /api/v1/members/{id}`, `POST /api/v1/workspaces/{id}/transfer-owner`) require a fresh step-up token when the caller has MFA enabled, returning `403` with `X-Step-Up-Required: true` otherwise.
- `DELETE /api/v1/scim/v2/Users/{id}` deprovisions the user and revokes active sessions immediately.

## Failure Modes and Recovery {#failure-modes}

| Symptom | Cause | Recovery |
| --- | --- | --- |
| `403` with `X-Step-Up-Required: true` | Missing or expired step-up token on sensitive mutation | Call `POST /api/v1/auth/mfa/step-up` with a fresh TOTP code and retry. |
| TOTP code rejected even though digits match | Same 30-second code replayed (`last_used_step` anti-replay) or clock drift | Wait for the next 30-second window or use one single-use recovery code. |
| Local password login returns `403` | Workspace SSO enforcement is enabled | Sign in via the configured SSO provider; password login is intentionally blocked. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- TOTP secrets are encrypted at rest with AES-256-GCM; recovery codes and SCIM tokens are stored as SHA-256 hashes only.
- Device/session inventory and revoke-all endpoints live under `/api/v1/profile/sessions` and `POST /api/v1/auth/logout-all`.
- Related guides: [RBAC & Audit Evidence](/docs/rbac-audit-evidence), [Data Governance](/docs/data-governance), and [Security Assurance](/docs/security-assurance).
- Source verification: `backend/app/routes/mfa.py`, `backend/app/routes/scim.py`, and `backend/app/routes/service_accounts.py`.
