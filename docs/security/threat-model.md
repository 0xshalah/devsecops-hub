# Threat model: the five paths that carry risk

This is a working threat model, not a certification. Every row names the control and the test or
file that proves it.

| Flow | Threat | Control | Evidence |
|---|---|---|---|
| Browser session | Stolen cookie or XSS reads a token | HttpOnly cookies, same-site policy, CSP, no token in `localStorage` | `backend/app/core/auth.py`, frontend middleware, `tests/test_security_asvs.py` |
| API authorization | BOLA/BFLA: object or function access across roles/tenants | `require_permission`, workspace-scoped queries, 404 on cross-tenant lookups | `backend/tests/test_rbac_matrix.py`, `test_tenant_isolation.py` |
| SARIF ingest | Oversized or forged payload; replay | Size cap, HMAC signature, timestamp window, delivery dedup | `backend/tests/test_ingest_and_workspace_contracts.py`, `test_security_asvs.py` |
| Connector egress | SSRF to metadata or internal services | URL validation, private-host allowlist, timeouts, no redirects | `backend/app/core/ssrf.py`, `test_connector_security.py` |
| MCP / agent | Token scope escape, destructive action, data exfiltration | Deny-by-default scopes, approval gate, kill switch, audit | `backend/app/core/rbac.py`, `MCP_ENABLED`, `test_platform_controls.py` |
| Storage | Object overwrite or cross-tenant key access | Server-side service key, workspace-prefixed keys, checksummed backup | `backend/app/services/storage_service.py`, `scripts/backup_storage.py` |
| Automation / purge | Irreversible action without dual control | Owner-only purge, legal hold, approval request, audit log | `backend/tests/test_automation.py`, `test_platform_controls.py` |

## Trust boundaries

1. Browser to Next.js: session cookie only; the browser never receives InsForge service keys.
2. Next.js to FastAPI: same internal network; `X-Request-Id` and `Server-Timing` are observability,
   not authorization.
3. FastAPI to Postgres: one role; tenant isolation is enforced in queries, not by database RLS.
4. FastAPI to InsForge Storage: service key; connector credentials are encrypted at rest.
5. FastAPI to Jenkins: per-connector token; egress is allowlisted.

## Known residual risks

- No MFA or step-up authentication yet.
- No SCIM; deprovisioning is removal from the workspace membership table, not an IdP push.
- Object storage backup has not been exercised against a live bucket.
- No external pen test or DAST in this environment.
- Database RLS is not used; a query that forgets `workspace_id` is a bug, not a database error.

## Review trigger

Revisit after any new route that accepts an ID, any new external connector, or any change to
`get_context_permissions`.
