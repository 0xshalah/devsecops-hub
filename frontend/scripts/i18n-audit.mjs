#!/usr/bin/env node
/**
 * i18n audit: parses the dictionary slices and reports
 *  - keys present in EN but missing in ID (and the reverse)
 *  - Indonesian values containing an em dash (forbidden by the +62 style guide)
 *  - values that are identical in EN and ID (possible untranslated leftovers)
 *
 * Usage: node scripts/i18n-audit.mjs
 */
import { readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = join(dirname(fileURLToPath(import.meta.url)), '..', 'src', 'lib', 'i18n', 'dictionaries', 'slices');

// Values may sit on the same line as the key or wrap to the next line, so scan the whole file.
const ENTRY = /'([^'\\\n]+)':\s*(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")/g;

function parse(file) {
  const out = new Map();
  const text = readFileSync(join(dir, file), 'utf8');
  for (const m of text.matchAll(ENTRY)) out.set(m[1], m[2] ?? m[3] ?? '');
  return out;
}

const files = readdirSync(dir);
const slices = [...new Set(files.map((f) => f.replace(/^(en|id)\./, '')).map((f) => f.replace(/\.ts$/, '')))];

let total = 0;
let problems = 0;

for (const slice of slices.filter((s) => s !== 'en' && s !== 'id')) {
  const en = parse(`en.${slice}.ts`);
  const id = parse(`id.${slice}.ts`);
  total += en.size;

  const missingId = [...en.keys()].filter((k) => !id.has(k));
  const orphanId = [...id.keys()].filter((k) => !en.has(k));
  const emDash = [...id.entries()].filter(([, v]) => v.includes('\u2014'));
  const same = [...en.entries()].filter(([k, v]) => id.has(k) && id.get(k) === v && v.length > 3);

  const issues = missingId.length + orphanId.length + emDash.length;
  problems += issues;

  console.log(
    `${slice.padEnd(15)} en=${String(en.size).padStart(4)} id=${String(id.size).padStart(4)}` +
      `${missingId.length ? `  missing-id=${missingId.length}` : ''}` +
      `${orphanId.length ? `  orphan-id=${orphanId.length}` : ''}` +
      `${emDash.length ? `  EM-DASH=${emDash.length}` : ''}`
  );

  for (const k of missingId.slice(0, 8)) console.log(`   - missing id: ${k}`);
  for (const k of orphanId.slice(0, 8)) console.log(`   - orphan id key: ${k}`);
  for (const [k, v] of emDash.slice(0, 8)) console.log(`   ! em dash: ${k} => ${v}`);
  if (same.length) console.log(`   ~ ${same.length} values identical in EN/ID (review if intentional)`);
}

console.log(`\nkeys: ${total} | blocking issues: ${problems}`);
process.exit(problems === 0 ? 0 : 1);
