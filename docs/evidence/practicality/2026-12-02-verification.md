# Practicality verification, 2026-12-02

Baseline score from the audit: **5.9/10**. This batch implements the P0 and P1 items and part of P2.
It does not claim 10/10 yet; the remaining items are listed at the bottom.

## What changed

- Jenkins connector presets: local, VPS, cloud, custom.
- Provider switch no longer leaves `https://api.github.com` when Jenkins is selected.
- Credentials split into username and API token; the server still stores `username:token`.
- `POST /api/v1/connectors/probe` validates unsaved connectors and returns Jenkins version and jobs.
- Test connection and Browse jobs work before saving a connector.
- Trigger dialog hides the job field when strategy is `auto`.
- Service form exposes `owner_team`.
- Workspaces page can transfer ownership.
- Policy gate templates: KEV block, OWASP ASVS baseline, warn only.
- Members can be invited by email instead of a raw UUID.
- Services and Policy Gates have saved views.
- Command palette has Create service, Connect Jenkins, and Create policy gate actions.
- Onboarding checklist now sends the integration step to Connectors rather than MCP tokens.
- Findings triage drawer lets an operator assign a workspace member; `assigned_to` is filterable.
- Settings can export and import policies, safe settings, and connector metadata.
- Supply Chain and Trash have saved views.
- Evidence has scheduled reports with run-now and download.
- Settings has automation rules for triage, archive, retest, digest, and approvals.
- Bulk archive requires an approved second-owner request when an approval rule covers it.

## Commands

```bash
cd backend
C:/Users/Administrator/Projects/devsecops-hub-dev/venv/Scripts/python.exe -m pytest -q
# 223 passed, 322 warnings

cd frontend
bunx tsc --noEmit              # exit 0
bun run lint                   # exit 0
node scripts/i18n-audit.mjs    # keys: 1630 | blocking issues: 0
bun run build                  # Compiled successfully
```

## Live Jenkins probe

Server: a fresh uvicorn on `127.0.0.1:8011` with the local Postgres and workspace allowlist
`["127.0.0.1"]`.

```json
{
  "health_status": "healthy",
  "status_code": 200,
  "error": null,
  "jenkins_version": "2.580.2",
  "jobs": ["devsecops-hub-ci"]
}
```

This proves the probe authenticates with HTTP Basic, reaches the local controller, reads the
version header, and returns the job list.

## New regression tests

- `test_connector_probe_rejects_bad_jenkins_credentials`
- `test_owner_can_invite_member_by_email`
- `test_saved_views_support_services_and_policies`

## Jenkins

Job `devsecops-hub-ci` build **#69 SUCCESS** on code commit
`dbb810b12c7559fa6e95f5dcc6b708daff860286`, duration 139 s.
Build URL: `http://127.0.0.1:8080/job/devsecops-hub-ci/69/`.

## Still open

- Notification channel secrets are not imported; created channels need a webhook configured again.
- Scheduled reports run from `/api/v1/cron/evidence` (X-Cron-Secret), not an internal loop.
- Automation rules run from `/api/v1/cron/automation` (X-Cron-Secret); auto-triage runs during ingest.
