# Auditor evidence pack

This pack maps the claims an auditor is likely to ask for to a file or a command. It deliberately
lists gaps; an evidence pack that hides gaps is not evidence.

| Claim | Evidence | Status |
|---|---|---|
| Role matrix and permission boundaries | `backend/tests/test_rbac_matrix.py` | passing |
| Cross-tenant access returns 404 | `backend/tests/test_tenant_isolation.py` | passing |
| SARIF signature and replay rejection | `backend/tests/test_security_asvs.py`, `test_ingest_and_workspace_contracts.py` | passing |
| Connector SSRF guard | `backend/tests/test_connector_security.py` | passing |
| Secret export does not leak connector secrets | `backend/tests/test_auth_rbac.py` | passing |
| Legal hold blocks purge | `backend/tests/test_platform_controls.py` | passing |
| Quota stops service creation at the plan limit | `backend/tests/test_platform_controls.py` | passing |
| MCP kill switch | `backend/tests/test_platform_controls.py` | passing |
| Backup/restore counts match | `scripts/dr_drill.sh` output | local pass |
| Alert rules fire | `ops/prometheus/alerts.test.yml` + live drill in `docs/evidence/observability/2026-12-04-verification.md` | local pass |
| Metrics/status endpoint | `GET /metrics`, `GET /api/v1/status`, `docs/evidence/observability/2026-12-04-verification.md` | passing |
| Threat model | `docs/security/threat-model.md` | written |
| ASVS mapping | `backend/tests/test_security_asvs.py` | partial |
| External pen test | not present | open |
| MFA / SCIM / device management | not present | open |
| SOC 2 / ISO 27001 mapping | not present | open |

## Reproduce

```bash
cd backend
../.venv/Scripts/python.exe -m pytest -q
cd ../frontend
bun run lint && bunx tsc --noEmit && bun run build
node scripts/i18n-audit.mjs
cd ..
node --version >/dev/null && bash scripts/secret_scan.sh
```

For the DR evidence:

```bash
bash scripts/dr_drill.sh
```

For alert rules:

```bash
docker run --rm --entrypoint promtool -v "$(pwd -W)/ops/prometheus:/etc/prometheus" \
  -w /etc/prometheus prom/prometheus:v2.55.1 test rules alerts.test.yml
```

## Evidence handling

- Do not put secrets, cookies, or customer data in this pack.
- Screenshots must be dated and tied to a commit SHA.
- A passing unit test is not a substitute for an external assessment.
