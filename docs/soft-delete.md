# Soft delete, Trash, and account deletion

All user content is archived instead of destroyed. Archived rows carry `deleted_at`,
`deleted_by`, and `delete_reason`; list endpoints ignore them, and only `records:purge`
can remove rows before the 30 day grace window ends.

## Permissions

| Permission | Used for |
|---|---|
| `records:delete` | archive, restore, Trash read |
| `records:purge` | purge one record, bulk purge, purge expired, workspace archive |

`audit:read` can read Trash without the delete permission.

## API

| Method | Path | Notes |
|---|---|---|
| `DELETE` | `/api/v1/records/{type}/{id}` | archive one row, optional `reason` |
| `POST` | `/api/v1/records/bulk-archive` | `{type, ids, reason?}`, idempotent |
| `POST` | `/api/v1/records/bulk-restore` | `{type, ids}` |
| `POST` | `/api/v1/records/bulk-purge` | `{type, ids, force}`; requires `records:purge` |
| `GET` | `/api/v1/trash` | items + counts per type + `grace_days` |
| `POST` | `/api/v1/trash/purge-expired` | removes rows older than 30 days |
| `DELETE` | `/api/v1/services/{id}` | archive service, impact counts in response |
| `GET` | `/api/v1/services/{id}/deletion-impact` | findings, scan runs, SBOM, attestations, CI targets |
| `DELETE` | `/api/v1/scan-runs/{id}` | archive run, keeps SARIF and findings |
| `DELETE` | `/api/v1/workspaces/{id}` | typed `confirm_name`, owner only |
| `POST` | `/api/v1/workspaces/{id}/restore` | restore inside grace |
| `POST` | `/api/v1/workspaces/{id}/leave` | last owner gets 409 |
| `GET/POST/DELETE` | `/api/v1/account/deletion` | seven day grace, cancel any time |

Record types: `service`, `finding`, `scan_run`, `connector`, `policy`, `sbom`,
`attestation`, `notifier`, `view`, `workspace`.

## Semantics

- Archive is idempotent: a second call returns `count: 0` and the id in `skipped`.
- Cross-tenant ids return 404, never 403.
- A purged row is deleted with its children where the schema cascades; the audit entry
  records the purge.
- Archived connector names and service names can be reused because the unique index only
  covers `deleted_at IS NULL`.
- Archived connectors are removed from CI routing and health probes.
- Findings, scan runs, SBOM documents, and attestations stay out of metrics until restored.
- Workspace archive is owner-only and requires typing the workspace name; the last owner
  cannot leave without transferring ownership first.
- Account deletion is a request with a seven day grace window; cancelling keeps the account.

## UI

| Page | Action |
|---|---|
| `/dashboard/trash` | filter by type, restore, purge, purge expired, counts |
| Services | archive button + impact preview |
| Findings | bulk archive next to bulk triage |
| Scan Runs | archive icon per row |
| Supply Chain | archive SBOM and attestation |
| Connectors | archive copy in the delete dialog |
| Notifications | clear read |
| Workspaces | archive with typed name, leave for non-owners |
| Profile | request or cancel account deletion |

## Retention

`GRACE_DAYS = 30` in `app/services/records_service.py`; account deletion uses seven days.
`purge_expired` is safe to run daily from cron because it only touches rows whose
`deleted_at` is older than the window.

## Migrations

- `migrations/20261202120000_soft-delete.sql`
- `migrations/20261202130000_account-deletion.sql`
