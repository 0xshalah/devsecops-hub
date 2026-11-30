/**
 * Dashboard shell: guided tour, onboarding checklist, shared data table, search input.
 * English source strings; id.shell.ts must cover exactly the same key set.
 */
export const shellEn = {
  // ── Command palette trigger ───────────────────────────────────────────────
  'shell.search.placeholder': 'Search...',
  'shell.search.aria': 'Search',

  // ── Guided tour overlay ───────────────────────────────────────────────────
  'shell.tour.ariaLabel': 'Guided tour: {title}',
  'shell.tour.stepProgress': 'Step {current} of {total}',
  'shell.tour.skipAria': 'Skip tour',
  'shell.tour.skip': 'Skip',
  'shell.tour.back': 'Back',
  'shell.tour.next': 'Next',
  'shell.tour.finish': 'Finish',

  // ── Guided tour steps: owner / appsec ─────────────────────────────────────
  'shell.tour.owner.workspace.title': 'Workspaces & Tenant Isolation',
  'shell.tour.owner.workspace.desc':
    'Switch between isolated environments or create a new workspace anytime. Each workspace maintains separate services, policies, and audit trails.',
  'shell.tour.owner.posture.title': 'Prioritized Security Posture',
  'shell.tour.owner.posture.desc':
    'Monitor actively exploited risks (KEV), critical fix speed, release gate pass rates, and overdue backlog in one executive view.',
  'shell.tour.owner.services.title': 'Services & Exposure Tiers',
  'shell.tour.owner.services.desc':
    'Register microservices and set exposure tiers (internet-facing vs internal) so risk scoring weights real-world blast radius accurately.',
  'shell.tour.owner.scanRuns.title': 'Scan Runs & SARIF Upload',
  'shell.tour.owner.scanRuns.desc':
    'Inspect automated CI security runs or upload a SARIF 2.1.0 report directly to evaluate findings against your workspace policy.',
  'shell.tour.owner.gates.title': 'Fail-Closed Policy Gates',
  'shell.tour.owner.gates.desc':
    'Define release rules that block deployments automatically when actively exploited CVEs, secret leaks, or high-EPSS issues are detected.',
  'shell.tour.owner.alerts.title': 'AI Coding Agents & Real-Time Alerts',
  'shell.tour.owner.alerts.desc':
    'Issue scoped MCP tokens for Cursor, Claude Code, or Codex and stay informed with real-time security alerts in your topbar.',

  // ── Guided tour steps: developer ──────────────────────────────────────────
  'shell.tour.dev.posture.title': 'Prioritized Security Posture',
  'shell.tour.dev.posture.desc':
    'Focus on high-impact vulnerabilities first rather than noisy scanner counts.',
  'shell.tour.dev.findings.title': 'Triage & Fix Findings',
  'shell.tour.dev.findings.desc':
    'Inspect code locations, remediation hints, and move issues to In Progress or Resolved as you ship fixes.',
  'shell.tour.dev.scanRuns.title': 'Scan Runs & Manual Upload',
  'shell.tour.dev.scanRuns.desc':
    'Verify pipeline gate verdicts or upload a local SARIF report before opening a pull request.',
  'shell.tour.dev.alerts.title': 'Real-Time Alerts & Docs',
  'shell.tour.dev.alerts.desc':
    'Receive instant alerts when a release gate blocks your branch, and open Documentation anytime from the ? menu.',

  // ── Guided tour steps: auditor ────────────────────────────────────────────
  'shell.tour.auditor.posture.title': 'Executive Security Posture',
  'shell.tour.auditor.posture.desc':
    'Review remediation velocity, active exceptions, and release gate compliance across the workspace.',
  'shell.tour.auditor.evidence.title': 'Export Compliance Reports',
  'shell.tour.auditor.evidence.desc':
    'Generate SHA-256 verified Markdown or PDF audit packages covering posture, exceptions, and supply-chain proofs.',
  'shell.tour.auditor.audit.title': 'Immutable Audit Trail',
  'shell.tour.auditor.audit.desc':
    'Inspect append-only records of every triage decision, policy change, and risk acceptance approval.',
  'shell.tour.auditor.supplyChain.title': 'SBOM & Cosign Verification',
  'shell.tour.auditor.supplyChain.desc':
    'Verify CycloneDX/SPDX software bills of materials and cryptographic container image signatures.',

  // ── Getting started checklist ─────────────────────────────────────────────
  'shell.checklist.title': 'Getting Started Checklist',
  'shell.checklist.progress': '{completed} of {total} completed ({pct}%)',
  'shell.checklist.takeTour': 'Take Guided Tour',
  'shell.checklist.expand': 'Expand checklist',
  'shell.checklist.collapse': 'Collapse checklist',
  'shell.checklist.hide': 'Hide',
  'shell.checklist.banner':
    'New here? Take a 60-second interactive walkthrough tailored to your role.',
  'shell.checklist.startTour': 'Start Guided Tour',
  'shell.checklist.dismiss': 'Dismiss',
  'shell.checklist.completed': 'Completed',

  // ── Checklist steps ───────────────────────────────────────────────────────
  'shell.checklist.step.service.title': 'Register your first service',
  'shell.checklist.step.service.desc':
    'Define an application or microservice and set its exposure tier.',
  'shell.checklist.step.service.cta': 'Add service',
  'shell.checklist.step.scan.title': 'Run or upload your first security scan',
  'shell.checklist.step.scan.desc': 'Upload a SARIF 2.1.0 report or trigger a pipeline scan.',
  'shell.checklist.step.scan.cta': 'Go to scans',
  'shell.checklist.step.gate.title': 'Review your release Policy Gate',
  'shell.checklist.step.gate.desc':
    'Confirm fail-closed thresholds for actively exploited vulnerabilities.',
  'shell.checklist.step.gate.cta': 'Review gate',
  'shell.checklist.step.integration.title': 'Connect a CI pipeline or AI coding agent',
  'shell.checklist.step.integration.desc':
    'Link GitHub Actions, Jenkins, or issue a scoped MCP token for your IDE.',
  'shell.checklist.step.integration.cta': 'Connect',
  'shell.checklist.step.evidence.title': 'Export a compliance report or invite a teammate',
  'shell.checklist.step.evidence.desc':
    'Share SHA-256 verified security evidence or collaborate with your team.',
  'shell.checklist.step.evidence.cta.export': 'Export report',
  'shell.checklist.step.evidence.cta.team': 'Team settings',

  // ── Data table ────────────────────────────────────────────────────────────
  'shell.table.empty': 'No results.',
  'shell.pagination.selected': '{count} {unit} selected',
  'shell.pagination.unit.row': 'row',
  'shell.pagination.unit.rows': 'rows',
  'shell.pagination.notShown': '({count} not shown)',
  'shell.pagination.rowsPerPage': 'Rows per page',
  'shell.pagination.page': 'Page {page} of {count}',
  'shell.pagination.first': 'Go to first page',
  'shell.pagination.prev': 'Go to previous page',
  'shell.pagination.next': 'Go to next page',
  'shell.pagination.last': 'Go to last page',

  // ── Date filter ───────────────────────────────────────────────────────────
  'shell.dateFilter.placeholder': 'Select date',
  'shell.dateFilter.rangePlaceholder': 'Select date range',
  'shell.dateFilter.popoverAria': '{title} filter',
  'shell.dateFilter.clearAria': 'Clear {title} filter',
  'shell.dateFilter.clear': 'Clear',

  // ── Toolbar ───────────────────────────────────────────────────────────────
  'shell.toolbar.reset': 'Reset',
  'shell.toolbar.resetAria': 'Reset filters',

  // ── Column visibility ─────────────────────────────────────────────────────
  'shell.viewOptions.trigger': 'View',
  'shell.viewOptions.triggerAria': 'View columns',
  'shell.viewOptions.contentAria': 'Columns',
  'shell.viewOptions.searchPlaceholder': 'Search columns...',
  'shell.viewOptions.empty': 'No columns found.',

  // ── Column header menu ────────────────────────────────────────────────────
  'shell.columnHeader.asc': 'Asc',
  'shell.columnHeader.desc': 'Desc',
  'shell.columnHeader.hide': 'Hide'
} as const;

