export const DOC_GROUPS = ['core', 'platform', 'operations', 'capstone'] as const;
export type DocGroup = (typeof DOC_GROUPS)[number];

export const DOC_STATUSES = ['implemented', 'local', 'partial', 'blocked'] as const;
export type DocStatus = (typeof DOC_STATUSES)[number];

export interface DocManifestEntry {
  slug: string;
  group: DocGroup;
  order: number;
  status: DocStatus;
  enSource: string;
  idSource: string;
  evidence: readonly string[];
  showAgentCard?: boolean;
  lastVerifiedCommit: string;
}

export const DOCS_MANIFEST: readonly DocManifestEntry[] = [
  // Core (8)
  {
    slug: 'introduction',
    group: 'core',
    order: 1,
    status: 'implemented',
    enSource: 'docs/public/en/introduction.md',
    idSource: 'docs/public/id/introduction.md',
    evidence: ['docs/capstone/architecture.md', 'docs/security/asvs-5-mapping.md'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'architecture',
    group: 'core',
    order: 2,
    status: 'implemented',
    enSource: 'docs/public/en/architecture.md',
    idSource: 'docs/public/id/architecture.md',
    evidence: ['docs/capstone/architecture.md', 'docs/security/threat-model.md'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'quickstart',
    group: 'core',
    order: 3,
    status: 'implemented',
    enSource: 'docs/public/en/quickstart.md',
    idSource: 'docs/public/id/quickstart.md',
    evidence: ['docker-compose.yml', 'compose.staging.yml', 'docs/runbooks/release.md'],
    lastVerifiedCommit: '66c1efa'
  },
  {
    slug: 'connect-coding-agent',
    group: 'core',
    order: 4,
    status: 'implemented',
    enSource: 'docs/public/en/connect-coding-agent.md',
    idSource: 'docs/public/id/connect-coding-agent.md',
    evidence: ['mcp/server.py', 'backend/app/routes/mcp_tokens.py'],
    showAgentCard: true,
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'ci-policy-gate',
    group: 'core',
    order: 5,
    status: 'implemented',
    enSource: 'docs/public/en/ci-policy-gate.md',
    idSource: 'docs/public/id/ci-policy-gate.md',
    evidence: ['Jenkinsfile', 'backend/app/main.py', 'scripts/ci/push-sca.mjs'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'sarif-sbom-cosign',
    group: 'core',
    order: 6,
    status: 'partial',
    enSource: 'docs/public/en/sarif-sbom-cosign.md',
    idSource: 'docs/public/id/sarif-sbom-cosign.md',
    evidence: ['backend/app/routes/sbom.py', 'backend/app/routes/attestations.py', 'scripts/build_release_artifact.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'rbvm-policy-gates',
    group: 'core',
    order: 7,
    status: 'implemented',
    enSource: 'docs/public/en/rbvm-policy-gates.md',
    idSource: 'docs/public/id/rbvm-policy-gates.md',
    evidence: ['backend/app/routes/findings.py', 'backend/app/routes/metrics.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'rbac-audit-evidence',
    group: 'core',
    order: 8,
    status: 'implemented',
    enSource: 'docs/public/en/rbac-audit-evidence.md',
    idSource: 'docs/public/id/rbac-audit-evidence.md',
    evidence: ['backend/app/core/rbac.py', 'backend/app/routes/roles.py', 'backend/app/routes/evidence.py'],
    lastVerifiedCommit: '510f572'
  },

  // Platform (13)
  {
    slug: 'observability',
    group: 'platform',
    order: 9,
    status: 'implemented',
    enSource: 'docs/public/en/observability.md',
    idSource: 'docs/public/id/observability.md',
    evidence: ['docs/runbooks/observability.md', 'backend/app/routes/observability.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'backup-dr',
    group: 'platform',
    order: 10,
    status: 'local',
    enSource: 'docs/public/en/backup-dr.md',
    idSource: 'docs/public/id/backup-dr.md',
    evidence: ['docs/runbooks/backup-restore.md', 'docs/runbooks/dr-game-day.md'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'performance',
    group: 'platform',
    order: 11,
    status: 'implemented',
    enSource: 'docs/public/en/performance.md',
    idSource: 'docs/public/id/performance.md',
    evidence: ['docs/runbooks/performance.md', 'backend/tests/test_query_budgets.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'identity-mfa-scim',
    group: 'platform',
    order: 12,
    status: 'implemented',
    enSource: 'docs/public/en/identity-mfa-scim.md',
    idSource: 'docs/public/id/identity-mfa-scim.md',
    evidence: ['backend/app/routes/mfa.py', 'backend/app/routes/scim.py', 'backend/app/routes/service_accounts.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'data-governance',
    group: 'platform',
    order: 13,
    status: 'implemented',
    enSource: 'docs/public/en/data-governance.md',
    idSource: 'docs/public/id/data-governance.md',
    evidence: ['docs/compliance/data-inventory.md', 'backend/app/routes/dsar.py', 'backend/app/routes/platform.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'integrations',
    group: 'platform',
    order: 14,
    status: 'implemented',
    enSource: 'docs/public/en/integrations.md',
    idSource: 'docs/public/id/integrations.md',
    evidence: ['backend/app/routes/connector_ops.py', 'backend/app/routes/webhook_deliveries.py', 'backend/app/routes/webhooks.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'release-deploy',
    group: 'platform',
    order: 15,
    status: 'implemented',
    enSource: 'docs/public/en/release-deploy.md',
    idSource: 'docs/public/id/release-deploy.md',
    evidence: ['docs/runbooks/release.md', 'backend/app/routes/release_ops.py', 'backend/app/routes/feature_flags.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'platform-entitlements',
    group: 'platform',
    order: 16,
    status: 'implemented',
    enSource: 'docs/public/en/platform-entitlements.md',
    idSource: 'docs/public/id/platform-entitlements.md',
    evidence: ['backend/app/routes/platform.py', 'backend/app/routes/workspaces.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'api-sdk',
    group: 'platform',
    order: 17,
    status: 'implemented',
    enSource: 'docs/public/en/api-sdk.md',
    idSource: 'docs/public/id/api-sdk.md',
    evidence: ['docs/api/versioning.md', 'backend/app/main.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'ai-mcp-governance',
    group: 'platform',
    order: 18,
    status: 'implemented',
    enSource: 'docs/public/en/ai-mcp-governance.md',
    idSource: 'docs/public/id/ai-mcp-governance.md',
    evidence: ['mcp/server.py', 'backend/app/core/auth.py', 'backend/app/core/rbac.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'security-assurance',
    group: 'platform',
    order: 19,
    status: 'implemented',
    enSource: 'docs/public/en/security-assurance.md',
    idSource: 'docs/public/id/security-assurance.md',
    evidence: ['docs/security/asvs-5-mapping.md', 'docs/security/threat-model.md'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'accessibility',
    group: 'platform',
    order: 20,
    status: 'partial',
    enSource: 'docs/public/en/accessibility.md',
    idSource: 'docs/public/id/accessibility.md',
    evidence: ['docs/runbooks/accessibility.md'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'commercial',
    group: 'platform',
    order: 21,
    status: 'partial',
    enSource: 'docs/public/en/commercial.md',
    idSource: 'docs/public/id/commercial.md',
    evidence: ['backend/app/routes/platform.py', 'docs/runbooks/performance.md'],
    lastVerifiedCommit: '510f572'
  },

  // Operations (6)
  {
    slug: 'runbooks-observability',
    group: 'operations',
    order: 22,
    status: 'implemented',
    enSource: 'docs/public/en/runbooks-observability.md',
    idSource: 'docs/public/id/runbooks-observability.md',
    evidence: ['docs/runbooks/observability.md', 'docs/runbooks/slo.md'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'runbooks-backup-restore',
    group: 'operations',
    order: 23,
    status: 'local',
    enSource: 'docs/public/en/runbooks-backup-restore.md',
    idSource: 'docs/public/id/runbooks-backup-restore.md',
    evidence: ['docs/runbooks/backup-restore.md', 'scripts/backup_postgres.sh', 'scripts/restore_postgres.sh'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'runbooks-release',
    group: 'operations',
    order: 24,
    status: 'implemented',
    enSource: 'docs/public/en/runbooks-release.md',
    idSource: 'docs/public/id/runbooks-release.md',
    evidence: ['docs/runbooks/release.md', 'scripts/deploy_release.py', 'scripts/rollback_release.py'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'runbooks-performance',
    group: 'operations',
    order: 25,
    status: 'implemented',
    enSource: 'docs/public/en/runbooks-performance.md',
    idSource: 'docs/public/id/runbooks-performance.md',
    evidence: ['docs/runbooks/performance.md', 'scripts/perf_100k_bench.sh'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'runbooks-dr-game-day',
    group: 'operations',
    order: 26,
    status: 'local',
    enSource: 'docs/public/en/runbooks-dr-game-day.md',
    idSource: 'docs/public/id/runbooks-dr-game-day.md',
    evidence: ['docs/runbooks/dr-game-day.md', 'scripts/dr_drill.sh'],
    lastVerifiedCommit: '510f572'
  },
  {
    slug: 'runbooks-migration-policy',
    group: 'operations',
    order: 27,
    status: 'implemented',
    enSource: 'docs/public/en/runbooks-migration-policy.md',
    idSource: 'docs/public/id/runbooks-migration-policy.md',
    evidence: ['docs/runbooks/migration-policy.md', 'scripts/migration_dry_run.sh', 'ops/migrations-checksums.json'],
    lastVerifiedCommit: '510f572'
  },

  // Capstone (1)
  {
    slug: 'capstone-pipeline',
    group: 'capstone',
    order: 28,
    status: 'implemented',
    enSource: 'docs/public/en/capstone-pipeline.md',
    idSource: 'docs/public/id/capstone-pipeline.md',
    evidence: ['Jenkinsfile', 'compose.staging.yml', 'docs/capstone/architecture.md'],
    lastVerifiedCommit: '510f572'
  }
] as const;

export const DOCS_MANIFEST_BY_SLUG: Record<string, DocManifestEntry> = Object.fromEntries(
  DOCS_MANIFEST.map((entry) => [entry.slug, entry])
);
