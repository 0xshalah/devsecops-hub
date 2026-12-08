---
title: Data Governance, Legal Hold, DSAR & Retention
shortTitle: Data Governance
summary: Table data inventory, legal hold precedence over retention/purge, DSAR export/delete certificates, and outbound PII redaction.
status: implemented
owner: Privacy & Compliance Engineering
audience: Compliance officers, legal teams, workspace Owners, auditors
lastVerifiedCommit: 510f572
---

## Purpose and Audience {#purpose}

DevSecOps Hub enforces auditable data lifecycle controls across every workspace table and SARIF storage bucket: documented classification and retention schedules, workspace legal holds that override automatic retention and purge, GDPR-style DSAR export and deletion workflows with deletion certificates, and outbound PII redaction across logs, notifications, and evidence reports.

## Prerequisites {#prerequisites}

- Workspace `Owner` or `settings:write_security` permissions for creating/releasing legal holds and running DSAR export/delete operations.
- Step-up MFA verification when executing permanent record purges if MFA is enabled.

## Data Lifecycle Controls and Endpoints {#governance-endpoints}

| Control | Endpoint | Behavior |
| --- | --- | --- |
| List / create legal hold | `GET /api/v1/platform/legal-holds`, `POST /api/v1/platform/legal-holds` | Places workspace records under active preservation hold |
| Release legal hold | `POST /api/v1/platform/legal-holds/{hold_id}/release` | Lifts preservation hold and records audit event |
| DSAR export | `POST /api/v1/platform/dsar/export` | Exports tenant-scoped user/workspace records in structured JSON |
| DSAR delete | `POST /api/v1/platform/dsar/delete` | Executes scoped deletion and returns a signed/hashed deletion certificate |
| Soft-delete Trash & purge | `GET /api/v1/trash`, `POST /api/v1/records/bulk-restore`, `POST /api/v1/records/bulk-purge` | 30-day soft-delete grace window; blocked whenever a legal hold is active |
| SARIF retention cleanup | `POST /api/v1/settings/retention/run` | Prunes raw SARIF older than `raw_sarif_retention_days` (default 90 days) unless held |

```bash title="Place a legal hold and trigger a DSAR export"
curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/legal-holds" \
  -d '{"name":"Incident 2026-Q4 Preservation","reason":"Pending external audit review"}'

curl -fsS -X POST -b cookies.txt -H "Content-Type: application/json" \
  "{{ORIGIN}}/api/v1/platform/dsar/export" \
  -d '{"subject_email":"user@example.com"}'
```

## Expected Output {#expected-output}

- While any legal hold is active in a workspace, `POST /api/v1/settings/retention/run`, `POST /api/v1/trash/purge-expired`, and `POST /api/v1/records/bulk-purge` refuse to delete held records and log the preservation decision.
- `POST /api/v1/platform/dsar/delete` returns a deletion certificate containing scope, timestamp, affected record counts, and SHA-256 digest (and rejects deletion if blocked by an active legal hold).

## Failure Modes and Recovery {#failure-modes}

| HTTP Code | Cause | Recovery |
| --- | --- | --- |
| `409 Conflict` on purge or DSAR delete | Active legal hold protects the workspace | Verify legal authorization and release the hold via `POST /api/v1/platform/legal-holds/{hold_id}/release` first. |
| CI test `test_data_inventory.py` fails | A new SQLAlchemy table was added without updating `docs/compliance/data-inventory.md` | Document owner, classification, retention, and legal basis in `docs/compliance/data-inventory.md`. |
| Unexpected PII detected in log check | Raw user input logged outside `JsonLogFormatter` | Route logging through `app.core.pii_redaction` and verify with `tests/test_pii_redaction.py`. |

## Security, Tenant Notes, and Related Links {#security-and-links}

- `audit_logs` is immutable, excluded from soft-delete Trash, and kept for at least 365 days.
- All 35 SQLAlchemy tables plus `auth.users`, `realtime.*`, and `storage:sarif-archives` are continuously audited against `docs/compliance/data-inventory.md` in CI.
- Related guides: [RBAC & Audit Evidence](/docs/rbac-audit-evidence), [Backup & DR](/docs/backup-dr), and [Platform & Entitlements](/docs/platform-entitlements).
- Source verification: `docs/compliance/data-inventory.md`, `backend/app/routes/dsar.py`, and `backend/app/routes/platform.py`.
