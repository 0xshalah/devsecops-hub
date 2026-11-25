const FENCE = '\u0060\u0060\u0060';

export interface DocCodeBlock {
  label: string;
  language: string;
  code: string;
}

export interface DocTable {
  headers: string[];
  rows: string[][];
}

export interface DocSubsection {
  id: string;
  heading: string;
  paragraphs?: string[];
  bullets?: string[];
  codeBlocks?: DocCodeBlock[];
  table?: DocTable;
}

export interface DocSection {
  slug: string;
  group: string;
  title: string;
  shortTitle: string;
  summary: string;
  showAgentCard?: boolean;
  subsections: DocSubsection[];
}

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

export function resolveMcpHttpUrl(origin: string): string {
  const clean = origin.replace(/\/$/, '');
  if (clean.includes('localhost') || clean.includes('127.0.0.1')) {
    return 'http://127.0.0.1:8001/mcp';
  }
  return `${clean}/mcp`;
}

export function buildMasterPrompt(opts: AgentPromptOptions): string {
  const origin = opts.origin.replace(/\/$/, '');
  const mcpUrl = opts.mcpHttpUrl || resolveMcpHttpUrl(origin);
  const wsLine = opts.workspaceSlug
    ? `Target workspace slug: ${opts.workspaceSlug}.`
    : null;
  const tokenInstruction = opts.token
    ? `this one-time scoped token in your local env only (export DEVSECOPS_HUB_TOKEN="${opts.token}") -- never hardcode or commit it to Git.`
    : 'my scoped token from env DEVSECOPS_HUB_TOKEN (never hardcode or commit the token).';

  return [
    'Connect this repository to DevSecOps Hub as my security control plane.',
    wsLine,
    `1. Read the canonical setup playbook at ${origin}/skill.md (and full index at ${origin}/llms.txt).`,
    `2. Configure the DevSecOps Hub MCP server (Streamable HTTP endpoint ${mcpUrl} or stdio) using ${tokenInstruction}`,
    '3. Verify connectivity by calling get_overview_kpi and list_findings(kev_only=true).',
    `4. Inspect this repository and propose a hardened fail-closed CI workflow (Semgrep + Trivy SARIF/CycloneDX SBOM + Cosign digest) targeting ${origin}.`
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

export function getDocsSections(origin: string): DocSection[] {
  const cleanOrigin = origin.replace(/\/$/, '');
  const mcpUrl = resolveMcpHttpUrl(cleanOrigin);

  return [
    {
      slug: 'introduction',
      group: 'Getting Started',
      title: 'Introduction',
      shortTitle: 'Introduction',
      summary:
        'DevSecOps Hub is a fail-closed security control plane that correlates SARIF 2.1.0 findings, FIRST EPSS, CISA KEV, CycloneDX/SPDX SBOMs, and Cosign v3 attestations behind RBAC and immutable audit evidence.',
      subsections: [
        {
          id: 'control-plane-overview',
          heading: 'Security Control Plane Overview',
          paragraphs: [
            'Instead of drowning engineering teams in raw scanner noise, DevSecOps Hub ingests standardized security artifacts from CI pipelines, enriches CVEs with real-world exploitability signals (EPSS and CISA KEV), and evaluates fail-closed policy gates before code or container digests reach production.',
            'Every state mutation, triage decision, risk waiver, and MCP agent action flows through the authenticated REST API (/api/v1/*) with workspace isolation and append-only audit logging.'
          ],
          bullets: [
            'REST API contract: /api/v1/* for ingestion, findings triage, SBOM search, attestations, policy gates, and evidence exports.',
            'Artifact standards: SARIF 2.1.0, CycloneDX 1.4-1.7, SPDX 2.x, and Sigstore Cosign v3 bundles.',
            'Agent-native integration: Thin-wrapper MCP server over Streamable HTTP and stdio with scoped Bearer tokens.',
            'Governance: 4-role RBAC (Owner, AppSec, Developer, Auditor) with Segregation of Duties and SHA-256 verified evidence bundles.'
          ]
        },
        {
          id: 'agent-native-endpoints',
          heading: 'Machine-Readable Endpoints',
          paragraphs: [
            'AI coding agents and automation scripts can bootstrap integration directly from two public Markdown endpoints:'
          ],
          table: {
            headers: ['Endpoint', 'Purpose', 'Format'],
            rows: [
              [`${cleanOrigin}/llms.txt`, 'Structured documentation index for LLM agents', 'text/plain (Markdown)'],
              [`${cleanOrigin}/skill.md`, 'Executable setup playbook for MCP & CI gates', 'text/markdown'],
              [`${cleanOrigin}/docs`, 'Interactive human and agent documentation', 'HTML + Copy Markdown']
            ]
          }
        }
      ]
    },
    {
      slug: 'connect-coding-agent',
      group: 'Connect Coding Agent (MCP)',
      title: 'Connect Your Coding Agent (MCP)',
      shortTitle: 'Connect Coding Agent',
      summary:
        'Attach Claude Code, Cursor, Codex, Windsurf, Cline, or OpenCode to DevSecOps Hub using least-privilege, SHA-256 hashed MCP tokens.',
      showAgentCard: true,
      subsections: [
        {
          id: 'mcp-transports',
          heading: 'Supported Transports & Clients',
          paragraphs: [
            'The DevSecOps Hub MCP server is a strict thin wrapper over the REST API (/api/v1/*). It never connects to the database directly, ensuring RBAC, workspace isolation, and audit trails are always enforced centrally.',
            'Issue a scoped token in Dashboard -> MCP & API Tokens, export it as DEVSECOPS_HUB_TOKEN in your local environment, and configure your coding agent using Streamable HTTP or stdio.'
          ],
          codeBlocks: [
            {
              label: 'Claude Code CLI (Streamable HTTP)',
              language: 'bash',
              code: `export DEVSECOPS_HUB_TOKEN="dsh_mcp_replace_with_your_token"\nclaude mcp add --transport http devsecops-hub ${mcpUrl} --header "Authorization: Bearer $DEVSECOPS_HUB_TOKEN"`
            },
            {
              label: 'Cursor / Windsurf / Cline / OpenCode (mcp.json - HTTP)',
              language: 'json',
              code: buildMcpHttpConfig({ origin: cleanOrigin, mcpHttpUrl: mcpUrl })
            },
            {
              label: 'Local stdio Transport (mcp.json - stdio)',
              language: 'json',
              code: buildMcpStdioConfig({ origin: cleanOrigin })
            }
          ]
        },
        {
          id: 'mcp-tools-catalog',
          heading: '7 MCP Tools & Least-Privilege Scopes',
          paragraphs: [
            'Every MCP token is bound to a single workspace, expires automatically, and is restricted to the exact scopes selected at creation time.'
          ],
          table: {
            headers: ['Tool Name', 'Required Scope', 'Control Plane Endpoint', 'Capability'],
            rows: MCP_TOOLS.map((t) => [t.name, t.scope, t.endpoint, t.description])
          }
        },
        {
          id: 'mcp-sod-guardrails',
          heading: 'Segregation of Duties for AI Agents',
          paragraphs: [
            'AI agents are permitted to inspect posture, locate affected dependencies across SBOMs, trigger scan-only runs, and move findings to in_progress or resolved once fixed in code.',
            'Agents are strictly blocked from setting risk_accepted or false_positive. Risk waivers and false-positive approvals always require a human AppSec or Owner decision recorded in the audit log.'
          ]
        }
      ]
    },
    {
      slug: 'ci-policy-gate',
      group: 'CI/CD Security Gate',
      title: 'CI/CD Policy Gate (GitHub Actions & Jenkins)',
      shortTitle: 'CI/CD Policy Gate',
      summary:
        'Enforce fail-closed release gates in GitHub Actions or Jenkins using HMAC-SHA256 signed requests and replay protection.',
      subsections: [
        {
          id: 'hmac-contract',
          heading: 'HMAC-SHA256 Anti-Replay Header Contract',
          paragraphs: [
            'All CI ingestion endpoints support HMAC-SHA256 request signing with a 300-second timestamp skew window and persistent delivery ID deduplication (replayed delivery IDs are rejected with HTTP 409).'
          ],
          table: {
            headers: ['Header', 'Value Format', 'Purpose'],
            rows: [
              ['Authorization', 'Bearer <DEVSECOPS_INGEST_KEY>', 'Authenticates the workspace CI credential'],
              ['X-DSH-Timestamp', 'Unix epoch seconds (e.g. 1764000000)', 'Bounded to +/- 300s replay window'],
              ['X-DSH-Signature', 'sha256=<hex_hmac>', 'HMAC-SHA256(secret, "{timestamp}." + raw_body)'],
              ['X-DSH-Delivery-Id', 'UUIDv4', 'Single-use idempotency & anti-replay nonce']
            ]
          }
        },
        {
          id: 'github-actions-workflow',
          heading: 'Fail-Closed GitHub Actions Workflow',
          paragraphs: [
            'Store DEVSECOPS_HUB_URL as a repository variable and DEVSECOPS_INGEST_KEY + DEVSECOPS_WEBHOOK_SECRET as encrypted repository secrets. The gate exits non-zero whenever a policy rule fails or the control plane is unreachable.'
          ],
          codeBlocks: [
            {
              label: 'HMAC-Signed Fail-Closed Gate Step (Python)',
              language: 'python',
              code: [
                'import hashlib, hmac, json, os, sys, time, urllib.request, uuid',
                '',
                'hub_url = os.environ["DEVSECOPS_HUB_URL"].rstrip("/")',
                'ingest_key = os.environ["DEVSECOPS_INGEST_KEY"].strip()',
                'secret = os.environ["DEVSECOPS_WEBHOOK_SECRET"].strip()',
                '',
                'def signed_post(path: str, payload: dict) -> dict:',
                '    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")',
                '    ts = str(int(time.time()))',
                '    sig = "sha256=" + hmac.new(',
                '        secret.encode("utf-8"),',
                '        f"{ts}.".encode("ascii") + body,',
                '        hashlib.sha256,',
                '    ).hexdigest()',
                '    req = urllib.request.Request(',
                '        f"{hub_url}{path}",',
                '        data=body,',
                '        method="POST",',
                '        headers={',
                '            "Content-Type": "application/json",',
                '            "Authorization": f"Bearer {ingest_key}",',
                '            "X-DSH-Timestamp": ts,',
                '            "X-DSH-Signature": sig,',
                '            "X-DSH-Delivery-Id": str(uuid.uuid4()),',
                '        },',
                '    )',
                '    with urllib.request.urlopen(req, timeout=30) as resp:',
                '        return json.loads(resp.read().decode("utf-8"))',
                '',
                'res = signed_post("/api/v1/ingest/sarif", {',
                '    "service_id": os.environ["GITHUB_REPOSITORY"],',
                '    "scanner_name": "semgrep",',
                '    "external_run_id": os.environ["GITHUB_RUN_ID"],',
                '    "git_sha": os.environ["GITHUB_SHA"],',
                '    "branch": os.environ["GITHUB_REF_NAME"],',
                '    "sarif": json.load(open("semgrep.sarif", encoding="utf-8")),',
                '})',
                'if str(res.get("gate", {}).get("decision", "FAIL")).upper() == "FAIL":',
                '    sys.exit(1)'
              ].join('\n')
            }
          ]
        }
      ]
    },
    {
      slug: 'sarif-sbom-cosign',
      group: 'SBOM & Cosign',
      title: 'SARIF 2.1.0, SBOM & Cosign Attestation',
      shortTitle: 'SARIF, SBOM & Cosign',
      summary:
        'Ingest SAST/SCA findings, index CycloneDX and SPDX dependency graphs, and verify keyless Cosign v3 container digests.',
      subsections: [
        {
          id: 'ingest-endpoints',
          heading: 'Standardized Ingestion Endpoints',
          table: {
            headers: ['Endpoint', 'Accepted Format', 'Key Behavior'],
            rows: [
              ['POST /api/v1/ingest/sarif', 'SARIF 2.1.0 JSON', 'Deduplicates by fingerprint, preserves first_seen_at, evaluates Policy Gate'],
              ['POST /api/v1/ingest/sbom', 'CycloneDX 1.4-1.7 or SPDX 2.x JSON', 'Extracts components, PURLs, licenses, and correlates embedded CVEs'],
              ['POST /api/v1/ingest/attestation', 'Cosign v3 / Sigstore metadata', 'Records immutable sha256: image digest, signer identity, and Rekor log index']
            ]
          }
        },
        {
          id: 'digest-pinning',
          heading: 'Immutable Digest Pinning',
          paragraphs: [
            'Always reference container images by immutable sha256:<64-hex> digest rather than mutable tags such as :latest. Both /api/v1/ingest/sbom (artifact_digest) and /api/v1/ingest/attestation (image_digest) validate digest formatting to guarantee cryptographic linkage from source commit to deployed image.'
          ],
          codeBlocks: [
            {
              label: 'Trivy CycloneDX + Cosign v3 Verification',
              language: 'bash',
              code: [
                'IMAGE_REF="ghcr.io/org/service@sha256:<64-hex-digest>"',
                'trivy image --scanners vuln,secret --format sarif --output trivy.sarif "$IMAGE_REF"',
                'trivy image --format cyclonedx --output sbom-cyclonedx.json "$IMAGE_REF"',
                'cosign sign --yes --new-bundle-format "$IMAGE_REF"',
                'cosign verify --new-bundle-format \\',
                '  --certificate-identity="https://github.com/org/repo/.github/workflows/devsecops-gate.yml@refs/heads/main" \\',
                '  --certificate-oidc-issuer="https://token.actions.githubusercontent.com" \\',
                '  "$IMAGE_REF"'
              ].join('\n')
            }
          ]
        }
      ]
    },
    {
      slug: 'rbvm-policy-gates',
      group: 'CI/CD Security Gate',
      title: 'RBVM Scoring & Policy Gates',
      shortTitle: 'RBVM & Policy Gates',
      summary:
        'Prioritize real exploit risk by combining CVSS, FIRST EPSS, CISA KEV, and service exposure tiers with SLA enforcement.',
      subsections: [
        {
          id: 'rbvm-formula',
          heading: 'Composite Risk Formula',
          paragraphs: [
            'Each finding receives a normalized 0-100 composite risk score weighted across four dimensions: base severity (CVSS), exploit probability (FIRST EPSS), active exploitation status (CISA KEV), and service exposure tier (internet_facing, internal_prod, staging_dev).'
          ],
          table: {
            headers: ['Priority Band', 'Default SLA Target', 'Gate Behavior (Fail-Closed)'],
            rows: [
              ['CISA KEV (Active Exploit)', '3-7 days (override)', 'Blocks release immediately unless formally risk-accepted'],
              ['P0_CRITICAL', '7 days', 'Blocks release when count exceeds workspace threshold'],
              ['P1_HIGH', '14-30 days', 'Blocks on high EPSS (>= 0.70) or secret leaks'],
              ['P2_MEDIUM', '30-90 days', 'Tracked with SLA burn-down and weekly backlog metrics'],
              ['P3_LOW', '90-180 days', 'Tracked without blocking CI pipelines']
            ]
          }
        },
        {
          id: 'honest-mttr',
          heading: 'Honest MTTR Accounting',
          paragraphs: [
            'Repeated CI scans update last_seen_at without ever resetting first_seen_at. Findings marked as false_positive or risk_accepted are excluded from MTTR calculations so remediation velocity metrics cannot be gamed.'
          ]
        }
      ]
    },
    {
      slug: 'rbac-audit-evidence',
      group: 'RBAC & Evidence',
      title: 'RBAC, Segregation of Duties & Audit Evidence',
      shortTitle: 'RBAC & Audit Evidence',
      summary:
        'Enforce 4-role least privilege across multi-tenant workspaces and export SHA-256 verified Markdown or PDF audit packages.',
      subsections: [
        {
          id: 'rbac-matrix',
          heading: '4-Role RBAC Matrix',
          table: {
            headers: ['Role', 'Findings & Triage', 'Risk Acceptance / False Positive', 'Connectors, Policy & MCP Tokens', 'Audit & Evidence Export'],
            rows: [
              ['Owner', 'Full read/write', 'Approve & revoke', 'Full workspace administration', 'Read logs & export MD/PDF'],
              ['AppSec', 'Full read/write', 'Approve & revoke', 'Manage connectors, policies & MCP tokens', 'Read logs & export MD/PDF'],
              ['Developer', 'Read & propose in_progress/resolved', 'Blocked (Segregation of Duties)', 'Read-only visibility', 'No audit admin export'],
              ['Auditor', 'Read-only', 'Blocked (read-only)', 'Read-only', 'Full audit log read & MD/PDF export']
            ]
          }
        },
        {
          id: 'evidence-export',
          heading: 'SHA-256 Verified Evidence Bundles',
          paragraphs: [
            'Owners, AppSec engineers, and Auditors can generate point-in-time compliance reports from Dashboard -> Evidence Reports or via GET /api/v1/evidence/export?format=pdf|markdown&window=30d.',
            'Every export includes executive KPIs, active KEV posture, policy gate verdicts, risk-acceptance justification logs, SBOM/Cosign verification summaries, and a deterministic SHA-256 integrity hash.'
          ]
        }
      ]
    }
  ];
}

export function buildDocPageMarkdown(section: DocSection, origin: string): string {
  const lines: string[] = [
    `# ${section.title}`,
    '',
    `> ${section.summary}`,
    '',
    `Canonical URL: ${origin.replace(/\/$/, '')}/docs/${section.slug}`,
    ''
  ];

  for (const sub of section.subsections) {
    lines.push(`## ${sub.heading}`, '');
    if (sub.paragraphs) {
      for (const p of sub.paragraphs) {
        lines.push(p, '');
      }
    }
    if (sub.bullets) {
      for (const b of sub.bullets) {
        lines.push(`- ${b}`);
      }
      lines.push('');
    }
    if (sub.table) {
      lines.push(`| ${sub.table.headers.join(' | ')} |`);
      lines.push(`| ${sub.table.headers.map(() => '---').join(' | ')} |`);
      for (const row of sub.table.rows) {
        lines.push(`| ${row.join(' | ')} |`);
      }
      lines.push('');
    }
    if (sub.codeBlocks) {
      for (const block of sub.codeBlocks) {
        lines.push(`### ${block.label}`, '', `${FENCE}${block.language}`, block.code, FENCE, '');
      }
    }
  }

  return `${lines.join('\n').trim()}\n`;
}

export function buildLlmsTxt(origin: string): string {
  const cleanOrigin = origin.replace(/\/$/, '');
  const sections = getDocsSections(cleanOrigin);
  return `${[
    '# DevSecOps Hub',
    '',
    '> DevSecOps Hub is a fail-closed security control plane that unifies SARIF 2.1.0 SAST/SCA ingestion, FIRST EPSS + CISA KEV risk-based prioritization (RBVM), CycloneDX/SPDX SBOM indexing, Cosign v3 digest attestation, 4-role RBAC with Segregation of Duties, and a thin-wrapper MCP server for AI coding agents.',
    '',
    '## Agent Setup Playbook (Start Here)',
    `- [Coding Agent Playbook (skill.md)](${cleanOrigin}/skill.md): Step-by-step instructions to connect Claude Code, Cursor, Codex, Windsurf, Cline, or OpenCode via MCP and add a fail-closed CI security gate.`,
    '',
    '## Documentation',
    ...sections.map((s) => `- [${s.title}](${cleanOrigin}/docs/${s.slug}): ${s.summary}`),
    '',
    '## Public API & Standards Contract',
    `- REST API Base: ${cleanOrigin}/api/v1/*`,
    '- Ingestion Formats: SARIF 2.1.0, CycloneDX 1.4-1.7, SPDX 2.x, Sigstore Cosign v3',
    '- CI Webhook Auth: HMAC-SHA256 (X-DSH-Timestamp, X-DSH-Signature, X-DSH-Delivery-Id, 300s replay window)',
    '- MCP Transports: Streamable HTTP and stdio (7 tools across mcp:read, mcp:trigger, mcp:triage_propose)',
    '- Roles: Owner, AppSec, Developer, Auditor'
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
    `## 4. Add Fail-Closed CI Security Gate (${bt}.github/workflows/devsecops-gate.yml${bt})`,
    `Configure repository variable ${bt}DEVSECOPS_HUB_URL${bt} (set to ${bt}${cleanOrigin}${bt}) and encrypted repository secrets ${bt}DEVSECOPS_INGEST_KEY${bt} and ${bt}DEVSECOPS_WEBHOOK_SECRET${bt}.`,
    '',
    'Pipeline stages:',
    `1. Build container image and capture immutable ${bt}sha256:${bt} digest.`,
    `2. Run Semgrep SAST (${bt}--sarif --output semgrep.sarif${bt}) and Trivy (${bt}--format sarif${bt} + ${bt}--format cyclonedx${bt}).`,
    `3. Keyless sign and verify the image digest with Cosign v3 (${bt}--new-bundle-format${bt}).`,
    `4. POST artifacts with HMAC-SHA256 headers (${bt}X-DSH-Timestamp${bt}, ${bt}X-DSH-Signature${bt}, ${bt}X-DSH-Delivery-Id${bt}) to:`,
    `   - ${bt}POST /api/v1/ingest/sarif${bt}`,
    `   - ${bt}POST /api/v1/ingest/sbom${bt}`,
    `   - ${bt}POST /api/v1/ingest/attestation${bt}`,
    `5. Exit non-zero (fail-closed) if ${bt}gate.decision == "FAIL"${bt}, Cosign verification fails, or the control plane is unreachable.`,
    '',
    'Signature formula:',
    `${FENCE}text`,
    'X-DSH-Signature = "sha256=" + HMAC_SHA256(DEVSECOPS_WEBHOOK_SECRET, "{X-DSH-Timestamp}." + raw_request_body)',
    FENCE
  ].join('\n')}\n`;
}
