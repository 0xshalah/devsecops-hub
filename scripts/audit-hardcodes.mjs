#!/usr/bin/env node
/**
 * Config & hardcode hygiene audit (Phase R6).
 *
 * Fails if project-specific InsForge URLs, placeholder.insforge.invalid, or local
 * host paths (C:/Users/Administrator) appear in runtime, build, CI, or canonical docs.
 * Historical evidence under docs/evidence/ and prompt specs are exempted.
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

const RULES = [
  {
    id: 'project-insforge-url',
    needle: 'u5svqww4.ap-southeast.insforge.app',
    reason: 'Project-specific InsForge URL must not be hardcoded in runtime, CI, or canonical docs'
  },
  {
    id: 'placeholder-insforge-url',
    needle: 'placeholder.insforge.invalid',
    reason: 'Placeholder InsForge URL must not appear in Dockerfile, compose, or env templates'
  },
  {
    id: 'windows-host-path-slash',
    needle: 'C:/Users/Administrator',
    reason: 'Personal Windows host path must not be hardcoded in runtime or build scripts'
  },
  {
    id: 'windows-host-path-backslash',
    needle: 'C:\\Users\\Administrator',
    reason: 'Personal Windows host path must not be hardcoded in runtime or build scripts'
  }
];

const SKIP_DIRS = new Set([
  '.git',
  '.next',
  '.venv',
  'venv',
  'node_modules',
  '__pycache__',
  '.pytest_cache',
  'build-reports',
  'dist',
  'coverage'
]);

function isExempt(relPosix) {
  if (relPosix.startsWith('docs/evidence/')) return true;
  if (relPosix === 'scripts/audit-hardcodes.mjs') return true;
  if (relPosix === 'AGENTS.md' || relPosix === 'GEMINI.md') return true;
  if (/^GOLDEN-PROMPT.*\.md$/i.test(relPosix)) return true;
  if (relPosix.startsWith('.insforge/') || relPosix.startsWith('.agents/')) return true;
  if (/(^|\/)\.env(\.local)?$/.test(relPosix)) return true;
  if (relPosix.endsWith('.png') || relPosix.endsWith('.jpg') || relPosix.endsWith('.ico') || relPosix.endsWith('.lock')) {
    return true;
  }
  return false;
}

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (SKIP_DIRS.has(entry.name)) continue;
    const full = path.join(dir, entry.name);
    const rel = path.relative(ROOT, full).replace(/\\/g, '/');
    if (entry.isDirectory()) {
      if (rel === 'docs/evidence' || rel === '.insforge' || rel === '.agents') continue;
      walk(full, out);
    } else if (entry.isFile() && !isExempt(rel)) {
      out.push({ full, rel });
    }
  }
  return out;
}

const files = walk(ROOT);
const violations = [];

for (const { full, rel } of files) {
  let text = '';
  try {
    const stat = fs.statSync(full);
    if (stat.size > 2 * 1024 * 1024) continue;
    text = fs.readFileSync(full, 'utf8');
  } catch {
    continue;
  }
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    for (const rule of RULES) {
      if (line.includes(rule.needle)) {
        violations.push({ file: rel, line: i + 1, rule: rule.id, reason: rule.reason });
      }
    }
  }
}

if (violations.length > 0) {
  console.error(`hardcode-audit: FAILED (${violations.length} violation(s) across ${files.length} files)`);
  for (const v of violations) {
    console.error(`  - ${v.file}:${v.line} [${v.rule}] ${v.reason}`);
  }
  process.exit(1);
}

console.log(`hardcode-audit: scanned=${files.length} violations=0`);
console.log('hardcode_audit_ok');
