#!/usr/bin/env node
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const METRICS_PATH = path.join(ROOT, 'docs', 'evidence', 'readme', 'metrics.json');
const ARCH_PATH = path.join(ROOT, 'docs', 'capstone', 'architecture.md');

const REQUIRED_SECTIONS = {
  'README.md': [
    'Verified status',
    'Capstone context',
    'Problem statement, objectives, and scope',
    'Architecture and pipeline',
    'Five capstone claims and visual proof',
    'Quickstart (zero-setup Docker demo)',
    'Examiner 5-step demo',
    'Security standards mapping',
    'Repository map and documentation index',
    'Verification commands and expected results',
    'Limitations and non-goals',
    'Credits and repository notice',
  ],
  'README.id.md': [
    'Status terverifikasi',
    'Konteks capstone',
    'Rumusan masalah, tujuan, dan ruang lingkup',
    'Arsitektur dan pipeline',
    'Lima klaim capstone dan bukti visual',
    'Mulai cepat (demo Docker tanpa setup)',
    'Panduan demo 5 langkah untuk penguji',
    'Pemetaan standar keamanan siber',
    'Peta repositori dan indeks dokumentasi',
    'Perintah verifikasi dan hasil yang diharapkan',
    'Batasan dan hal di luar tujuan proyek',
    'Kredit dan catatan repositori',
  ],
};

const REQUIRED_CLAIM_LINKS = [
  'docs/evidence/capstone/pipeline-red.txt',
  'docs/evidence/capstone/pipeline-red.png',
  'docs/evidence/capstone/pipeline-green.txt',
  'docs/evidence/capstone/pipeline-green.png',
  'docs/evidence/capstone/staging-ps.txt',
  'docs/evidence/capstone/staging-deploy.log',
  'docs/evidence/capstone/staging-status.png',
  'docs/evidence/capstone/smoke-green.txt',
  'docs/evidence/capstone/rollback.txt',
  'docs/evidence/capstone/zap/zap-baseline.html',
  'docs/evidence/capstone/zap/zap-baseline.json',
  'docs/evidence/capstone/zap/SUMMARY.md',
];

const FORBIDDEN_PHRASES = [
  /\bproduction[- ]ready\b/i,
  /\bzap clean\b/i,
  /\bzero vulnerabilities\b/i,
  /\bfully compliant\b/i,
  /\bpen[- ]tested\b/i,
];

function readUtf8Strict(filePath, errors) {
  if (!fs.existsSync(filePath)) {
    errors.push(`Missing file: ${path.relative(ROOT, filePath)}`);
    return '';
  }
  try {
    const buf = fs.readFileSync(filePath);
    return new TextDecoder('utf-8', { fatal: true }).decode(buf);
  } catch (err) {
    errors.push(`Invalid UTF-8 in ${path.relative(ROOT, filePath)}: ${err.message}`);
    return '';
  }
}

function extractH2Headings(content) {
  const headings = [];
  let inFence = false;
  for (const line of content.split(/\r?\n/)) {
    if (line.trim().startsWith('```')) {
      inFence = !inFence;
      continue;
    }
    if (!inFence && line.startsWith('## ')) {
      headings.push(line.slice(3).trim());
    }
  }
  return headings;
}

function extractRelativeTargets(content) {
  const targets = [];
  const mdRegex = /!?\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g;
  const htmlRegex = /\b(?:src|href)="([^"]+)"/g;

  for (const regex of [mdRegex, htmlRegex]) {
    let match;
    while ((match = regex.exec(content)) !== null) {
      const raw = match[1].trim();
      if (/^(https?:|mailto:|#)/i.test(raw)) continue;
      const clean = raw.split('#')[0].split('?')[0];
      if (!clean) continue;
      targets.push({ raw, clean });
    }
  }
  return targets;
}

function checkHygiene(fileName, content, errors) {
  if (/(â€”|Ã|Â|\uFFFD)/.test(content)) {
    errors.push(`${fileName}: mojibake or replacement character detected`);
  }
  if (/[\u2014\u2013]/.test(content)) {
    errors.push(`${fileName}: em dash or en dash detected`);
  }
  if (/\b302\b/.test(content)) {
    errors.push(`${fileName}: stale test count 302 detected`);
  }
  for (const pattern of FORBIDDEN_PHRASES) {
    if (pattern.test(content)) {
      errors.push(`${fileName}: forbidden marketing phrase matched ${pattern}`);
    }
  }
}

function checkMetrics(fileName, content, metrics, errors) {
  const durationFormatted = Number(metrics.jenkins_duration_ms).toLocaleString('en-US');
  const expectedTokens = [
    `${metrics.tests_passed} passed`,
    `\`${metrics.docs_en}\``,
    `\`${metrics.docs_id}\``,
    `${metrics.i18n_keys}`,
    `${metrics.clean_room_gates}`,
    `\`${metrics.artifacts}\``,
    `${metrics.cold_start_seconds}s`,
    `${metrics.cached_start_seconds}s`,
    `${metrics.warm_seconds}s`,
    `${metrics.reset_seconds}s`,
    `${durationFormatted} ms`,
    `${metrics.rollback_seconds}s`,
    `${metrics.rollforward_seconds}s`,
    `${metrics.zap_high} High`,
    `${metrics.zap_medium} Medium`,
    `${metrics.zap_low} Low`,
    `${metrics.zap_info} Info`,
  ];

  for (const token of expectedTokens) {
    if (!content.includes(token)) {
      errors.push(`${fileName}: missing expected metric token "${token}" from metrics.json`);
    }
  }
}

function checkClaimTables(fileName, content, sectionNames, errors) {
  const lines = content.split(/\r?\n/);
  let currentSection = '';
  for (const line of lines) {
    if (line.startsWith('## ')) {
      currentSection = line.slice(3).trim();
      continue;
    }
    if (!sectionNames.includes(currentSection)) continue;
    const trimmed = line.trim();
    if (!trimmed.startsWith('|') || trimmed.startsWith('|---') || trimmed.startsWith('| Check') || trimmed.startsWith('| Pemeriksaan') || trimmed.startsWith('| #')) {
      continue;
    }
    if (!/\]\(\.\//.test(trimmed)) {
      errors.push(`${fileName}: bare claim row without relative evidence link in "${currentSection}": ${trimmed.slice(0, 80)}`);
    }
  }
}

function auditReadmeFile(fileName, metrics, errors) {
  const fullPath = path.join(ROOT, fileName);
  const content = readUtf8Strict(fullPath, errors);
  if (!content) return { headings: [], links: [], broken: [] };

  checkHygiene(fileName, content, errors);
  checkMetrics(fileName, content, metrics, errors);

  const headings = extractH2Headings(content);
  for (const req of REQUIRED_SECTIONS[fileName]) {
    if (!headings.includes(req)) {
      errors.push(`${fileName}: missing required section "## ${req}"`);
    }
  }

  const targets = extractRelativeTargets(content);
  const normalizedTargets = new Set();
  const broken = [];
  for (const { clean } of targets) {
    const resolved = path.resolve(ROOT, clean);
    const rel = path.relative(ROOT, resolved).replace(/\\/g, '/');
    normalizedTargets.add(rel);
    if (!fs.existsSync(resolved)) {
      broken.push(clean);
      errors.push(`${fileName}: broken relative path "${clean}"`);
    }
  }

  for (const claimPath of REQUIRED_CLAIM_LINKS) {
    if (!normalizedTargets.has(claimPath)) {
      errors.push(`${fileName}: missing required claim evidence link "${claimPath}"`);
    }
  }

  const claimSections = fileName === 'README.md'
    ? ['Verified status', 'Five capstone claims and visual proof']
    : ['Status terverifikasi', 'Lima klaim capstone dan bukti visual'];
  checkClaimTables(fileName, content, claimSections, errors);

  return { headings, links: targets.map((t) => t.clean), broken };
}

function main() {
  const errors = [];
  const metricsText = readUtf8Strict(METRICS_PATH, errors);
  const metrics = metricsText ? JSON.parse(metricsText) : null;

  const archContent = readUtf8Strict(ARCH_PATH, errors);
  if (archContent && /\b302\b/.test(archContent)) {
    errors.push('docs/capstone/architecture.md: stale test count 302 detected');
  }

  const en = metrics ? auditReadmeFile('README.md', metrics, errors) : { headings: [], links: [], broken: [] };
  const id = metrics ? auditReadmeFile('README.id.md', metrics, errors) : { headings: [], links: [], broken: [] };

  if (en.headings.length !== id.headings.length) {
    errors.push(`Section count mismatch: README.md has ${en.headings.length} H2 headings, README.id.md has ${id.headings.length}`);
  }

  const totalLinks = en.links.length + id.links.length;
  const totalBroken = en.broken.length + id.broken.length;

  if (process.argv.includes('--json')) {
    console.log(JSON.stringify({
      ok: errors.length === 0,
      en_h2: en.headings.length,
      id_h2: id.headings.length,
      en_links: en.links,
      id_links: id.links,
      total_links: totalLinks,
      broken: totalBroken,
      errors,
    }, null, 2));
  } else {
    console.log(`readme-audit: en_h2=${en.headings.length} id_h2=${id.headings.length} links=${totalLinks} broken=${totalBroken} errors=${errors.length}`);
    for (const err of errors) {
      console.error(`  - ${err}`);
    }
    if (errors.length === 0) {
      console.log('readme_audit_ok');
    }
  }

  process.exit(errors.length === 0 ? 0 : 1);
}

main();
