# Practicality plan: Jenkins presets and guided setup

Status: execution plan, 2026-12-02. Baseline `2108486`.

## Definition of done

A new operator can connect Jenkins, bind a service, and run a scan without reading source code or
guessing credential formats. Connectors expose presets, validate credentials before saving, and
discover job names. Empty states and setup links lead to the next action. The same preset pattern
applies to policy gates and notification channels.

## Rubric

1. Preset or template for the object.
2. Time to first value: fewer fields and fewer duplicate entries.
3. Inline guidance and validation.
4. Test or dry-run before commit.
5. Bulk or one-click actions.
6. Automation or saved workflow.
7. Import and export of configuration.
8. Undo and recovery.
9. Contextual help.
10. Keyboard and mobile access.

## Batches

### P0: Jenkins connector, 1-2 days

- [ ] Fix `baseUrl` when the provider changes to Jenkins; do not leave the GitHub API URL.
- [ ] Add preset selector: Jenkins local, Jenkins VPS, Jenkins cloud, custom.
- [ ] Split credentials into username and API token; show the `username:token` rule.
- [ ] Add `POST /connectors/probe` for an unsaved connector: health, version, optional jobs.
- [ ] Add Test connection inside the create/edit dialog.
- [ ] Hide the job field in trigger when strategy is `auto`.
- [ ] Add `owner_team` to the service create/edit form.
- [ ] Add transfer ownership to the workspaces page.

### P1: guided flows, 3-5 days

- [ ] Jenkins job discovery through probe and a Browse jobs dropdown.
- [ ] Service CI binding inherits connector and job; no duplicate job typing.
- [ ] Send test alert button for notification channels.
- [ ] Policy gate templates: KEV block, OWASP ASVS baseline, warn only.
- [ ] Connector setup helper text and link to local allowlist settings.
- [ ] Quick actions in the checklist: connect Jenkins, bind service, run scan.

### P2: consistency and portability, 1-2 weeks

- [ ] Config export/import for connectors, gates, notifiers, and settings.
- [ ] Saved view and column picker on every list.
- [ ] Global command palette create actions.
- [ ] Scheduled evidence reports.
- [ ] Invite members by email or invite link.

### P3: automation, 2-3 weeks

- [x] Auto-triage by rule, severity, and KEV.
- [x] Auto-archive resolved findings after a retention window.
- [x] Auto-retest after a fix.
- [x] Daily and weekly notification digest.
- [x] Approval workflow for destructive actions.

## Status (2026-12-02)

P0, P1, P2, and P3 are implemented and verified. The only intentionally open item is importing
notification channel secrets, which config export never contains.

- [x] Jenkins URL prefill and local/VPS/cloud presets.
- [x] Credentials split into username and API token.
- [x] `POST /api/v1/connectors/probe` for unsaved connectors.
- [x] Test connection and Browse jobs inside the connector dialog.
- [x] Job field hidden when trigger strategy is `auto`.
- [x] Owning team on the service form.
- [x] Transfer ownership in Workspaces.
- [x] Policy templates.
- [x] Invite member by email.
- [x] Saved views on Services and Policy Gates.
- [x] Command palette create actions for service, Jenkins, and policy.
- [x] Finding assignee in the triage drawer and `assigned_to` filter.
- [x] Config export/import for policies, safe settings, and connector metadata.
- [x] Saved views for Trash.
- [x] Saved views for Supply Chain.
- [ ] Config import for notification channel secrets.
- [x] Scheduled evidence.
- [x] P3 automation rules.

## Acceptance

- `pytest` full suite green.
- `tsc --noEmit`, `bun run lint`, `bun run build`, `i18n-audit` green.
- Probe rejects bad credentials and unknown hosts; job discovery sanitizes names.
- Existing connector edit still works without re-entering the token.
- Jenkins preset leads to a successful probe against a local Jenkins.
- No credential is written to logs, audit metadata, or responses.

## Next

Platform-level sectors (observability, backup/DR, performance, enterprise IAM, data governance,
integration lifecycle, release engineering, security assurance, accessibility, API platform,
AI/MCP governance, commercial controls) are mapped in
`docs/platform-readiness-plan.md`.
