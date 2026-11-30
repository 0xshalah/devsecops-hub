export const pagesCEn = {
  // ── Shared ────────────────────────────────────────────────────────────────
  'pagesC.common.loadingPermissions': 'Loading permissions...',

  // ── Supply Chain & SBOM: header, tabs ─────────────────────────────────────
  'pagesC.supplyChain.title': 'Supply Chain & SBOM',
  'pagesC.supplyChain.description':
    'Cross-service CVE/package search, CycloneDX & SPDX inventory, and Cosign digest verification.',
  'pagesC.supplyChain.actions.uploadSbom': 'Upload SBOM',
  'pagesC.supplyChain.actions.recordAttestation': 'Record Attestation',
  'pagesC.supplyChain.tabs.search': 'Cross-Service CVE & Package Search',
  'pagesC.supplyChain.tabs.inventory': 'SBOM Inventory ({count})',
  'pagesC.supplyChain.tabs.attestations': 'Cosign Attestations ({count})',

  // ── Supply Chain: cross-service search ────────────────────────────────────
  'pagesC.supplyChain.search.title': 'Search Across Microservices',
  'pagesC.supplyChain.search.description':
    'Query by CVE ID, package name, or PURL to locate impacted services and artifact digests.',
  'pagesC.supplyChain.search.placeholder': 'CVE-2026-... or pkg:npm/lodash',
  'pagesC.supplyChain.search.ecosystemAria': 'Filter by ecosystem',
  'pagesC.supplyChain.search.allEcosystems': 'All Ecosystems',
  'pagesC.supplyChain.search.kevOnly': 'KEV Only',
  'pagesC.supplyChain.search.searching': 'Searching...',
  'pagesC.supplyChain.search.submit': 'Search',
  'pagesC.supplyChain.search.empty': 'No matching SBOM components or CVE correlations found.',
  'pagesC.supplyChain.table.service': 'Service',
  'pagesC.supplyChain.table.package': 'Package / Component',
  'pagesC.supplyChain.table.ecosystemLicense': 'Ecosystem & License',
  'pagesC.supplyChain.table.artifactDigest': 'Artifact Digest',
  'pagesC.supplyChain.table.riskIntel': 'Risk Intel',
  'pagesC.supplyChain.table.findings': 'Findings',
  'pagesC.supplyChain.table.licenseUnknown': 'Unknown',
  'pagesC.supplyChain.table.drillDown': 'Drill down',

  // ── Supply Chain: SBOM inventory tab ──────────────────────────────────────
  'pagesC.supplyChain.inventory.title': 'Ingested SBOM Documents',
  'pagesC.supplyChain.inventory.description':
    'Click any SBOM document to inspect its parsed components and license expressions.',
  'pagesC.supplyChain.inventory.format': 'Format',
  'pagesC.supplyChain.inventory.tool': 'Generator Tool',
  'pagesC.supplyChain.inventory.components': 'Components',
  'pagesC.supplyChain.inventory.digest': 'Artifact Digest',
  'pagesC.supplyChain.inventory.ingested': 'Ingested',
  'pagesC.supplyChain.inventory.loading': 'Loading SBOM inventory...',
  'pagesC.supplyChain.inventory.empty': 'No SBOM documents ingested yet.',

  // ── Supply Chain: Cosign attestations tab ─────────────────────────────────
  'pagesC.supplyChain.attestations.title': 'Cosign & Sigstore Digest Viewer',
  'pagesC.supplyChain.attestations.description':
    'Immutable container digests bound to Fulcio signer identities, OIDC issuers, and Rekor transparency logs.',
  'pagesC.supplyChain.attestations.kpi.verified': 'Verified Digests',
  'pagesC.supplyChain.attestations.kpi.failed': 'Failed Verification',
  'pagesC.supplyChain.attestations.kpi.unverified': 'Unsigned / Unverified',
  'pagesC.supplyChain.attestations.loading': 'Loading Cosign attestations...',
  'pagesC.supplyChain.attestations.empty': 'No Cosign attestations recorded yet.',
  'pagesC.supplyChain.attestations.status.verified': 'Verified',
  'pagesC.supplyChain.attestations.status.failed': 'Failed',
  'pagesC.supplyChain.attestations.signer': 'Signer:',
  'pagesC.supplyChain.attestations.oidcIssuer': 'OIDC Issuer:',
  'pagesC.supplyChain.attestations.badgeProvenance': 'SLSA Provenance',
  'pagesC.supplyChain.attestations.badgeSbomAttestation': 'SBOM Attestation',

  // ── Supply Chain: upload SBOM dialog ──────────────────────────────────────
  'pagesC.supplyChain.upload.title': 'Upload SBOM (CycloneDX / SPDX)',
  'pagesC.supplyChain.upload.description':
    'Upload a CycloneDX 1.4-1.7 or SPDX 2.3 JSON file (max 18 MB) to index components.',
  'pagesC.supplyChain.upload.digestLabel': 'Artifact Digest (optional)',
  'pagesC.supplyChain.upload.fileLabel': 'SBOM JSON File',
  'pagesC.supplyChain.upload.uploading': 'Uploading...',
  'pagesC.supplyChain.upload.submit': 'Ingest SBOM',
  'pagesC.supplyChain.form.service': 'Service',
  'pagesC.supplyChain.form.servicePlaceholder': 'Service ID or name',

  // ── Supply Chain: record attestation dialog ───────────────────────────────
  'pagesC.supplyChain.attestationDialog.title': 'Record Cosign Attestation',
  'pagesC.supplyChain.attestationDialog.description':
    'Register an immutable container image digest and Sigstore verification record.',
  'pagesC.supplyChain.attestationDialog.statusLabel': 'Verification Status',
  'pagesC.supplyChain.attestationDialog.statusVerified': 'Verified',
  'pagesC.supplyChain.attestationDialog.statusFailed': 'Failed',
  'pagesC.supplyChain.attestationDialog.statusUnverified': 'Unverified',
  'pagesC.supplyChain.attestationDialog.statusUnsigned': 'Unsigned',
  'pagesC.supplyChain.attestationDialog.imageRef': 'Image Reference',
  'pagesC.supplyChain.attestationDialog.imageDigest': 'Image Digest (sha256:...)',
  'pagesC.supplyChain.attestationDialog.digestPlaceholder': 'sha256:<64 hex chars>',
  'pagesC.supplyChain.attestationDialog.signerIdentity': 'Signer Identity',
  'pagesC.supplyChain.attestationDialog.rekorIndex': 'Rekor Log Index (optional)',
  'pagesC.supplyChain.attestationDialog.oidcIssuer': 'OIDC Issuer',
  'pagesC.supplyChain.attestationDialog.recording': 'Recording...',

  // ── Supply Chain: SBOM detail sheet ──────────────────────────────────────
  'pagesC.supplyChain.sheet.loading': 'Loading SBOM...',
  'pagesC.supplyChain.sheet.summary': '{count} components | Digest: {digest}',
  'pagesC.supplyChain.sheet.fetching': 'Fetching component list...',

  // ── Supply Chain: copy labels + toasts ───────────────────────────────────
  'pagesC.supplyChain.copy.digest': 'digest',
  'pagesC.supplyChain.copy.artifactDigest': 'artifact digest',
  'pagesC.supplyChain.copy.imageDigest': 'image digest',
  'pagesC.supplyChain.toast.copied': 'Copied {label}',
  'pagesC.supplyChain.toast.fileTooLarge': 'SBOM file exceeds the 18 MB upload limit.',
  'pagesC.supplyChain.toast.digestInvalid': 'Artifact digest must match sha256:<64 hex chars>.',
  'pagesC.supplyChain.toast.invalidJson': 'Selected file is not valid JSON.',
  'pagesC.supplyChain.toast.invalidFormat':
    'SBOM must be CycloneDX (bomFormat: CycloneDX) or SPDX 2.x (spdxVersion: SPDX-2.*).',
  'pagesC.supplyChain.toast.ingestFailed': 'Failed to ingest SBOM.',
  'pagesC.supplyChain.toast.ingestSuccess': 'SBOM ingested ({count} component(s) indexed).',
  'pagesC.supplyChain.toast.imageDigestInvalid':
    'Image digest must strictly match sha256:<64 hex chars>.',
  'pagesC.supplyChain.toast.rekorInvalid': 'Rekor log index must be a non-negative integer.',
  'pagesC.supplyChain.toast.recordFailed': 'Failed to record attestation.',
  'pagesC.supplyChain.toast.recordSuccess': 'Cosign attestation recorded.',

  // ── Policy Gates ─────────────────────────────────────────────────────────
  'pagesC.policyGates.title': 'Policy Gates',
  'pagesC.policyGates.description':
    'Fail-closed CI/CD release rules evaluated on every SARIF scan and supply-chain attestation.',
  'pagesC.policyGates.readOnly': 'Read-Only',
  'pagesC.policyGates.actions.create': 'New Policy Gate',
  'pagesC.policyGates.form.titleEdit': 'Edit Policy Gate',
  'pagesC.policyGates.form.titleCreate': 'Create Policy Gate',
  'pagesC.policyGates.form.description':
    'Configure fail-closed enforcement thresholds for your workspace pipelines.',
  'pagesC.policyGates.form.name': 'Gate Name',
  'pagesC.policyGates.form.namePlaceholder': 'Production Fail-Closed Gate',
  'pagesC.policyGates.form.epssThreshold': 'EPSS Risk Threshold (0.05 - 0.99)',
  'pagesC.policyGates.form.severityThreshold': 'Severity Threshold',
  'pagesC.policyGates.form.severityCritical': 'Critical only',
  'pagesC.policyGates.form.severityHigh': 'High & Critical',
  'pagesC.policyGates.form.severityMedium': 'Medium & above',
  'pagesC.policyGates.form.failClosed': 'Fail-Closed Mode',
  'pagesC.policyGates.form.blockKev': 'Block Active CISA KEV',
  'pagesC.policyGates.form.blockSecrets': 'Block Hardcoded Secrets',
  'pagesC.policyGates.form.saving': 'Saving...',
  'pagesC.policyGates.form.saveChanges': 'Save Changes',
  'pagesC.policyGates.form.submitCreate': 'Create Policy Gate',
  'pagesC.policyGates.loading': 'Loading policy gates...',
  'pagesC.policyGates.empty.title': 'No policy gates configured yet.',
  'pagesC.policyGates.empty.body':
    'Create a fail-closed policy gate to block KEV exploits, secrets, and high-EPSS risks.',
  'pagesC.policyGates.card.unnamed': 'Unnamed Gate',
  'pagesC.policyGates.card.active': 'Active',
  'pagesC.policyGates.card.disabled': 'Disabled',
  'pagesC.policyGates.card.failClosed': 'Fail-Closed',
  'pagesC.policyGates.card.warnOnly': 'Warn-Only',
  'pagesC.policyGates.card.editAria': 'Edit policy',
  'pagesC.policyGates.card.confirmDelete': 'Confirm',
  'pagesC.policyGates.card.deleteAria': 'Delete policy',
  'pagesC.policyGates.card.epssThreshold': 'EPSS Threshold:',
  'pagesC.policyGates.card.severity': 'Severity:',
  'pagesC.policyGates.card.kev': 'CISA KEV:',
  'pagesC.policyGates.card.secrets': 'Secrets:',
  'pagesC.policyGates.card.enabled': 'Enabled',
  'pagesC.policyGates.error.load': 'Failed to load policy gates.',
  'pagesC.policyGates.error.save': 'Failed to save policy gate.',
  'pagesC.policyGates.error.toggle': 'Failed to toggle policy setting.',
  'pagesC.policyGates.error.delete': 'Failed to delete policy gate.',
  'pagesC.policyGates.notice.created': 'Policy gate created.',
  'pagesC.policyGates.notice.updated': 'Policy gate updated.',
  'pagesC.policyGates.notice.deleted': 'Policy gate deleted.',
  'pagesC.policyGates.notice.toggled': 'Policy "{name}" updated.',

  // ── Evidence Reports ─────────────────────────────────────────────────────
  'pagesC.evidence.title': 'Audit Evidence Reports',
  'pagesC.evidence.description':
    'Generate SHA-256 verified Markdown or PDF compliance packages for auditors and leadership.',
  'pagesC.evidence.form.title': 'Generate Evidence Package',
  'pagesC.evidence.form.description':
    'Select output format, reporting window, and optional service scope.',
  'pagesC.evidence.form.format': 'Format',
  'pagesC.evidence.form.formatPdf': 'PDF Report (.pdf)',
  'pagesC.evidence.form.formatMarkdown': 'Markdown (.md)',
  'pagesC.evidence.form.window': 'Window',
  'pagesC.evidence.form.window7d': 'Last 7 days',
  'pagesC.evidence.form.window30d': 'Last 30 days',
  'pagesC.evidence.form.window90d': 'Last 90 days',
  'pagesC.evidence.form.serviceScope': 'Service Scope',
  'pagesC.evidence.form.allServices': 'All Services',
  'pagesC.evidence.action.generate': 'Download {format} Evidence',
  'pagesC.evidence.action.generating': 'Generating Package...',
  'pagesC.evidence.error.export': 'Failed to generate evidence package.',
  'pagesC.evidence.result.complete': 'Export complete: {filename}',
  'pagesC.evidence.result.copySha': 'Copy SHA-256',
  'pagesC.evidence.included.title': 'Included in Every Package',
  'pagesC.evidence.included.executive.title': '1. Executive Posture & Remediation Speed',
  'pagesC.evidence.included.executive.body':
    'Open findings, KEV count, SLA overdue metrics, and Gate Pass Rate.',
  'pagesC.evidence.included.owasp.title': '2. OWASP / CWE Findings & Risk Acceptances',
  'pagesC.evidence.included.owasp.body':
    'Prioritized risk list with approved exceptions and expiration dates.',
  'pagesC.evidence.included.supplyChain.title': '3. Supply Chain SBOM & Cosign Digests',
  'pagesC.evidence.included.supplyChain.body':
    'Pinned sha256 image digests, CycloneDX/SPDX counts, and Sigstore verification.',
  'pagesC.evidence.included.audit.title': '4. Immutable Audit Trail & Checksum',
  'pagesC.evidence.included.audit.body':
    'Export event logged in audit_logs with cryptographic SHA-256 header.',
  'pagesC.evidence.recent.title': 'Recent Evidence Exports',
  'pagesC.evidence.recent.description': 'Audit log history of generated compliance packages.',
  'pagesC.evidence.recent.empty': 'No evidence exports recorded in recent audit logs yet.',
  'pagesC.evidence.recent.loading': 'Loading export history...',
  'pagesC.evidence.recent.window': 'window: {window}',
  'pagesC.evidence.recent.actorFallback': 'user',

  // ── Evidence export menu (shared component) ───────────────────────────────
  'pagesC.exportMenu.trigger': 'Export Evidence',
  'pagesC.exportMenu.exporting': 'Exporting...',
  'pagesC.exportMenu.downloadMarkdown': 'Download Markdown (.md)',
  'pagesC.exportMenu.downloadPdf': 'Download PDF (.pdf)',
  'pagesC.exportMenu.toast.exported': 'Evidence exported ({filename})',
  'pagesC.exportMenu.toast.exportedSha': 'Evidence exported ({filename}) · SHA-256: {sha}...',
  'pagesC.exportMenu.toast.failed': 'Evidence export failed (HTTP {status})'
} as const;
