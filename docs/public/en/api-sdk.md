---
title: REST API v1 & SDK Contract
shortTitle: API & SDK
summary: Stable /api/v1/* contract with authentication modes, permissions, request/response schemas, error codes, and curl/SDK examples.
status: implemented
owner: API & Platform Engineering
audience: Backend developers, automation engineers, integrators
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

`/api/v1` is the canonical interface for the web UI, CI pipelines, MCP server, and custom automation. Additive response fields are backward compatible; breaking changes require a new major path prefix.

> [!NOTE]
> Pagination is offset-based (`page`, `page_size`) for findings and scan runs. Error responses currently use FastAPI's `{"detail": ...}` structure (string or validation list); a unified error envelope is tracked as a future Wave 4 enhancement.

## Prerequisites {#prerequisites}

- An authenticated session cookie (browser) OR a scoped Bearer token (`Authorization: Bearer dsh_mcp_...` or service-account token).
- Base API URL (`{{ORIGIN}}` or `http://127.0.0.1:8000`).

## Core Endpoint Reference and Schemas {#endpoint-contract}

| Method | Path | Required Permission | Purpose |
| --- | --- | --- | --- |
| `GET` | `/api/v1/status` | Public | Control plane version, uptime, maintenance mode, DB status |
| `POST` | `/api/v1/ingest/sarif` | `scans:trigger` | Ingest SARIF 2.1.0 using `service_name` and evaluate Policy Gates |
| `GET` | `/api/v1/findings` | `findings:read` | Query prioritized RBVM findings (`status`, `kev_only`, `sla_overdue`, `page`, `page_size`) |
| `PATCH` | `/api/v1/findings/{finding_id}/triage` | `findings:triage_fix` or `findings:triage_risk` | Update triage status with mandatory reason and audit log |
| `GET` | `/api/v1/sbom/search` | `sbom:read` | Search packages, PURLs, and CVEs across workspace SBOMs |
| `GET` | `/api/v1/evidence/export` | `evidence:export` | Export SHA-256 verified Markdown or PDF evidence report |

### Request and Response Schema (`PATCH /api/v1/findings/{finding_id}/triage`)

```json title="Request schema (triage mutation)"
{
  "status": "in_progress",
  "triage_reason": "Upgrading vulnerable library in PR #412",
  "expires_at": null
}
```

```json title="Response schema (200 OK)"
{
  "id": "finding-uuid",
  "status": "in_progress",
  "triage_reason": "Upgrading vulnerable library in PR #412",
  "updated_at": "2026-12-08T12:00:00Z"
}
```

### Curl and SDK Examples

```bash title="Authenticated curl example (list open KEV findings)"
curl -fsS "{{ORIGIN}}/api/v1/findings?status=open&kev_only=true&page=1&page_size=25" \
  -H "Authorization: Bearer $DEVSECOPS_HUB_TOKEN" \
  -H "Accept: application/json"
```

```python title="Python SDK client example"
from sdk.python.devsecops_hub import Client

client = Client("http://127.0.0.1:8000")
print(client.status())
```

## Expected Output {#expected-output}

Successful queries return HTTP `200` (or `201`/`202` for creation and async jobs) along with `X-Request-ID`, `Server-Timing`, and `traceparent` headers.

## Error Codes and Recovery {#failure-modes}

| Status Code | Meaning | Recovery |
| --- | --- | --- |
| `401 Unauthorized` | Missing, expired, or revoked credentials / invalid HMAC signature | Refresh session or rotate token; check clock skew (`+/- 300s`). |
| `403 Forbidden` | Missing permission, SoD violation, or `X-Step-Up-Required: true` | Verify role/scope permissions or complete MFA step-up. |
| `404 Not Found` | Resource missing or belongs to another workspace (anti-BOLA) | Confirm resource UUID and active workspace context. |
| `409 Conflict` | Duplicate `X-DSH-Delivery-Id` or active legal hold blocking deletion | Generate a new delivery UUID or release the legal hold. |
| `422 Unprocessable Entity` | Schema validation failed (`extra="forbid"` rejects unknown fields) | Fix payload keys against the documented schema. |
| `429 Too Many Requests` | Per-tenant (`1200/60s`) or per-token (`300/60s`) rate limit hit | Wait `Retry-After` seconds before retrying. |
| `503 Service Unavailable` | `MAINTENANCE_MODE=true` or worker backpressure (`>256` in-flight) | Retry with exponential backoff after `Retry-After`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Only `/api/v1/ingest/sarif` is idempotent via `(connector, external_run_id, commit, scanner)` and `X-DSH-Delivery-Id`; do not blindly retry non-idempotent mutations.
- All Pydantic input models reject unknown fields (`extra="forbid"`) to prevent mass assignment.
- Related guides: [CI/CD Policy Gate](/docs/ci-policy-gate), [Connect Coding Agent](/docs/connect-coding-agent), and [Performance & Quotas](/docs/performance).
- Source verification: `docs/api/versioning.md` and `backend/app/main.py`.
