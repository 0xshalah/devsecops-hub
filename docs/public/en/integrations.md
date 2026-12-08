---
title: CI Connectors, Webhooks, DLQ & Secret Rotation
shortTitle: Integrations
summary: Unified Jenkins, GitHub Actions, and GitLab CI adapters, webhook delivery DLQ replay, secret rotation grace periods, and health SLOs.
status: implemented
owner: Integrations Engineering Team
audience: DevOps engineers, AppSec engineers, platform operators
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

DevSecOps Hub connects to CI/CD systems through a unified provider adapter registry (`backend/app/connectors/registry.py`, contract `v1`) supporting **Jenkins**, **GitHub Actions**, and **GitLab CI**, backed by encrypted credential rotation, outbound webhook delivery retries with a Dead-Letter Queue (DLQ), and connector health SLO tracking.

> [!NOTE]
> Live GitHub App OAuth and GitLab Cloud OAuth flows are not provisioned in this local environment; provider trigger, sync, webhook verification, and error-mapping contracts are verified against local stub servers (`tests/test_provider_adapters.py`).

## Prerequisites {#prerequisites}

- `connectors:write` and `connectors:operate` permissions (`Owner` or `AppSec`).
- Outbound CI endpoints must use HTTPS by default (private/metadata IPs are blocked by SSRF policy).

## Connector, Webhook, and Rotation Endpoints {#integration-endpoints}

| Capability | Method & Path | Purpose |
| --- | --- | --- |
| Manage connectors | `GET/POST /api/v1/connectors`, `POST /api/v1/connectors/{id}/test` | Register, test, sync, and trigger CI connectors |
| Connector health SLO | `GET /api/v1/connectors/health-slo` | View probe success rate, latency, and degraded status |
| Rotate connector secret | `POST /api/v1/connectors/{id}/rotate-secret` | Dual-secret grace period rotation without pipeline downtime |
| Revoke previous secret | `POST /api/v1/connectors/{id}/revoke-previous-secret` | Immediately invalidate prior secret after cutover |
| Inbound CI webhooks | `POST /api/v1/webhooks/github`, `POST /api/v1/webhooks/gitlab` | Constant-time signature/token verification + `409` replay dedup |
| Outbound webhook DLQ | `GET /api/v1/webhooks/deliveries`, `POST /api/v1/webhooks/deliveries/{id}/replay` | Inspect failed deliveries, process retries, and replay DLQ items |

```bash title="Rotate a connector secret with grace window and inspect webhook DLQ"
curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/connectors/<CONNECTOR_ID>/rotate-secret" \
  -d '{"new_secret":"replace_from_secret_manager","grace_hours":24}'

curl -fsS -b cookies.txt "{{ORIGIN}}/api/v1/webhooks/deliveries?status=dead_letter"
curl -fsS -X POST -b cookies.txt "{{ORIGIN}}/api/v1/webhooks/deliveries/<DELIVERY_ID>/replay"
```

## Expected Output {#expected-output}

- During the rotation grace window, both the newly active AES-256-GCM secret and the previous secret verify inbound requests until `grace_hours` expires or `revoke-previous-secret` is invoked.
- Failed outbound webhook deliveries retry with exponential backoff before landing in `dead_letter`, where operators can replay them after fixing the receiver.

## Failure Modes and Recovery {#failure-modes}

| Failure | Cause | Recovery |
| --- | --- | --- |
| Connector status `auth_error` | Expired Jenkins API token or GitLab PAT | Rotate credentials via `rotate-secret`, test via `POST /api/v1/connectors/{id}/test`, and revoke old secret. |
| Outbound request blocked with SSRF error | Target resolves to loopback/RFC1918/metadata IP or redirects (`3xx`) | Use a public/allowlisted HTTPS endpoint; `safe_request` blocks redirects and metadata IPs by design. |
| `409 Conflict` on `/api/v1/webhooks/gitlab` | Duplicate delivery ID replayed | Normal anti-replay defense; no action needed unless sender is stuck retrying the same ID. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- Connector secrets are encrypted with AES-256-GCM bound to `(workspace_id, connector_id)` AAD and are never returned in API responses or logs.
- Every secret rotation, revocation, and DLQ replay writes an immutable `audit_logs` event.
- Related guides: [CI/CD Policy Gate](/docs/ci-policy-gate), [Observability](/docs/observability), and [Security Assurance](/docs/security-assurance).
- Source verification: `backend/app/routes/connector_ops.py`, `backend/app/routes/webhook_deliveries.py`, and `backend/app/routes/webhooks.py`.
