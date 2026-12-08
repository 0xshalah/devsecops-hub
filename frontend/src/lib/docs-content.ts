import { getDocsPages, resolveMcpHttpUrl } from '@/lib/docs/loader';
import type { DocPageData } from '@/lib/docs/types';

export { resolveMcpHttpUrl, getDocsPages, getDocPage, getDocManifestSlugs, groupDocsPages } from '@/lib/docs/loader';
export { DOCS_MANIFEST, DOC_GROUPS, type DocGroup, type DocStatus, type DocManifestEntry } from '@/lib/docs/manifest';
export type { DocBlock, DocSubsection, DocPageData } from '@/lib/docs/types';

const FENCE = '\u0060\u0060\u0060';

export const MCP_TOOLS: Array<{
  name: string;
  scope: string;
  endpoint: string;
  description: string;
}> = [
  {
    name: 'get_overview_kpi',
    scope: 'mcp:read',
    endpoint: 'GET /api/v1/metrics/overview',
    description: 'Fetch executive RBVM security posture KPIs (MTTR, Policy Gate pass rate, KEV backlog).'
  },
  {
    name: 'list_findings',
    scope: 'mcp:read',
    endpoint: 'GET /api/v1/findings',
    description: 'List prioritized findings sorted by composite RBVM risk score (filterable by KEV, SLA overdue, status).'
  },
  {
    name: 'get_finding_detail',
    scope: 'mcp:read',
    endpoint: 'GET /api/v1/findings/{finding_id}',
    description: 'Retrieve full finding context including file location, CVSS/EPSS/KEV breakdown, and remediation hint.'
  },
  {
    name: 'search_sbom_cve',
    scope: 'mcp:read',
    endpoint: 'GET /api/v1/sbom/search',
    description: 'Search packages, PURLs, or CVE IDs across all tracked microservice SBOMs.'
  },
  {
    name: 'list_scan_runs',
    scope: 'mcp:read',
    endpoint: 'GET /api/v1/scan-runs',
    description: 'List recent CI/CD security scan runs and fail-closed policy gate verdicts.'
  },
  {
    name: 'trigger_scan_run',
    scope: 'mcp:trigger',
    endpoint: 'POST /api/v1/scan-runs/trigger',
    description: 'Trigger a scan-only CI security run for a tracked microservice (never triggers deployments).'
  },
  {
    name: 'propose_finding_triage',
    scope: 'mcp:triage_propose',
    endpoint: 'PATCH /api/v1/findings/{finding_id}/triage',
    description: 'Propose remediation status (in_progress or resolved only; risk_accepted and false_positive require human AppSec/Owner approval).'
  }
];

export interface AgentPromptOptions {
  origin: string;
  mcpHttpUrl?: string;
  workspaceSlug?: string | null;
  token?: string | null;
}

export function buildMasterPrompt(opts: AgentPromptOptions): string {
  const origin = opts.origin.replace(/\/$/, '');
  const mcpUrl = opts.mcpHttpUrl || resolveMcpHttpUrl(origin);
  const wsLine = opts.workspaceSlug ? `Target workspace slug: ${opts.workspaceSlug}.` : null;
  const tokenInstruction = opts.token
    ? `this one-time scoped token in your local env only (export DEVSECOPS_HUB_TOKEN="${opts.token}") -- never hardcode or commit it to Git.`
    : 'my scoped token from env DEVSECOPS_HUB_TOKEN (never hardcode or commit the token).';

  return [
    'Connect this repository to DevSecOps Hub as my security control plane.',
    wsLine,
    `1. Read the canonical setup playbook at ${origin}/skill.md (and full index at ${origin}/llms.txt).`,
    `2. Configure the DevSecOps Hub MCP server (Streamable HTTP endpoint ${mcpUrl} or stdio) using ${tokenInstruction}`,
    '3. Verify connectivity by calling get_overview_kpi and list_findings(kev_only=true).',
    `4. Inspect this repository and propose a hardened fail-closed CI workflow (Semgrep + Trivy SARIF/CycloneDX SBOM + signed provenance) targeting ${origin}.`
  ]
    .filter(Boolean)
    .join('\n');
}

export function buildMcpHttpConfig(opts: AgentPromptOptions): string {
  const mcpUrl = opts.mcpHttpUrl || resolveMcpHttpUrl(opts.origin);
  const tokenValue = opts.token || '${DEVSECOPS_HUB_TOKEN}';
  return JSON.stringify(
    {
      mcpServers: {
        'devsecops-hub': {
          url: mcpUrl,
          headers: {
            Authorization: `Bearer ${tokenValue}`
          }
        }
      }
    },
    null,
    2
  );
}

export function buildMcpStdioConfig(opts: AgentPromptOptions): string {
  const origin = opts.origin.replace(/\/$/, '');
  const tokenValue = opts.token || '${DEVSECOPS_HUB_TOKEN}';
  return JSON.stringify(
    {
      mcpServers: {
        'devsecops-hub': {
          command: 'python3',
          args: ['mcp/server.py', '--transport', 'stdio'],
          env: {
            DEVSECOPS_HUB_API_URL: origin,
            DEVSECOPS_HUB_TOKEN: tokenValue
          }
        }
      }
    },
    null,
    2
  );
}

export function buildClaudeCliCommand(opts: AgentPromptOptions): string {
  const mcpUrl = opts.mcpHttpUrl || resolveMcpHttpUrl(opts.origin);
  return `claude mcp add --transport http devsecops-hub ${mcpUrl} --header "Authorization: Bearer $DEVSECOPS_HUB_TOKEN"`;
}

export function buildDocPageMarkdown(page: DocPageData, origin: string): string {
  const canonical = `${origin.replace(/\/$/, '')}/docs/${page.slug}`;
  return `${page.rawMarkdown.trim()}\n\nCanonical URL: ${canonical}\n`;
}

export function buildLlmsTxt(origin: string): string {
  const cleanOrigin = origin.replace(/\/$/, '');
  const pages = getDocsPages('en', cleanOrigin);
  return `${[
    '# DevSecOps Hub',
    '',
    '> DevSecOps Hub is a fail-closed security control plane that unifies SARIF 2.1.0 SAST/SCA ingestion, FIRST EPSS + CISA KEV risk-based prioritization (RBVM), CycloneDX/SPDX SBOM indexing, local Ed25519/SLSA provenance and Cosign attestation records, base + custom RBAC/ABAC with Segregation of Duties, and a thin-wrapper MCP server for AI coding agents.',
    '',
    '## Agent Setup Playbook (Start Here)',
    `- [Coding Agent Playbook (skill.md)](${cleanOrigin}/skill.md): Step-by-step instructions to connect Claude Code, Cursor, Codex, Windsurf, Cline, or OpenCode via MCP and add a fail-closed CI security gate.`,
    '',
    `## Documentation (${pages.length} Pages)`,
    ...pages.map((p) => `- [${p.title}](${cleanOrigin}/docs/${p.slug}): ${p.summary}`),
    '',
    '## Public API & Standards Contract',
    `- REST API Base: ${cleanOrigin}/api/v1/*`,
    '- Ingestion Formats: SARIF 2.1.0 (service_name contract), CycloneDX 1.4-1.7, SPDX 2.x, SLSA v1.0 / Cosign v3 records',
    '- CI Webhook Auth: HMAC-SHA256 (X-DSH-Timestamp, X-DSH-Signature, X-DSH-Delivery-Id, 300s replay window)',
    '- MCP Transports: Streamable HTTP and stdio (7 tools across mcp:read, mcp:trigger, mcp:triage_propose; kill switch MCP_ENABLED=false)',
    '- Access Control: Base roles (Owner, AppSec, Developer, Auditor) + workspace custom roles/ABAC with owner-only permission ceiling'
  ].join('\n')}\n`;
}

export function buildSkillMd(origin: string): string {
  const cleanOrigin = origin.replace(/\/$/, '');
  const mcpUrl = resolveMcpHttpUrl(cleanOrigin);
  const bt = '\u0060';

  return `${[
    '# DevSecOps Hub -- Coding Agent Playbook',
    '',
    `Canonical Index: ${cleanOrigin}/llms.txt  `,
    `Documentation: ${cleanOrigin}/docs`,
    '',
    '## 1. Security & Secret Hygiene Rules',
    `- NEVER hardcode, print, or commit ${bt}DEVSECOPS_HUB_TOKEN${bt}, ${bt}DEVSECOPS_INGEST_KEY${bt}, or ${bt}DEVSECOPS_WEBHOOK_SECRET${bt} into Git.`,
    `- Store scoped MCP tokens strictly in local environment variables (${bt}DEVSECOPS_HUB_TOKEN${bt}) or your IDE secret manager.`,
    `- Respect Segregation of Duties: coding agents may propose ${bt}in_progress${bt} or ${bt}resolved${bt} triage states, and must NEVER attempt to approve ${bt}risk_accepted${bt} or ${bt}false_positive${bt} waivers.`,
    '',
    '## 2. Connect DevSecOps Hub MCP Server',
    '',
    '### Option A: Streamable HTTP (Claude Code, Cursor, Codex, Windsurf, Cline, OpenCode)',
    `${FENCE}bash`,
    'export DEVSECOPS_HUB_TOKEN="dsh_mcp_replace_with_your_token"',
    `claude mcp add --transport http devsecops-hub ${mcpUrl} --header "Authorization: Bearer $DEVSECOPS_HUB_TOKEN"`,
    FENCE,
    '',
    `Or add to ${bt}mcp.json${bt}:`,
    `${FENCE}json`,
    buildMcpHttpConfig({ origin: cleanOrigin, mcpHttpUrl: mcpUrl }),
    FENCE,
    '',
    `### Option B: Local ${bt}stdio${bt} Transport`,
    `${FENCE}json`,
    buildMcpStdioConfig({ origin: cleanOrigin }),
    FENCE,
    '',
    '## 3. Available MCP Tools (7 Tools)',
    '| Tool | Min Scope | Endpoint | Purpose |',
    '| --- | --- | --- | --- |',
    ...MCP_TOOLS.map((t) => `| ${bt}${t.name}${bt} | ${bt}${t.scope}${bt} | ${bt}${t.endpoint}${bt} | ${t.description} |`),
    '',
    '### Connectivity Verification',
    `1. Call ${bt}get_overview_kpi(window="30d")${bt} to confirm workspace scope and posture summary.`,
    `2. Call ${bt}list_findings(status="open", kev_only=true)${bt} to identify actively exploited vulnerabilities first.`,
    `3. Call ${bt}search_sbom_cve(query="<package-or-cve>")${bt} before upgrading dependencies.`,
    '',
    '## 4. Add Fail-Closed CI Security Gate (Jenkins or GitHub Actions)',
    `Configure ${bt}DEVSECOPS_HUB_URL${bt} (set to ${bt}${cleanOrigin}${bt}) and encrypted CI secrets ${bt}DEVSECOPS_INGEST_KEY${bt} and ${bt}DEVSECOPS_WEBHOOK_SECRET${bt}.`,
    '',
    'Pipeline stages:',
    `1. Build container image and capture immutable ${bt}sha256:${bt} digest.`,
    `2. Run Semgrep SAST (${bt}--sarif --output semgrep.sarif${bt}) and Trivy (${bt}--format sarif${bt} + ${bt}--format cyclonedx${bt}).`,
    `3. Verify local Ed25519/SLSA release provenance (Jenkins local path) or Cosign v3 digest attestation (GitHub Actions external OCI path; external OCI/Cosign OIDC is BLOCKED in local Jenkins).`,
    `4. POST artifacts using canonical ${bt}service_name${bt} with HMAC-SHA256 headers (${bt}X-DSH-Timestamp${bt}, ${bt}X-DSH-Signature${bt}, ${bt}X-DSH-Delivery-Id${bt}) to:`,
    `   - ${bt}POST /api/v1/ingest/sarif${bt}`,
    `   - ${bt}POST /api/v1/ingest/sbom${bt}`,
    `   - ${bt}POST /api/v1/ingest/attestation${bt}`,
    `5. Exit non-zero (fail-closed) if ${bt}gate.decision == "FAIL"${bt} or the control plane is unreachable.`,
    '',
    'Signature formula:',
    `${FENCE}text`,
    'X-DSH-Signature = "sha256=" + HMAC_SHA256(DEVSECOPS_WEBHOOK_SECRET, "{X-DSH-Timestamp}." + raw_request_body)',
    FENCE
  ].join('\n')}\n`;
}
