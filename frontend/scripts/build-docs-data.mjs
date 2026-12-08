#!/usr/bin/env node
/**
 * Build-time parser & bundler for canonical public Markdown docs.
 * Reads `frontend/src/lib/docs/manifest.ts` + `docs/public/{en,id}/<slug>.md`
 * and writes deterministic JSON to `frontend/src/lib/docs/docs-bundle.json`.
 */
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { DOCS_MANIFEST } from '../src/lib/docs/manifest.ts';

const SCRIPT_DIR = dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = resolve(SCRIPT_DIR, '..');
const REPO_ROOT = resolve(FRONTEND_DIR, '..');
const OUTPUT_PATH = join(FRONTEND_DIR, 'src', 'lib', 'docs', 'docs-bundle.json');

export function slugifyHeading(text) {
  return text
    .toLowerCase()
    .replace(/[`*_~]/g, '')
    .replace(/[^a-z0-9\s-]/g, '')
    .trim()
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-');
}

export function parseFrontmatter(raw) {
  const normalized = raw.replace(/\r\n/g, '\n');
  if (!normalized.startsWith('---\n')) {
    throw new Error('Missing YAML frontmatter delimiter ---');
  }
  const endIdx = normalized.indexOf('\n---\n', 4);
  if (endIdx === -1) {
    throw new Error('Unterminated YAML frontmatter block');
  }
  const metaBlock = normalized.slice(4, endIdx);
  const body = normalized.slice(endIdx + 5).trim();
  const meta = {};
  for (const line of metaBlock.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const colonIdx = trimmed.indexOf(':');
    if (colonIdx === -1) continue;
    const key = trimmed.slice(0, colonIdx).trim();
    let val = trimmed.slice(colonIdx + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    meta[key] = val;
  }
  return { meta, body };
}

function splitTableRow(line) {
  return line
    .trim()
    .replace(/^\|/, '')
    .replace(/\|$/, '')
    .split('|')
    .map((cell) => cell.trim());
}

function parseMarkdownBlocks(lines) {
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed) {
      i += 1;
      continue;
    }

    // Fenced code block
    if (trimmed.startsWith('```')) {
      const info = trimmed.slice(3).trim();
      const langMatch = info.match(/^([a-zA-Z0-9_-]+)/);
      const language = langMatch ? langMatch[1] : 'text';
      const titleMatch = info.match(/title="([^"]+)"/);
      const label = titleMatch ? titleMatch[1] : language.toUpperCase();
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      blocks.push({ type: 'code', label, language, code: codeLines.join('\n') });
      continue;
    }

    // Subheading ###
    if (trimmed.startsWith('### ')) {
      blocks.push({ type: 'subheading', text: trimmed.slice(4).trim() });
      i += 1;
      continue;
    }

    // Callout / blockquote
    if (trimmed.startsWith('>')) {
      const quoteLines = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ''));
        i += 1;
      }
      let kind = 'note';
      const first = quoteLines[0] ?? '';
      const marker = first.match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*(.*)$/i);
      if (marker) {
        kind = marker[1].toLowerCase();
        quoteLines[0] = marker[2];
      }
      const text = quoteLines.filter(Boolean).join(' ').trim();
      blocks.push({ type: 'callout', kind, text });
      continue;
    }

    // GFM Table
    if (trimmed.startsWith('|') && i + 1 < lines.length && /^\|\s*[-:]+/.test(lines[i + 1].trim())) {
      const headers = splitTableRow(lines[i]);
      i += 2; // skip header + separator
      const rows = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        rows.push(splitTableRow(lines[i]));
        i += 1;
      }
      blocks.push({ type: 'table', headers, rows });
      continue;
    }

    // Unordered list
    if (/^[-*]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*]\s+/, '').trim());
        i += 1;
      }
      blocks.push({ type: 'list', ordered: false, items });
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, '').trim());
        i += 1;
      }
      blocks.push({ type: 'list', ordered: true, items });
      continue;
    }

    // Paragraph (collect consecutive non-special lines)
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() !== '' &&
      !lines[i].trim().startsWith('```') &&
      !lines[i].trim().startsWith('### ') &&
      !lines[i].trim().startsWith('>') &&
      !lines[i].trim().startsWith('|') &&
      !/^[-*]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push({ type: 'paragraph', text: paraLines.join(' ') });
  }

  return blocks;
}

export function parseDocMarkdown(raw, manifestEntry) {
  const { meta, body } = parseFrontmatter(raw);
  const lines = body.split('\n');
  const subsections = [];
  let currentHeading = null;
  let currentId = null;
  let currentLines = [];

  function flush() {
    if (!currentHeading) return;
    subsections.push({
      id: currentId,
      heading: currentHeading,
      blocks: parseMarkdownBlocks(currentLines)
    });
  }

  for (const line of lines) {
    const h2 = line.match(/^##\s+(.+)$/);
    if (h2) {
      flush();
      const rawHeading = h2[1].trim();
      const idMatch = rawHeading.match(/\s+\{#([a-z0-9-]+)\}$/);
      if (idMatch) {
        currentHeading = rawHeading.slice(0, idMatch.index).trim();
        currentId = idMatch[1];
      } else {
        currentHeading = rawHeading;
        currentId = slugifyHeading(rawHeading);
      }
      currentLines = [];
    } else if (currentHeading !== null) {
      currentLines.push(line);
    }
  }
  flush();

  // Strip {#id} markers from copy-page rawMarkdown so pasted Markdown is clean.
  const cleanBody = body.replace(/^(##\s+.+?)\s+\{#[a-z0-9-]+\}$/gm, '$1');
  const rawMarkdown = [
    `# ${meta.title || ''}`,
    '',
    `> ${meta.summary || ''}`,
    '',
    `Status: ${meta.status || manifestEntry.status} | Owner: ${meta.owner || ''} | Last verified: ${meta.lastVerifiedCommit || manifestEntry.lastVerifiedCommit}`,
    '',
    cleanBody
  ].join('\n');

  return {
    slug: manifestEntry.slug,
    group: manifestEntry.group,
    order: manifestEntry.order,
    status: meta.status || manifestEntry.status,
    owner: meta.owner || '',
    audience: meta.audience || '',
    title: meta.title || '',
    shortTitle: meta.shortTitle || meta.title || '',
    summary: meta.summary || '',
    lastVerifiedCommit: meta.lastVerifiedCommit || manifestEntry.lastVerifiedCommit,
    evidence: [...manifestEntry.evidence],
    ...(manifestEntry.showAgentCard ? { showAgentCard: true } : {}),
    subsections,
    rawMarkdown
  };
}

export function buildDocsBundle() {
  const pages = {};
  for (const entry of DOCS_MANIFEST) {
    const enAbs = join(REPO_ROOT, entry.enSource);
    if (!existsSync(enAbs)) {
      throw new Error(`Missing English doc source: ${entry.enSource}`);
    }
    const enData = parseDocMarkdown(readFileSync(enAbs, 'utf8'), entry);
    const pair = { en: enData };

    const idAbs = join(REPO_ROOT, entry.idSource);
    if (existsSync(idAbs)) {
      pair.id = parseDocMarkdown(readFileSync(idAbs, 'utf8'), entry);
    }
    pages[entry.slug] = pair;
  }
  return { version: 1, pages };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const bundle = buildDocsBundle();
  const serialized = `${JSON.stringify(bundle, null, 2)}\n`;
  writeFileSync(OUTPUT_PATH, serialized, 'utf8');
  const enCount = Object.keys(bundle.pages).length;
  const idCount = Object.values(bundle.pages).filter((p) => Boolean(p.id)).length;
  console.log(`docs-bundle built: en=${enCount} id=${idCount} -> ${OUTPUT_PATH}`);
}
