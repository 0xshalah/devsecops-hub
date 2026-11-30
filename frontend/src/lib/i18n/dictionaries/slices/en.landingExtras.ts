/**
 * Landing page sub-components: interactive policy sandbox, architecture topology,
 * scroll manifesto and the sticky pipeline stack. Owned by the landingExtras slice.
 */
export const landingExtrasEn = {
  // ── Shared ───────────────────────────────────────────────────────────────
  'landingExtras.separator': '—',

  // ── Sandbox: policy gate controls ────────────────────────────────────────
  'landingExtras.sandbox.controls.title': 'Policy Gate Controls',
  'landingExtras.sandbox.controls.eval': '0ms client eval',
  'landingExtras.sandbox.preset.label': 'Release Scenario Preset',
  'landingExtras.sandbox.preset.active': 'ACTIVE',
  'landingExtras.sandbox.preset.load': 'LOAD',
  'landingExtras.sandbox.preset.zeroDay.label': 'Zero-Day KEV Exploit',
  'landingExtras.sandbox.preset.zeroDay.short': 'Zero-Day KEV',
  'landingExtras.sandbox.preset.clean.label': 'Production Release (Clean)',
  'landingExtras.sandbox.preset.clean.short': 'Production Clean',
  'landingExtras.sandbox.preset.unsigned.label': 'Unsigned Image Drift',
  'landingExtras.sandbox.preset.unsigned.short': 'Unsigned Drift',
  'landingExtras.sandbox.threshold.label': 'EPSS Risk Threshold',
  'landingExtras.sandbox.threshold.min': '0.10 (Strict)',
  'landingExtras.sandbox.threshold.mid': '0.50',
  'landingExtras.sandbox.threshold.max': '0.95 (Permissive)',
  'landingExtras.sandbox.toggle.kev.label': 'Block Active CISA KEV',
  'landingExtras.sandbox.toggle.kev.hint': 'Halt release on known exploited CVEs',
  'landingExtras.sandbox.toggle.cosign.label': 'Require Verified Cosign Digest',
  'landingExtras.sandbox.toggle.cosign.hint': 'Reject unsigned or mutable :latest tags',
  'landingExtras.sandbox.toggle.secrets.label': 'Block Hardcoded Secrets',
  'landingExtras.sandbox.toggle.secrets.hint': 'Fail gate when live tokens enter diffs',

  // ── Sandbox: live evaluation ─────────────────────────────────────────────
  'landingExtras.sandbox.verdict.live': 'LIVE EVALUATION',
  'landingExtras.sandbox.verdict.fail': 'FAIL · DEPLOY BLOCKED',
  'landingExtras.sandbox.verdict.pass': 'PASS · DIGEST APPROVED',
  'landingExtras.sandbox.tabs.aria': 'Control plane inspection views',
  'landingExtras.sandbox.tabs.gate': 'Policy Gate',
  'landingExtras.sandbox.tabs.sbom': 'SBOM & Cosign Digest',
  'landingExtras.sandbox.tabs.mcp': 'MCP Agent Tool Call',
  'landingExtras.sandbox.finding.rbvm': 'RBVM Score',
  'landingExtras.sandbox.finding.block': 'BLOCK',
  'landingExtras.sandbox.finding.allow': 'ALLOW',
  'landingExtras.sandbox.finding.note.kevActive': 'Active exploitation in CISA KEV',
  'landingExtras.sandbox.finding.note.backdoor': 'Backdoor signature in container layer',
  'landingExtras.sandbox.finding.note.upgraded': 'Upgraded beyond affected semver range',
  'landingExtras.sandbox.finding.note.rebuilt': 'Rebuilt from pinned distroless digest',
  'landingExtras.sandbox.finding.note.lockfile': 'Dependency updated in lockfile',
  'landingExtras.sandbox.finding.note.baseLayerEpss': 'Base layer exceeds strict EPSS thresholds',
  'landingExtras.sandbox.cosign.title': 'Cosign Sigstore Bundle status',
  'landingExtras.sandbox.cosign.verified': 'VERIFIED',
  'landingExtras.sandbox.cosign.missing': 'MISSING ATTESTATION',
  'landingExtras.sandbox.cosign.note.unsigned': 'Missing Cosign bundle & Rekor log entry',
  'landingExtras.sandbox.secrets.none': '0 secrets detected in diff',
  'landingExtras.sandbox.secrets.live': '1 live credential token in .env.staging',
  'landingExtras.sandbox.reason.cosign': 'Unverified Cosign digest',
  'landingExtras.sandbox.reason.secret': 'Hardcoded secret in diff',

  // ── Sandbox: artifact graph tab ──────────────────────────────────────────
  'landingExtras.sandbox.sbom.graph': 'CYCLONEDX 1.6 / SPDX 2.3 ARTIFACT GRAPH',
  'landingExtras.sandbox.sbom.pinnedDigest': 'Pinned Digest',
  'landingExtras.sandbox.sbom.sigstore': 'Sigstore Bundle',
  'landingExtras.sandbox.sbom.packages': 'Indexed Packages',
  'landingExtras.sandbox.sbom.purls': '418 PURLs',
  'landingExtras.sandbox.sbom.blastRadius': 'Zero-Day Blast Radius',
  'landingExtras.sandbox.sbom.help':
    'Query any PURL or CVE across all microservices in one pass and export SHA-256 verified Markdown or PDF audit evidence.',

  // ── Sandbox: MCP tab ─────────────────────────────────────────────────────
  'landingExtras.sandbox.mcp.title': 'THIN-WRAPPER MCP TOOL CALL',
  'landingExtras.sandbox.mcp.note':
    'AI coding agents query posture and propose fixes via scoped tokens—never bypassing Segregation of Duties.',

  // ── Sandbox: footer summary + metrics ────────────────────────────────────
  'landingExtras.sandbox.summary.fail': 'Exit code 1 — {count} policy rule(s) breached',
  'landingExtras.sandbox.summary.pass':
    'Exit code 0 — All fail-closed release criteria satisfied',
  'landingExtras.sandbox.summary.peak': 'Peak RBVM:',
  'landingExtras.sandbox.metric.rbac.label': 'Built-in RBAC Roles',
  'landingExtras.sandbox.metric.rbac.sub': 'Owner, AppSec, Dev, Auditor',
  'landingExtras.sandbox.metric.asvs.label': 'Continuous Assurance',
  'landingExtras.sandbox.metric.asvs.sub': 'Fail-closed SoD & tenant tests',
  'landingExtras.sandbox.metric.hmac.label': 'Signed CI Ingestion',
  'landingExtras.sandbox.metric.hmac.sub': '5-min anti-replay verification',
  'landingExtras.sandbox.metric.writes.label': 'Direct Client DB Writes',
  'landingExtras.sandbox.metric.writes.sub': 'Audited control plane boundary',

  // ── Architecture: header + trust boundaries ──────────────────────────────
  'landingExtras.architecture.kicker': 'SECURITY ARCHITECTURE',
  'landingExtras.architecture.title.before': 'Layered tenant isolation,',
  'landingExtras.architecture.title.highlight': 'zero client bypass',
  'landingExtras.architecture.boundary1.badge': 'TRUST BOUNDARY 01',
  'landingExtras.architecture.boundary1.title': 'Zero-Trust Tenant Isolation',
  'landingExtras.architecture.boundary1.body':
    'Server-managed HttpOnly sessions paired with database-enforced Row-Level Security. Direct client writes are disabled so every state change flows through an audited control plane.',
  'landingExtras.architecture.boundary2.badge': 'TRUST BOUNDARY 02',
  'landingExtras.architecture.boundary2.title': 'Egress Guard',
  'landingExtras.architecture.boundary2.body':
    'Every webhook and CI connector URL undergoes DNS-aware SSRF validation with strict redirect blocking. Credentials are encrypted at rest with authenticated AES-256-GCM and masked across all responses.',
  'landingExtras.architecture.boundary3.badge': 'TRUST BOUNDARY 03',
  'landingExtras.architecture.boundary3.title': 'Continuous ASVS v5.0 Assurance',
  'landingExtras.architecture.boundary3.body':
    'Continuously verified against OWASP ASVS v5.0 controls—enforcing Segregation of Duties, strict cross-tenant isolation, safe artifact handling, and immutable audit trails.',

  // ── Architecture: topology panel ─────────────────────────────────────────
  'landingExtras.architecture.topology.kicker': 'Interactive Trust-Boundary Topology',
  'landingExtras.architecture.topology.help':
    'Select any node to inspect its cryptographic boundary and OWASP ASVS v5.0 enforcement.',
  'landingExtras.architecture.topology.badge': 'ZERO CLIENT BYPASS',
  'landingExtras.architecture.topology.active': 'ACTIVE',
  'landingExtras.architecture.topology.guarantees': 'Enforced Security Guarantees',

  // ── Architecture: topology nodes ─────────────────────────────────────────
  'landingExtras.architecture.node.ci.title': 'CI/CD Pipelines & Scanners',
  'landingExtras.architecture.node.ci.short': 'CI / Scanners',
  'landingExtras.architecture.node.ci.badge': 'HMAC-256 + Anti-Replay',
  'landingExtras.architecture.node.ci.summary':
    'GitHub Actions and Jenkins push SARIF 2.1.0, CycloneDX/SPDX SBOMs, and Cosign v3 bundles signed with cryptographic timestamps and delivery deduplication.',
  'landingExtras.architecture.node.ci.g1':
    'Idempotent pipeline ingestion prevents duplicate findings on CI retries',
  'landingExtras.architecture.node.ci.g2':
    'Strict immutable sha256 digest enforcement (mutable :latest tags rejected)',
  'landingExtras.architecture.node.ci.g3':
    'Fail-closed gate halts release if the control plane is unreachable',
  'landingExtras.architecture.node.control.title': 'Audited Security Control Plane',
  'landingExtras.architecture.node.control.short': 'Security Control Plane',
  'landingExtras.architecture.node.control.badge': 'Zero-Trust Enforcement',
  'landingExtras.architecture.node.control.summary':
    'Single enforcement boundary for every mutation and sensitive read: server-verified sessions, granular role policies, egress SSRF validation, and authenticated encryption.',
  'landingExtras.architecture.node.control.g1':
    'Strict cross-tenant isolation across every API resource',
  'landingExtras.architecture.node.control.g2':
    'DNS-aware egress guard blocks private metadata networks & redirects',
  'landingExtras.architecture.node.control.g3':
    'Atomic immutable audit entries recorded on every state transition',
  'landingExtras.architecture.node.db.title': 'Database RLS & Private Artifact Vault',
  'landingExtras.architecture.node.db.short': 'Database RLS + Vault',
  'landingExtras.architecture.node.db.badge': 'Zero Direct Client Writes',
  'landingExtras.architecture.node.db.summary':
    'Database-enforced Row-Level Security across all tenant records, read-only live run streams, and private compressed SARIF/SBOM artifact storage.',
  'landingExtras.architecture.node.db.g1':
    'Direct client writes disabled at the database permission layer',
  'landingExtras.architecture.node.db.g2':
    'Encrypted credentials & signing keys isolated strictly server-side',
  'landingExtras.architecture.node.db.g3':
    'Hardened attachment download headers with SHA-256 integrity checks',
  'landingExtras.architecture.node.mcp.title': 'Thin-Wrapper MCP AI Agents',
  'landingExtras.architecture.node.mcp.short': 'MCP AI Agents',
  'landingExtras.architecture.node.mcp.badge': 'Zero Data-Layer Bypass',
  'landingExtras.architecture.node.mcp.summary':
    'Cursor, Claude Code, and OpenCode connect over Streamable HTTP or stdio using hashed, least-privilege scoped tokens routed strictly through the control plane.',
  'landingExtras.architecture.node.mcp.g1': 'Zero direct database credentials or raw SQL access',
  'landingExtras.architecture.node.mcp.g2':
    'Segregation of Duties prevents agents from approving risk waivers',
  'landingExtras.architecture.node.mcp.g3':
    'Instant token revocation with full per-token audit attribution',

  // ── Architecture: RBAC matrix ────────────────────────────────────────────
  'landingExtras.architecture.rbac.kicker': 'Role-Based Segregation of Duties',
  'landingExtras.architecture.rbac.aria': 'Workspace RBAC roles',
  'landingExtras.architecture.rbac.scope.owner':
    'Full workspace governance, security guardrails & membership control',
  'landingExtras.architecture.rbac.scope.appsec':
    'Policy gates, risk triage, supply chain & alert routing',
  'landingExtras.architecture.rbac.scope.developer':
    'Remediation workflow & scan-only pipeline triggers',
  'landingExtras.architecture.rbac.scope.auditor':
    'Strict read-only inspection & compliance evidence export',
  'landingExtras.architecture.rbac.action.approveRisk':
    'Approve Risk Acceptance & False Positive',
  'landingExtras.architecture.rbac.action.egress': 'Modify Egress Allowlist & Retention',
  'landingExtras.architecture.rbac.action.exportEvidence': 'Export Audit Evidence (MD / PDF)',
  'landingExtras.architecture.rbac.action.mcpTokens': 'Issue & Revoke Scoped MCP Tokens',
  'landingExtras.architecture.rbac.action.moveFinding': 'Move Finding to In Progress / Resolved',
  'landingExtras.architecture.rbac.action.approveRiskSod':
    'Approve Risk Acceptance (SoD Guard)',
  'landingExtras.architecture.rbac.action.connectors': 'Manage Workspace Connectors & Logs',
  'landingExtras.architecture.rbac.action.readFindings':
    'Read Findings, SBOMs, Cosign & Audit Logs',
  'landingExtras.architecture.rbac.action.triage': 'Triage Findings or Mutate Policies',
  'landingExtras.architecture.rbac.action.ingest': 'Ingest Artifacts or Trigger CI Scans',
  'landingExtras.architecture.rbac.allowed': 'ALLOWED',
  'landingExtras.architecture.rbac.denied': 'DENIED BY POLICY',

  // ── Manifesto ────────────────────────────────────────────────────────────
  'landingExtras.manifesto.kicker': 'WHY RISK-BASED CONTROL PLANE',
  'landingExtras.manifesto.word.security': 'Security',
  'landingExtras.manifesto.word.teams': 'teams',
  'landingExtras.manifesto.word.drown': 'drown',
  'landingExtras.manifesto.word.in': 'in',
  'landingExtras.manifesto.word.flat': 'flat',
  'landingExtras.manifesto.word.cvss': 'CVSS',
  'landingExtras.manifesto.word.alerts': 'alerts.',
  'landingExtras.manifesto.word.brand': 'DevSecOps',
  'landingExtras.manifesto.word.brandHub': 'Hub',
  'landingExtras.manifesto.word.correlates': 'correlates',
  'landingExtras.manifesto.word.sarif': 'SARIF 2.1.0,',
  'landingExtras.manifesto.word.epss': 'FIRST EPSS,',
  'landingExtras.manifesto.word.kev': 'CISA KEV,',
  'landingExtras.manifesto.word.and': 'and',
  'landingExtras.manifesto.word.immutable': 'immutable',
  'landingExtras.manifesto.word.cosign': 'Cosign digests',
  'landingExtras.manifesto.word.so': 'so',
  'landingExtras.manifesto.word.only': 'only',
  'landingExtras.manifesto.word.exploitPaths': 'real exploit paths',
  'landingExtras.manifesto.word.block': 'block',
  'landingExtras.manifesto.word.production': 'production.',

  // ── Pipeline stack ───────────────────────────────────────────────────────
  'landingExtras.pipeline.kicker': 'PIPELINE CHOREOGRAPHY',
  'landingExtras.pipeline.title': 'Four stages from commit to verified deploy.',
  'landingExtras.pipeline.body':
    'Scroll through the exact trust chain enforced on every pull request and release.',
  'landingExtras.pipeline.stage': 'Stage',
  'landingExtras.pipeline.stage1.tag': 'SARIF 2.1.0 + HMAC',
  'landingExtras.pipeline.stage1.title': 'Signed CI Ingestion with 4-Tuple Idempotency',
  'landingExtras.pipeline.stage1.body':
    'GitHub Actions and Jenkins push Semgrep & Trivy SARIF payloads signed with HMAC-SHA256 and 5-minute anti-replay timestamps. Duplicate CI retries never inflate finding counts.',
  'landingExtras.pipeline.stage1.meta': 'POST /api/v1/ingest/sarif  ·  Private gzip archive',
  'landingExtras.pipeline.stage2.tag': 'FIRST EPSS + CISA KEV',
  'landingExtras.pipeline.stage2.title': 'Composite RBVM Prioritization & Honest MTTR',
  'landingExtras.pipeline.stage2.body':
    'Every finding is enriched against threat-intel feeds and weighted by service exposure. Persistent first-seen timestamps keep MTTR accurate across rescans.',
  'landingExtras.pipeline.stage2.meta': 'CVSS 35% + EPSS 30% + KEV 25% + Exposure 15%',
  'landingExtras.pipeline.stage3.tag': 'FAIL-CLOSED VERDICT',
  'landingExtras.pipeline.stage3.title': 'Central Policy Gate Blocks Exploit Paths',
  'landingExtras.pipeline.stage3.body':
    'Un-triaged KEV findings, hardcoded secrets, or unreachable control planes immediately return FAIL (exit 1). Risk acceptances require AppSec/Owner SoD approval with expiry caps.',
  'landingExtras.pipeline.stage3.meta': 'Segregation of Duties  ·  Immutable Audit Trail',
  'landingExtras.pipeline.stage4.tag': 'SUPPLY CHAIN + EVIDENCE',
  'landingExtras.pipeline.stage4.title': 'Cosign v3 Digests, SBOM Search & One-Click PDF',
  'landingExtras.pipeline.stage4.body':
    'Pin production deploys to immutable sha256 digests, trace new CVEs across every microservice SBOM in one query, and export SHA-256 verified Markdown or PDF audit packages.',
  'landingExtras.pipeline.stage4.meta': 'CycloneDX 1.6  ·  SPDX 2.3  ·  Sigstore Rekor'
} as const;
