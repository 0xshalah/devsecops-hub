# Data Inventory & Retention Schedule

This inventory maps every persisted table and storage surface in DevSecOps Hub to its functional owner, data classification, retention period, and legal basis for processing. CI verifies via `backend/tests/test_data_inventory.py` that every SQLAlchemy model table stays documented here.

## Classification Tiers

- **Public**: External reference data (e.g., CISA KEV / FIRST EPSS catalog entries).
- **Internal**: Non-sensitive operational metadata, configuration, or aggregate counters.
- **Confidential**: Customer security posture data (services, SARIF findings, SBOMs, scan runs, policies, evidence reports).
- **Restricted-PII**: Direct personal identifiers (names, email addresses, session/device metadata, deletion requests, audit actor identifiers).
- **Restricted-Secret**: Encrypted credentials, TOTP secrets, or hashed API/SCIM/service-account bearer tokens.

## Table & Storage Data Map

| Store / Table | Owner | Classification | Retention | Legal Basis | Tenant Scoped |
|---|---|---|---|---|---|
| `workspaces` | Platform Core | Internal | Life of workspace + 30 days soft-delete grace | Contract performance | Primary tenant root |
| `workspace_memberships` | Identity & Access | Restricted-PII | Life of membership; removed on offboarding/SCIM delete | Contract performance | `workspace_id` |
| `workspace_settings` | Platform Core | Restricted-Secret | Life of workspace (encrypted webhook secret) | Contract performance | `workspace_id` |
| `workspace_entitlements` | Billing & Platform | Internal | Life of workspace + 7 years billing history | Contract performance / Legal obligation | `workspace_id` |
| `account_deletion_requests` | Identity & Access | Restricted-PII | 7-day grace window + 1 year execution proof | Legal obligation (GDPR Art. 17) | Global user scope |
| `custom_roles` | Identity & Access | Internal | Life of workspace | Contract performance | `workspace_id` |
| `user_mfa_factors` | Identity & Access | Restricted-Secret | Until user disables MFA or account deletion | Security / Legitimate interest | `workspace_id` |
| `scim_tokens` | Identity & Access | Restricted-Secret | Until revoked + 90 days audit metadata | Contract performance | `workspace_id` |
| `scim_users` | Identity & Access | Restricted-PII | Life of IdP sync; deleted on SCIM DELETE | Contract performance | `workspace_id` |
| `scim_groups` | Identity & Access | Internal | Life of IdP sync; deleted on SCIM DELETE | Contract performance | `workspace_id` |
| `service_accounts` | Identity & Access | Restricted-Secret | Token expiry (max 365 days) or immediate revocation | Contract performance | `workspace_id` |
| `break_glass_grants` | Identity & Access | Restricted-PII | 365 days immutable security audit retention | Legal obligation / Security | `workspace_id` |
| `mcp_tokens` | Identity & Access | Restricted-Secret | Token expiry (max 365 days) or immediate revocation | Contract performance | `workspace_id` |
| `services` | AppSec Domain | Confidential | Life of workspace + 30 days Trash grace | Contract performance | `workspace_id` |
| `scan_runs` | AppSec Domain | Confidential | 90 days default raw SARIF archive (`raw_sarif_retention_days`), metadata life of workspace + 30 days Trash grace | Contract performance | `workspace_id` |
| `findings` | AppSec Domain | Confidential | Life of workspace + 30 days Trash grace (subject to legal hold) | Contract performance | `workspace_id` |
| `risk_scores` | AppSec Domain | Confidential | Life of finding / workspace (cascades on delete) | Contract performance | `workspace_id` |
| `policy_gates` | AppSec Domain | Confidential | Life of workspace + 30 days Trash grace | Contract performance | `workspace_id` |
| `sbom_documents` | Supply Chain | Confidential | 90-365 days configurable + 30 days Trash grace | Contract performance | `workspace_id` |
| `sbom_components` | Supply Chain | Confidential | Life of parent `sbom_documents` (cascade) | Contract performance | `workspace_id` |
| `artifact_attestations` | Supply Chain | Confidential | 365 days + 30 days Trash grace | Contract performance / Compliance | `workspace_id` |
| `ci_connections` | Integrations | Restricted-Secret | Life of connector + 30 days Trash grace (AES-256-GCM encrypted) | Contract performance | `workspace_id` |
| `service_ci_targets` | Integrations | Internal | Life of parent service/connector (cascade) | Contract performance | `workspace_id` |
| `ci_build_triggers` | Integrations | Confidential | 90 days operational history | Contract performance | `workspace_id` |
| `ci_builds` | Integrations | Confidential | 90 days operational build history (stage timeline, durations, status) | Contract performance | `workspace_id` |
| `ci_build_log_chunks` | Integrations | Confidential | 90 days redacted progressive console logs (capped per build) | Contract performance | `workspace_id` |
| `ci_build_artifacts` | Integrations | Confidential | 90 days archived artifact metadata (downloads proxied & workspace-scoped) | Contract performance | `workspace_id` |
| `webhook_deliveries` | Integrations | Internal | 1-24 hours replay-dedup TTL (`expires_at`) | Security / Legitimate interest | Global delivery ID |
| `webhook_outbox_deliveries` | Integrations | Confidential | 30 days delivered/DLQ history; purged on workspace delete | Contract performance | `workspace_id` |
| `notification_channels` | Notifications | Restricted-Secret | Life of channel + 30 days Trash grace (AES-256-GCM encrypted) | Contract performance | `workspace_id` |
| `in_app_notifications` | Notifications | Internal | 90 days rolling window | Contract performance | `workspace_id` |
| `saved_views` | Triage UX | Internal | Life of workspace + 30 days Trash grace | Contract performance | `workspace_id` |
| `evidence_schedules` | Compliance | Confidential | Latest generated artifact overwritten per cadence; 365 days policy | Contract performance | `workspace_id` |
| `automation_rules` | Platform Core | Internal | Life of workspace | Contract performance | `workspace_id` |
| `approval_requests` | Governance | Restricted-PII | 365 days dual-control audit trail | Legal obligation / Security | `workspace_id` |
| `legal_holds` | Governance | Confidential | Indefinite while active; 7 years post-release record | Legal obligation | `workspace_id` |
| `audit_logs` | Security & Compliance | Restricted-PII | 365 days minimum immutable log (excluded from Trash) | Legal obligation / Security | `workspace_id` |
| `background_jobs` | Platform Core | Confidential | 30 days succeeded/DLQ artifacts; purged on workspace delete | Contract performance | `workspace_id` |
| `deployment_records` | Release Engineering | Internal | 365 days deployment and rollback audit history | Legal obligation / Security | `workspace_id` |
| `feature_flags` | Release Engineering | Internal | Life of workspace | Contract performance | `workspace_id` |
| `realtime_events` | Self-Hosted Realtime | Internal | Configurable `REALTIME_EVENT_RETENTION_HOURS` (default 7 days; periodic cleanup purges expired rows) | Contract performance | `workspace_id` + RLS |
| `realtime_event_cursors` | Self-Hosted Realtime | Internal | Life of workspace; deleted upon workspace removal | Contract performance | `workspace_id` + RLS |
| `threat_intel_cache` | Threat Intel | Public | Refreshed daily (24 hours TTL; EPSS / CISA KEV public feeds) | Legitimate interest | Global reference |
| `auth.users` | InsForge Auth | Restricted-PII | Life of user account; purged upon DSAR/account deletion completion | Contract performance | External auth schema |
| `realtime.*` | InsForge Realtime | Internal | Transient pub/sub state (< 24 hours) | Contract performance | External realtime schema |
| `storage:sarif-archives` | Storage & Archival | Confidential | `raw_sarif_retention_days` (default 90 days; blocked by active legal hold) | Contract performance | `workspace_id` key prefix |

## Per-Object Retention Summary

| Domain Object | Default Retention | Soft-Delete Grace | Legal Hold Override |
|---|---|---|---|
| `finding` | Workspace lifetime / plan `retention_days` | 30 days in Trash | Blocks both manual & automatic purge |
| `scan_run` (raw SARIF) | `raw_sarif_retention_days` (default 90 days) | 30 days in Trash | Blocks SARIF pruning & record purge |
| `sbom` (`sbom_documents` + components) | Plan `retention_days` (default 90 days) | 30 days in Trash | Blocks purge |
| `evidence` (scheduled/job exports) | 30 days job artifacts / latest schedule snapshot | N/A | Blocks purge |
| `audit_log` | 365 days minimum (append-only, never soft-deleted) | Immutable | Always preserved |
| `notification` (`in_app_notifications`) | 90 days rolling | N/A | Preserved under workspace hold |
