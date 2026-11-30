/**
 * pagesD slice: Settings, Profile, Workspaces, MCP tokens, Connectors, Audit Logs.
 * English strings are the source of truth; ./id.pagesD.ts must cover the same keys.
 */
export const pagesDEn = {
  // ── Settings: page chrome ─────────────────────────────────────────────────
  'pagesD.settings.title': 'Workspace Settings',
  'pagesD.settings.subtitle':
    'Configure RBVM scoring, threat intel feeds, SSRF guardrails, retention, and workspace RBAC.',
  'pagesD.settings.readOnly': 'Read-Only',
  'pagesD.settings.saveChanges': 'Save Changes',
  'pagesD.settings.loadingPermissions': 'Loading permissions...',
  'pagesD.settings.status.saving': 'Saving settings...',
  'pagesD.settings.status.saved': 'Settings saved and recorded in audit log.',
  'pagesD.settings.status.syncDone': 'EPSS + CISA KEV sync completed.',
  'pagesD.settings.status.retentionPruned': 'Retention cleanup pruned {count} expired SARIF archive(s).',
  'pagesD.settings.toast.saved': 'Workspace settings saved.',
  'pagesD.settings.toast.syncDone': 'EPSS + CISA KEV sync completed.',
  'pagesD.settings.toast.retentionDone':
    'Retention cleanup complete: {count} expired SARIF archive(s) pruned.',
  'pagesD.settings.toast.memberAdded': 'Workspace member added.',
  'pagesD.settings.toast.memberRoleUpdated': 'Member role updated.',
  'pagesD.settings.toast.memberRemoved': 'Member removed from workspace.',
  'pagesD.settings.error.save': 'Failed to save settings.',
  'pagesD.settings.error.sync': 'Failed to sync threat intel feeds.',
  'pagesD.settings.error.retention': 'Retention cleanup failed.',
  'pagesD.settings.error.memberAdd': 'Failed to add member.',
  'pagesD.settings.error.memberRole': 'Failed to update member role.',
  'pagesD.settings.error.memberRemove': 'Failed to remove member.',

  // ── Settings: tabs ────────────────────────────────────────────────────────
  'pagesD.settings.tab.general': 'General & Workspace',
  'pagesD.settings.tab.rbvm': 'RBVM & SLA Policy',
  'pagesD.settings.tab.threatIntel': 'Threat Intel Feeds',
  'pagesD.settings.tab.security': 'Security & Guardrails',
  'pagesD.settings.tab.notifications': 'Notifications',
  'pagesD.settings.tab.members': 'Members & RBAC',

  // ── Settings: general ─────────────────────────────────────────────────────
  'pagesD.settings.general.ownerOnly': 'Owner Only',
  'pagesD.settings.general.description': 'Operating mode, timezone, and SARIF artifact retention.',
  'pagesD.settings.general.mode': 'Workspace Mode',
  'pagesD.settings.general.mode.personal': 'Personal',
  'pagesD.settings.general.mode.team': 'Team',
  'pagesD.settings.general.timezone': 'Timezone',
  'pagesD.settings.general.retention': 'Raw SARIF Retention (days)',

  // ── Settings: RBVM & SLA ──────────────────────────────────────────────────
  'pagesD.settings.rbvm.description':
    'Composite risk weights (CVSS {cvss}%, EPSS {epss}%, KEV {kev}%, Exposure {exposure}%) and editable MTTR SLA targets.',
  'pagesD.settings.rbvm.sla.kev': 'KEV / P0 SLA (days)',
  'pagesD.settings.rbvm.sla.p1': 'P1 High SLA (days)',
  'pagesD.settings.rbvm.sla.p2': 'P2 Medium SLA (days)',
  'pagesD.settings.rbvm.sla.p3': 'P3 Low SLA (days)',
  'pagesD.settings.rbvm.maxAcceptance': 'Max Risk Acceptance Duration (days)',

  // ── Settings: threat intel ────────────────────────────────────────────────
  'pagesD.settings.threat.description':
    'Managed threat-intelligence cache for FIRST EPSS and CISA KEV (no API key required).',
  'pagesD.settings.threat.cached': 'Cached CVEs:',
  'pagesD.settings.threat.lastSync': 'Last EPSS / KEV Sync:',
  'pagesD.settings.threat.never': 'Not synced yet',
  'pagesD.settings.threat.sync': 'Sync Feeds Now',
  'pagesD.settings.threat.syncing': 'Syncing Feeds...',

  // ── Settings: security & guardrails ───────────────────────────────────────
  'pagesD.settings.security.description':
    'SSRF allowlist, AES-256-GCM key status, and masked webhook signing secret.',
  'pagesD.settings.security.activeKey': 'Active Encryption Key:',
  'pagesD.settings.security.webhookSecret': 'Webhook Signing Secret (Masked)',
  'pagesD.settings.security.webhookNotConfigured':
    'Not configured (using default environment HMAC key)',
  'pagesD.settings.security.allowlist': 'Private Connector Allowlist (comma-separated hosts/CIDRs)',
  'pagesD.settings.security.allowlistHint':
    'Link-local and cloud metadata ranges are permanently blocked.',
  'pagesD.settings.security.cleanup.title': 'SARIF Archive Retention Cleanup',
  'pagesD.settings.security.cleanup.description':
    'Prune expired compressed .sarif.gz files older than {days} days from private storage.',
  'pagesD.settings.security.cleanup.hint':
    'Findings, audit logs, and remediation speed history remain completely intact.',
  'pagesD.settings.security.cleanup.action': 'Run Retention Cleanup',
  'pagesD.settings.security.cleanup.dialogTitle': 'Run SARIF Retention Cleanup?',
  'pagesD.settings.security.cleanup.dialogDescription':
    'Only expired compressed .sarif.gz archives older than {days} days will be permanently deleted from private storage. All findings, audit logs, and MTTR history remain intact.',
  'pagesD.settings.security.cleanup.running': 'Pruning...',
  'pagesD.settings.security.cleanup.runNow': 'Run Cleanup Now',

  // ── Settings: notifications ───────────────────────────────────────────────
  'pagesD.settings.notifications.alertTitle': 'Workspace Alert Defaults',
  'pagesD.settings.notifications.alertDescription':
    'Default alert routing thresholds stored in workspace settings.',
  'pagesD.settings.notifications.gateFail': 'Instant alert on Policy Gate FAIL',
  'pagesD.settings.notifications.kev': 'Instant alert on CISA KEV detected',
  'pagesD.settings.notifications.p1': 'Alert on P1 High findings',

  // ── Settings: members & RBAC ──────────────────────────────────────────────
  'pagesD.settings.members.description':
    'Manage workspace memberships with Segregation of Duties and Last-Owner protection.',
  'pagesD.settings.members.readOnly': 'Read-Only',
  'pagesD.settings.members.invite': 'Invite Member',
  'pagesD.settings.members.loading': 'Loading members...',
  'pagesD.settings.members.empty': 'No members found for this workspace.',
  'pagesD.settings.members.added': 'Added {date}',
  'pagesD.settings.members.roleAria': 'Role for {userId}',
  'pagesD.settings.members.lastOwner': 'Workspace must retain at least one active Owner',
  'pagesD.settings.members.changeRole': 'Change member role',
  'pagesD.settings.members.confirm': 'Confirm',
  'pagesD.settings.members.remove': 'Remove member',
  'pagesD.settings.members.inviteTitle': 'Invite Workspace Member',
  'pagesD.settings.members.inviteDescription':
    'Grant a registered user UUID access to this workspace with a specific RBAC role.',
  'pagesD.settings.members.userUuid': 'User UUID',
  'pagesD.settings.members.role': 'Role',
  'pagesD.settings.members.adding': 'Adding...',
  'pagesD.settings.members.add': 'Add Member',

  // ── Profile ───────────────────────────────────────────────────────────────
  'pagesD.profile.title': 'Profile & Security',
  'pagesD.profile.subtitle':
    'Manage your personal account, password, active device sessions, and personal CLI tokens.',
  'pagesD.profile.loading': 'Loading profile...',
  'pagesD.profile.tab.account': 'Account',
  'pagesD.profile.tab.security': 'Security',
  'pagesD.profile.tab.sessions': 'Active Sessions',
  'pagesD.profile.tab.tokens': 'Personal CLI Tokens',
  'pagesD.profile.notice.accountSaved': 'Account profile updated.',
  'pagesD.profile.notice.accountFailed': 'Failed to update profile.',
  'pagesD.profile.notice.passwordFailed': 'Password update failed.',
  'pagesD.profile.notice.passwordUpdated': 'Password updated and other device sessions revoked.',
  'pagesD.profile.notice.sessionRevoked': 'Session revoked.',
  'pagesD.profile.notice.othersRevoked': 'Revoked {count} other device session(s).',
  'pagesD.profile.notice.allSessionsRevoked': 'All device sessions revoked.',
  'pagesD.profile.account.title': 'Account Identity',
  'pagesD.profile.account.description': 'Personal profile details and workspace memberships.',
  'pagesD.profile.account.fullName': 'Full Name',
  'pagesD.profile.account.avatarUrl': 'Avatar URL',
  'pagesD.profile.account.save': 'Save Account',
  'pagesD.profile.account.workspaces': 'Workspaces & Roles',
  'pagesD.profile.security.changeTitle': 'Change Password',
  'pagesD.profile.security.changeDescription':
    'Requires current password (Argon2id, min. 12 chars). Revokes other devices.',
  'pagesD.profile.security.current': 'Current Password',
  'pagesD.profile.security.new': 'New Password (min. 12 characters)',
  'pagesD.profile.security.update': 'Update Password',
  'pagesD.profile.security.twofaTitle': 'Two-Factor Authentication (2FA / TOTP)',
  'pagesD.profile.security.twofaDescription':
    'Authenticator app enrollment slot prepared for Phase 4 SaaS hardening.',
  'pagesD.profile.security.twofaReady': 'TOTP Ready',
  'pagesD.profile.sessions.description': 'HttpOnly cookie sessions across your signed-in devices.',
  'pagesD.profile.sessions.logoutOthers': 'Log out other devices',
  'pagesD.profile.sessions.revokeAll': 'Revoke All Sessions',
  'pagesD.profile.sessions.empty': 'No active sessions loaded.',
  'pagesD.profile.sessions.current': 'Current Session',
  'pagesD.profile.sessions.meta': 'IP {ip} · Last seen {time}',
  'pagesD.profile.sessions.revoke': 'Revoke',
  'pagesD.profile.tokens.title': 'Workspace CLI & MCP Tokens',
  'pagesD.profile.tokens.description':
    'Least-privilege tokens for AI coding agents and CLI automation.',
  'pagesD.profile.tokens.manage': 'Manage MCP Tokens',
  'pagesD.profile.tokens.forbidden':
    'Issuing and viewing scoped MCP tokens requires Owner or AppSec permissions in this workspace.',
  'pagesD.profile.tokens.empty':
    'No MCP tokens have been created for this workspace yet. Use Manage MCP Tokens to issue a scoped token.',
  'pagesD.profile.tokens.meta': 'Expires {date} · Last used {time}',
  'pagesD.profile.tokens.never': 'Never',
  'pagesD.profile.dialog.revokeAllTitle': 'Revoke All Active Sessions?',
  'pagesD.profile.dialog.revokeAllDescription':
    'This will immediately sign you out of every active device, including this browser, clear your HttpOnly session cookies, and return you to the sign-in screen.',
  'pagesD.profile.dialog.revoking': 'Revoking...',
  'pagesD.profile.dialog.revokeAllConfirm': 'Revoke All & Sign Out',

  // ── Workspaces ────────────────────────────────────────────────────────────
  'pagesD.workspaces.title': 'Workspaces',
  'pagesD.workspaces.subtitle':
    'Manage isolated DevSecOps workspaces, active scope, and role-based access.',
  'pagesD.workspaces.new': 'New Workspace',
  'pagesD.workspaces.cardTitle': 'Your Workspaces',
  'pagesD.workspaces.cardDescription':
    'Select an active workspace to scope services, findings, connectors, and release gates.',
  'pagesD.workspaces.loading': 'Loading workspaces...',
  'pagesD.workspaces.empty': 'No workspace memberships found.',
  'pagesD.workspaces.active': 'Active',
  'pagesD.workspaces.rename': 'Rename',
  'pagesD.workspaces.current': 'Current',
  'pagesD.workspaces.switching': 'Switching...',
  'pagesD.workspaces.switch': 'Switch',
  'pagesD.workspaces.toast.switched': 'Switched to {name}',
  'pagesD.workspaces.toast.switchFailed': 'Failed to switch workspace',
  'pagesD.workspaces.toast.renamed': 'Workspace renamed',
  'pagesD.workspaces.toast.renameFailed': 'Could not rename workspace',
  'pagesD.workspaces.error.nameTooShort': 'Workspace name must be at least 2 characters.',
  'pagesD.workspaces.renameTitle': 'Rename Workspace',
  'pagesD.workspaces.renameDescription': 'Update the display name for this workspace.',
  'pagesD.workspaces.nameLabel': 'Workspace Name',
  'pagesD.workspaces.saving': 'Saving...',
  'pagesD.workspaces.saveName': 'Save Name',

  // ── Create workspace dialog ───────────────────────────────────────────────
  'pagesD.workspaceCreate.title': 'Create Workspace',
  'pagesD.workspaceCreate.description':
    'Set up an isolated workspace with its own services, release policies, and team permissions.',
  'pagesD.workspaceCreate.name': 'Workspace Name',
  'pagesD.workspaceCreate.namePlaceholder': 'e.g. Payments Platform',
  'pagesD.workspaceCreate.slug': 'Workspace Identifier (Slug)',
  'pagesD.workspaceCreate.previewLabel': 'Preview:',
  'pagesD.workspaceCreate.timezone': 'Default Timezone',
  'pagesD.workspaceCreate.creating': 'Creating...',
  'pagesD.workspaceCreate.submit': 'Create Workspace',
  'pagesD.workspaceCreate.error.nameTooShort': 'Workspace name must be at least 2 characters.',
  'pagesD.workspaceCreate.error.createFailed': 'Could not create workspace',
  'pagesD.workspaceCreate.toast.switched': 'Switched to {name}',

  // ── MCP tokens ────────────────────────────────────────────────────────────
  'pagesD.mcp.forbiddenTitle': 'Owner / AppSec Only',
  'pagesD.mcp.forbiddenDescription':
    'Scoped MCP tokens can only be managed by Workspace Owners or AppSec engineers.',
  'pagesD.mcp.title': 'MCP & API Tokens',
  'pagesD.mcp.subtitle':
    'Issue least-privilege, SHA-256 hashed tokens for Cursor, Claude Code, Codex, and OpenCode via the thin-wrapper MCP server.',
  'pagesD.mcp.create': 'Create MCP Token',
  'pagesD.mcp.listTitle': 'Scoped MCP Tokens',
  'pagesD.mcp.listDescription':
    'Plaintext tokens are shown once at creation and stored strictly as SHA-256 hashes.',
  'pagesD.mcp.col.name': 'Name',
  'pagesD.mcp.col.prefix': 'Prefix',
  'pagesD.mcp.col.scopes': 'Scopes',
  'pagesD.mcp.col.status': 'Status',
  'pagesD.mcp.col.expires': 'Expires At',
  'pagesD.mcp.col.lastUsed': 'Last Used',
  'pagesD.mcp.col.action': 'Action',
  'pagesD.mcp.loading': 'Loading tokens...',
  'pagesD.mcp.empty': 'No MCP tokens issued yet.',
  'pagesD.mcp.revoke': 'Revoke',
  'pagesD.mcp.never': 'Never',
  'pagesD.mcp.scope.read': 'Read KPIs, findings, SBOMs, and scan runs',
  'pagesD.mcp.scope.trigger': 'Trigger scan-only CI runs (never deploys)',
  'pagesD.mcp.scope.triage': 'Move findings to in_progress/resolved (no risk waiver)',
  'pagesD.mcp.error.nameRequired': 'Provide a token name and at least one scope.',
  'pagesD.mcp.error.createFailed': 'Failed to create MCP token',
  'pagesD.mcp.error.revokeFailed': 'Failed to revoke MCP token',
  'pagesD.mcp.toast.created': 'Scoped MCP token created. Copy it now, it will not be shown again.',
  'pagesD.mcp.toast.revoked': 'MCP token revoked immediately',
  'pagesD.mcp.toast.copied': 'Copied {label}',
  'pagesD.mcp.copyLabel.agentPrompt': 'Agent Master Prompt',
  'pagesD.mcp.copyLabel.token': 'MCP token',
  'pagesD.mcp.copyLabel.http': 'Streamable HTTP mcp.json',
  'pagesD.mcp.copyLabel.stdio': 'stdio mcp.json',
  'pagesD.mcp.dialog.title': 'Create Scoped MCP Token',
  'pagesD.mcp.dialog.descriptionCreated':
    'Copy your token and mcp.json configuration below. Plaintext will not be displayed again.',
  'pagesD.mcp.dialog.descriptionCreate':
    'Select least-privilege scopes and an expiration window for this IDE or AI agent.',
  'pagesD.mcp.dialog.tokenName': 'Token Name',
  'pagesD.mcp.dialog.tokenNamePlaceholder': 'e.g. cursor-local-dev',
  'pagesD.mcp.dialog.expiresIn': 'Expires In (days)',
  'pagesD.mcp.dialog.scopes': 'Allowed Scopes',
  'pagesD.mcp.dialog.creating': 'Creating...',
  'pagesD.mcp.dialog.generate': 'Generate Token',
  'pagesD.mcp.dialog.plaintext': 'Plaintext Token (Shown Once)',
  'pagesD.mcp.dialog.copyAria': 'Copy plaintext MCP token',
  'pagesD.mcp.dialog.quickConnect': 'Quick Connect Coding Agent',
  'pagesD.mcp.dialog.copyPrompt': 'Copy Agent Prompt',
  'pagesD.mcp.dialog.includeToken':
    'Include this one-time token in prompt (off by default; keep in local env only)',
  'pagesD.mcp.dialog.tabHttp': 'Streamable HTTP',
  'pagesD.mcp.dialog.tabStdio': 'stdio (Cursor / Claude Code / OpenCode)',
  'pagesD.mcp.dialog.copyHttp': 'Copy mcp.json (HTTP)',
  'pagesD.mcp.dialog.copyStdio': 'Copy mcp.json (stdio)',
  'pagesD.mcp.dialog.done': 'Done',

  // ── Connectors ────────────────────────────────────────────────────────────
  'pagesD.connectors.title': 'CI & SCM Connectors',
  'pagesD.connectors.subtitle':
    'Validate connector health or pull read-only metadata. To trigger a CI build or security scan, use Run Scan from Services or Scan Runs.',
  'pagesD.connectors.add': 'Add Connector',
  'pagesD.connectors.loading': 'Loading connectors...',
  'pagesD.connectors.loadingPermissions': 'Loading permissions...',
  'pagesD.connectors.empty.title': 'No CI Connectors Yet',
  'pagesD.connectors.empty.description':
    'Connect GitHub Actions, Jenkins, or GitLab CI to sync scan runs and receive signed webhooks.',
  'pagesD.connectors.lastSynced': 'Last Synced',
  'pagesD.connectors.lastWebhook': 'Last Webhook',
  'pagesD.connectors.never': 'Never',
  'pagesD.connectors.readOnly': 'Read-Only',
  'pagesD.connectors.testing': 'Testing...',
  'pagesD.connectors.test': 'Test Connection',
  'pagesD.connectors.syncing': 'Syncing...',
  'pagesD.connectors.syncNowCooldown': 'Sync Now ({seconds}s)',
  'pagesD.connectors.syncNow': 'Sync Now',
  'pagesD.connectors.queued': 'Just now (queued)',
  'pagesD.connectors.editAria': 'Edit connector',
  'pagesD.connectors.deleteAria': 'Delete connector',
  'pagesD.connectors.dialog.editTitle': 'Edit CI Connector',
  'pagesD.connectors.dialog.addTitle': 'Add CI Connector',
  'pagesD.connectors.dialog.editDescription':
    'Update connector metadata. Leave credentials blank to keep the existing encrypted secret.',
  'pagesD.connectors.dialog.addDescription':
    'Credentials are encrypted at rest with AES-256-GCM + tenant AAD and protected by the SSRF guard.',
  'pagesD.connectors.dialog.provider': 'Provider',
  'pagesD.connectors.dialog.displayName': 'Display Name',
  'pagesD.connectors.dialog.displayNamePlaceholder': 'e.g. Payments GitHub Actions',
  'pagesD.connectors.dialog.baseUrl': 'Base URL',
  'pagesD.connectors.dialog.repository': 'Repository (owner/repo)',
  'pagesD.connectors.dialog.workflow': 'Workflow ID / File',
  'pagesD.connectors.dialog.githubApp': 'GitHub App',
  'pagesD.connectors.dialog.pat': 'Fine-Grained PAT',
  'pagesD.connectors.dialog.appId': 'App ID',
  'pagesD.connectors.dialog.installationId': 'Installation ID',
  'pagesD.connectors.dialog.privateKey': 'Private Key PEM',
  'pagesD.connectors.dialog.rotateToken':
    'Rotate API Token (optional, leave blank to keep existing)',
  'pagesD.connectors.dialog.apiToken': 'API Token',
  'pagesD.connectors.dialog.tokenPlaceholderEdit': 'Leave blank to preserve current secret',
  'pagesD.connectors.dialog.tokenPlaceholderNew': 'github_pat_... / token',
  'pagesD.connectors.dialog.saving': 'Saving...',
  'pagesD.connectors.dialog.saveChanges': 'Save Changes',
  'pagesD.connectors.dialog.save': 'Save Connector',
  'pagesD.connectors.dialog.deleteTitle': 'Delete Connector?',
  'pagesD.connectors.dialog.deleteDescription':
    'Permanently remove "{name}" and its encrypted credentials from this workspace. Existing scan run history will remain intact.',
  'pagesD.connectors.dialog.deleting': 'Deleting...',
  'pagesD.connectors.dialog.delete': 'Delete Connector',
  'pagesD.connectors.error.requiredNameUrl': 'Fill in display name and base URL.',
  'pagesD.connectors.error.credentialsRequired':
    'Credentials are required when creating a connector.',
  'pagesD.connectors.error.save': 'Failed to save connector',
  'pagesD.connectors.error.delete': 'Failed to delete connector.',
  'pagesD.connectors.toast.updated': 'Connector updated.',
  'pagesD.connectors.toast.created': 'Connector created and encrypted with AES-256-GCM',
  'pagesD.connectors.toast.deleted': 'Connector deleted.',

  // ── Audit logs ────────────────────────────────────────────────────────────
  'pagesD.audit.title': 'Audit Logs',
  'pagesD.audit.badge': 'Immutable · Append-Only',
  'pagesD.audit.subtitle':
    'Tamper-evident record of triage decisions, policy mutations, SSO logins, and MCP agent activity.',
  'pagesD.audit.liveTail': 'Live Tail (15s)',
  'pagesD.audit.refresh': 'Refresh',
  'pagesD.audit.exportCsv': 'Export CSV',
  'pagesD.audit.exportJson': 'Export JSON',
  'pagesD.audit.filter.title': 'Filter Events',
  'pagesD.audit.filter.summary':
    'Showing {shown} of {total} loaded events (page offset {offset})',
  'pagesD.audit.filter.lastUpdated': 'last updated {time}',
  'pagesD.audit.filter.timeRangeAria': 'Time range filter',
  'pagesD.audit.filter.actionPlaceholder':
    'Filter by action (e.g. policy.updated, evidence_exported)',
  'pagesD.audit.filter.actorPlaceholder': 'Filter by actor (email or mcp_token:...)',
  'pagesD.audit.filter.allTime': 'All time',
  'pagesD.audit.filter.last24h': 'Last 24 hours',
  'pagesD.audit.filter.last7d': 'Last 7 days',
  'pagesD.audit.filter.last30d': 'Last 30 days',
  'pagesD.audit.loadingPermissions': 'Loading permissions...',
  'pagesD.audit.loading': 'Loading audit trail...',
  'pagesD.audit.error.load': 'Failed to load audit logs.',
  'pagesD.audit.empty': 'No audit events match the current filters.',
  'pagesD.audit.reason': 'Reason:',
  'pagesD.audit.prev': 'Previous Page',
  'pagesD.audit.next': 'Next Page',
  'pagesD.audit.offset': 'Offset {offset}'
} as const;
