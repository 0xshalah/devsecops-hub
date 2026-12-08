#!/usr/bin/env node
/**
 * Automated documentation quality, parity, accuracy, and security audit.
 * Fails non-zero on any blocking violation.
 *
 * Usage:
 *   node scripts/docs-audit.mjs              (full strict EN + ID check)
 *   node scripts/docs-audit.mjs --en-only    (D1 transition check: EN only)
 */
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { DOCS_MANIFEST, DOC_GROUPS, DOC_STATUSES } from '../src/lib/docs/manifest.ts';
import { buildDocsBundle } from './build-docs-data.mjs';

const SCRIPT_DIR = dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = resolve(SCRIPT_DIR, '..');
const REPO_ROOT = resolve(FRONTEND_DIR, '..');
const BUNDLE_PATH = join(FRONTEND_DIR, 'src', 'lib', 'docs', 'docs-bundle.json');
const EN_ONLY = process.argv.includes('--en-only');

const REQUIRED_SLUGS = [
  'introduction',
  'architecture',
  'quickstart',
  'connect-coding-agent',
  'ci-policy-gate',
  'sarif-sbom-cosign',
  'rbvm-policy-gates',
  'rbac-audit-evidence',
  'observability',
  'backup-dr',
  'performance',
  'identity-mfa-scim',
  'data-governance',
  'integrations',
  'release-deploy',
  'platform-entitlements',
  'api-sdk',
  'ai-mcp-governance',
  'security-assurance',
  'accessibility',
  'commercial',
  'runbooks-observability',
  'runbooks-backup-restore',
  'runbooks-release',
  'runbooks-performance',
  'runbooks-dr-game-day',
  'runbooks-migration-policy',
  'capstone-pipeline'
];

const KNOWN_APP_ROUTES = new Set([
  '/',
  '/docs',
  '/login',
  '/register',
  '/setup',
  '/status',
  '/skill.md',
  '/llms.txt',
  '/dashboard',
  '/dashboard/overview',
  '/dashboard/findings',
  '/dashboard/services',
  '/dashboard/scan-runs',
  '/dashboard/runs',
  '/dashboard/policy-gates',
  '/dashboard/supply-chain',
  '/dashboard/evidence',
  '/dashboard/audit-logs',
  '/dashboard/connectors',
  '/dashboard/mcp-tokens',
  '/dashboard/notifications',
  '/dashboard/platform',
  '/dashboard/settings',
  '/dashboard/trash',
  '/dashboard/workspaces',
  '/dashboard/profile'
]);

const PLACEHOLDER_RE = /\b(TODO|TBD|FIXME|lorem ipsum|coming soon)\b/i;
const SECRET_PATTERNS = [
  /AKIA[0-9A-Z]{16}/,
  /ghp_[A-Za-z0-9]{30,}/,
  /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/,
  /dsh_mcp_[0-9a-f]{32,}/,
  /eyJhbGciOi[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}/
];

const errors = [];
function fail(msg) {
  errors.push(msg);
}

// 1. Manifest integrity & required 28 slugs
const seenSlugs = new Set();
for (const entry of DOCS_MANIFEST) {
  if (seenSlugs.has(entry.slug)) fail(`Duplicate manifest slug: ${entry.slug}`);
  seenSlugs.add(entry.slug);
  if (!entry.enSource.startsWith('docs/public/en/') || !entry.idSource.startsWith('docs/public/id/')) {
    fail(`Source path outside allowlisted docs/public/ for ${entry.slug}`);
  }
  if (
    entry.enSource.includes('docs/evidence/') ||
    entry.idSource.includes('docs/evidence/') ||
    entry.enSource.includes('docs/superpowers/') ||
    entry.idSource.includes('docs/superpowers/')
  ) {
    fail(`Evidence/internal plans directory must never be mounted as public docs source: ${entry.slug}`);
  }
  if (!DOC_GROUPS.includes(entry.group)) fail(`Invalid group on ${entry.slug}: ${entry.group}`);
  if (!DOC_STATUSES.includes(entry.status)) fail(`Invalid status on ${entry.slug}: ${entry.status}`);
  if (!entry.evidence || entry.evidence.length === 0) fail(`Missing evidence links on ${entry.slug}`);
  for (const ev of entry.evidence) {
    if (!existsSync(join(REPO_ROOT, ev))) {
      fail(`Evidence path does not exist for ${entry.slug}: ${ev}`);
    }
  }
}
for (const req of REQUIRED_SLUGS) {
  if (!seenSlugs.has(req)) fail(`Missing required slug in manifest: ${req}`);
}

// 2. Check actual MCP tool count in mcp/server.py
const mcpServerTxt = readFileSync(join(REPO_ROOT, 'mcp', 'server.py'), 'utf8');
const actualMcpTools = (mcpServerTxt.match(/@mcp\.tool\(\)/g) || []).length;

// 3. Build bundle in-memory and compare to checked-in docs-bundle.json
let bundle;
try {
  bundle = buildDocsBundle();
} catch (err) {
  fail(`Failed to build docs bundle: ${err.message}`);
  bundle = { version: 1, pages: {} };
}

if (!existsSync(BUNDLE_PATH)) {
  fail('Missing generated frontend/src/lib/docs/docs-bundle.json (run node scripts/build-docs-data.mjs)');
} else {
  const onDisk = readFileSync(BUNDLE_PATH, 'utf8').replace(/\r\n/g, '\n');
  const expected = `${JSON.stringify(bundle, null, 2)}\n`;
  if (onDisk !== expected) {
    fail('frontend/src/lib/docs/docs-bundle.json is stale; run `node scripts/build-docs-data.mjs`');
  }
}

function countStats(page) {
  let tables = 0;
  let codeBlocks = 0;
  let lists = 0;
  let paragraphs = 0;
  for (const sub of page.subsections) {
    for (const b of sub.blocks) {
      if (b.type === 'table') tables += 1;
      else if (b.type === 'code') codeBlocks += 1;
      else if (b.type === 'list') lists += 1;
      else if (b.type === 'paragraph') paragraphs += 1;
    }
  }
  return {
    sections: page.subsections.length,
    anchors: page.subsections.map((s) => s.id),
    tables,
    codeBlocks,
    lists,
    paragraphs
  };
}

function checkLinks(slug, locale, markdown) {
  // Strip fenced code blocks before scanning links
  const withoutCode = markdown.replace(/```[\s\S]*?```/g, '');
  const linkRe = /\[([^\]]+)\]\(([^)]+)\)/g;
  for (const m of withoutCode.matchAll(linkRe)) {
    const href = m[2].trim();
    if (href.startsWith('http://') || href.startsWith('https://') || href.startsWith('mailto:') || href.startsWith('#')) {
      continue;
    }
    const [pathOnly] = href.split('#');
    if (pathOnly.startsWith('/docs/')) {
      const targetSlug = pathOnly.slice('/docs/'.length).replace(/\/$/, '');
      if (!seenSlugs.has(targetSlug)) {
        fail(`[${slug}:${locale}] Broken internal docs link: ${href}`);
      }
      continue;
    }
    if (KNOWN_APP_ROUTES.has(pathOnly)) {
      continue;
    }
    // Check if it resolves to an existing repo file (relative to repo root)
    const cleanRel = pathOnly.replace(/^\//, '');
    if (cleanRel && existsSync(join(REPO_ROOT, cleanRel))) {
      continue;
    }
    fail(`[${slug}:${locale}] Unresolved internal link: ${href}`);
  }
}

function validatePage(entry, locale, page) {
  const tag = `[${entry.slug}:${locale}]`;
  if (!page.title.trim()) fail(`${tag} Empty title`);
  if (!page.summary.trim()) fail(`${tag} Empty summary`);
  if (page.summary.length > 220) fail(`${tag} Summary exceeds 220 chars (${page.summary.length})`);
  if (!page.owner.trim()) fail(`${tag} Missing owner frontmatter`);
  if (!page.audience.trim()) fail(`${tag} Missing audience frontmatter`);
  if (!DOC_STATUSES.includes(page.status)) fail(`${tag} Invalid status: ${page.status}`);
  if (page.status !== entry.status) fail(`${tag} Status mismatch frontmatter=${page.status} manifest=${entry.status}`);
  if (page.subsections.length < 3) fail(`${tag} Must have at least 3 subsections (found ${page.subsections.length})`);

  const seenIds = new Set();
  for (const sub of page.subsections) {
    if (!sub.id || seenIds.has(sub.id)) fail(`${tag} Missing or duplicate subsection id: ${sub.id}`);
    seenIds.add(sub.id);
    if (!sub.heading.trim()) fail(`${tag} Empty subsection heading`);
    if (sub.blocks.length === 0) fail(`${tag} Subsection "${sub.heading}" has no content blocks`);
    for (const b of sub.blocks) {
      if (b.type === 'paragraph' && !b.text.trim()) fail(`${tag} Empty paragraph in ${sub.id}`);
      if (b.type === 'list' && (b.items.length === 0 || b.items.some((it) => !it.trim()))) {
        fail(`${tag} Empty list or item in ${sub.id}`);
      }
      if (b.type === 'table' && (b.headers.length === 0 || b.rows.length === 0 || b.rows.some((r) => r.every((c) => !c.trim())))) {
        fail(`${tag} Empty table or row in ${sub.id}`);
      }
      if (b.type === 'code' && !b.code.trim()) fail(`${tag} Empty code block in ${sub.id}`);
      if (b.type === 'callout' && !b.text.trim()) fail(`${tag} Empty callout in ${sub.id}`);
    }
  }

  const raw = page.rawMarkdown;
  if (PLACEHOLDER_RE.test(raw)) {
    fail(`${tag} Contains unresolved placeholder text (TODO/TBD/lorem/coming soon)`);
  }
  for (const pat of SECRET_PATTERNS) {
    if (pat.test(raw)) fail(`${tag} Matches secret-like pattern ${pat}`);
  }
  if (locale === 'id' && raw.includes('\u2014')) {
    fail(`${tag} Contains forbidden em dash (—) in Indonesian docs`);
  }

  // Stale claim checks
  if (/\b4-role\b/i.test(raw)) {
    fail(`${tag} Contains stale "4-role" claim (use base roles + custom roles/ABAC)`);
  }
  if (/keyless\s+cosign/i.test(raw) && !/BLOCKED/i.test(raw)) {
    fail(`${tag} Mentions "keyless Cosign" without an explicit BLOCKED qualifier for local Jenkins`);
  }
  if (/7\s+MCP\s+tools/i.test(raw) && actualMcpTools !== 7) {
    fail(`${tag} Claims "7 MCP tools" but mcp/server.py has ${actualMcpTools}`);
  }
  if (/\/api\/v1\/ingest\/sarif[\s\S]{0,400}"service_id"\s*:/.test(raw)) {
    fail(`${tag} Uses legacy "service_id" inside /api/v1/ingest/sarif payload (use "service_name")`);
  }
  if (!/^[0-9a-f]{7,40}$/.test(page.lastVerifiedCommit)) {
    fail(`${tag} Invalid lastVerifiedCommit hex SHA: ${page.lastVerifiedCommit}`);
  }
  if (entry.group === 'operations') {
    const anchors = new Set(page.subsections.map((s) => s.id));
    if (!anchors.has('rollback') || !anchors.has('do-not-do-this')) {
      fail(`${tag} Runbook page must include #rollback and #do-not-do-this sections`);
    }
  }

  checkLinks(entry.slug, locale, raw);
}

let enCount = 0;
let idCount = 0;

for (const entry of DOCS_MANIFEST) {
  const pair = bundle.pages[entry.slug];
  if (!pair?.en) {
    fail(`Missing EN page data for ${entry.slug}`);
    continue;
  }
  enCount += 1;
  validatePage(entry, 'en', pair.en);

  if (!pair.id) {
    if (!EN_ONLY) fail(`Missing ID doc source for ${entry.slug}: ${entry.idSource}`);
    continue;
  }
  idCount += 1;
  validatePage(entry, 'id', pair.id);

  const enStats = countStats(pair.en);
  const idStats = countStats(pair.id);
  if (enStats.sections !== idStats.sections) {
    fail(`[${entry.slug}] Section count mismatch: en=${enStats.sections} id=${idStats.sections}`);
  }
  if (enStats.anchors.join(',') !== idStats.anchors.join(',')) {
    fail(`[${entry.slug}] Subsection anchor IDs differ: en=[${enStats.anchors}] id=[${idStats.anchors}]`);
  }
  if (enStats.tables !== idStats.tables) {
    fail(`[${entry.slug}] Table count mismatch: en=${enStats.tables} id=${idStats.tables}`);
  }
  if (enStats.codeBlocks !== idStats.codeBlocks) {
    fail(`[${entry.slug}] Code block count mismatch: en=${enStats.codeBlocks} id=${idStats.codeBlocks}`);
  }
}

// 4. Hardcoded UI string check in frontend/src/components/docs/*.tsx (enabled once ID parity is on)
if (!EN_ONLY) {
  const docsCompDir = join(FRONTEND_DIR, 'src', 'components', 'docs');
  const HARDCODED_UI = [
    '>Copy page<',
    '>Copied!<',
    '>Previous<',
    '>Next<',
    '>On this page<',
    '>Sign In<',
    '>Dashboard<',
    "aria-label='Documentation navigation'",
    "aria-label='On this page'",
    'Open documentation menu',
    'Close documentation menu'
  ];
  for (const file of readdirSync(docsCompDir).filter((f) => f.endsWith('.tsx'))) {
    const src = readFileSync(join(docsCompDir, file), 'utf8');
    for (const bad of HARDCODED_UI) {
      if (src.includes(bad)) {
        fail(`[components/docs/${file}] Hardcoded UI string detected: ${bad}`);
      }
    }
  }
}

// 5. Check docs-content.ts (llms.txt + skill.md) for stale claims and secrets
const docsContentSrc = readFileSync(join(FRONTEND_DIR, 'src', 'lib', 'docs-content.ts'), 'utf8');
if (/\b4-role\b/i.test(docsContentSrc)) {
  fail('[lib/docs-content.ts] Contains stale "4-role" claim');
}
for (const pat of SECRET_PATTERNS) {
  if (pat.test(docsContentSrc)) fail(`[lib/docs-content.ts] Matches secret-like pattern ${pat}`);
}

console.log(
  `docs-audit: manifest=${DOCS_MANIFEST.length} en=${enCount} id=${idCount} mcp_tools=${actualMcpTools} mode=${EN_ONLY ? 'en-only' : 'strict'} errors=${errors.length}`
);
if (errors.length > 0) {
  for (const err of errors) console.error(`  FAIL: ${err}`);
  process.exit(1);
}
console.log('docs_audit_ok');
