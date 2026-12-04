# Platform controls verification: 2026-12-05

Scope: Wave 2 legal hold/entitlements, Wave 3 release/secret gate/docs, Wave 4 MCP kill switch,
SDK, status/platform pages.

## Backend

```text
pytest tests/test_platform_controls.py tests/test_tenant_isolation.py -q
4 passed
pytest -q
234 passed
```

Tests cover:

- Legal hold blocks purge; releasing the hold allows purge.
- Entitlement limits reject a second service at `max_services=1`.
- Usage counts match created rows.
- MCP token bearer is rejected when `MCP_ENABLED=false`.
- Cross-tenant service, legal hold, and release lookups return 404.

## Migration

`migrations/20261205090000_platform-controls.sql` was applied to local Postgres:

```text
CREATE TABLE legal_holds
CREATE INDEX idx_legal_holds_ws_active
CREATE INDEX idx_legal_holds_target
CREATE TABLE workspace_entitlements
```

## Frontend

```text
i18n: 1759 keys | blocking issues: 0
tsc: 0 errors
lint: 0 errors
build: success
```

## Load probe

```json
{
  "requests": 60,
  "p50_ms": 13.77,
  "p95_ms": 38.82,
  "p99_ms": 96.44,
  "statuses": {"200": 60},
  "within_budget": true
}
```

Paths: `/health`, `/api/v1/status`, `/metrics`. This is not the 100k-finding endpoint test.

## Smoke

```text
smoke_ok base=http://127.0.0.1:8000
```

## Security

`scripts/secret_scan.sh` returned `secret_scan_ok` on tracked files (tests/docs/examples excluded
from the high-confidence pattern scan).

## Jenkins

Build #85 SUCCESS on `c5de8be6f3ac31f435ed7758d31fd3fcfe39d0dd`, duration 151727 ms.

## Honest gaps

- The `/dashboard/platform` page was typechecked and built, but not browser-smoked with a real
  session in this run.
- MFA, SCIM, custom roles, and device management are not implemented.
- Webhook outbound retry/DLQ, canary, image signing, and external pen test are not implemented.
- Billing, idempotency keys, uniform error envelope, axe CI, and 100k-finding load test remain open.
