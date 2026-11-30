#!/usr/bin/env node
/**
 * Convert SCA output to SARIF 2.1.0 so the DevSecOps Hub policy gate can ingest it.
 *
 *   node scripts/ci/sca-to-sarif.mjs node   <bun-audit.json>   <out.sarif> [target]
 *   node scripts/ci/sca-to-sarif.mjs python <pip-audit.json>  <out.sarif> [target]
 *
 * `target` is the file recorded as the finding location (defaults to bun.lock / requirements.txt).
 * Exit code: 0 when the SARIF was written, even if vulnerabilities were found. The control plane
 * (or the Jenkins threshold below) decides whether the release is blocked.
 */
import { readFileSync, writeFileSync } from 'node:fs';

const [, , kind, inputPath, outputPath, targetArg] = process.argv;

if (!kind || !inputPath || !outputPath) {
  console.error('usage: sca-to-sarif.mjs <node|python> <input.json> <out.sarif> [target]');
  process.exit(2);
}

const LEVEL_BY_SEVERITY = {
  critical: 'error',
  high: 'error',
  moderate: 'warning',
  medium: 'warning',
  low: 'note',
  info: 'note'
};

/** npm/bun severity → CVSS-ish score, used as security-severity so RBVM can rank it. */
const SCORE_BY_SEVERITY = { critical: 9.5, high: 8.0, moderate: 5.5, medium: 5.5, low: 2.0, info: 0.0 };

function baseSarif(tool, rules, results) {
  return {
    $schema: 'https://json.schemastore.org/sarif-2.1.0.json',
    version: '2.1.0',
    runs: [
      {
        tool: {
          driver: {
            name: tool,
            informationUri: 'https://github.com/0xshalah/devsecops-hub',
            rules
          }
        },
        results
      }
    ]
  };
}

function buildNode(payload, target) {
  const rules = new Map();
  const results = [];

  for (const [pkg, advisories] of Object.entries(payload)) {
    for (const adv of Array.isArray(advisories) ? advisories : []) {
      const ruleId = String(adv.id ?? adv.url ?? `${pkg}-advisory`);
      const score = Number(adv.cvss?.score) || SCORE_BY_SEVERITY[adv.severity] || 5.0;
      if (!rules.has(ruleId)) {
        rules.set(ruleId, {
          id: ruleId,
          name: adv.title ?? ruleId,
          shortDescription: { text: adv.title ?? ruleId },
          helpUri: adv.url ?? undefined,
          properties: {
            'security-severity': String(score),
            cwe: adv.cwe ?? [],
            tags: ['security', 'sca', 'node', adv.severity ?? 'unknown']
          }
        });
      }
      results.push({
        ruleId,
        level: LEVEL_BY_SEVERITY[String(adv.severity ?? '').toLowerCase()] ?? 'warning',
        message: {
          text: `${pkg} ${adv.vulnerable_versions ?? ''} is affected: ${adv.title ?? ruleId}`.trim()
        },
        locations: [
          {
            physicalLocation: {
              artifactLocation: { uri: target },
              region: { startLine: 1 }
            }
          }
        ],
        properties: { package: pkg, severity: adv.severity ?? null, advisory: adv.url ?? null }
      });
    }
  }

  return baseSarif('bun audit', [...rules.values()], results);
}

function buildPython(payload, target) {
  const rules = new Map();
  const results = [];

  for (const dep of payload.dependencies ?? []) {
    for (const vuln of dep.vulns ?? []) {
      const ruleId = String(vuln.id ?? 'PY-VULN');
      const aliases = (vuln.aliases ?? []).filter((a) => String(a).startsWith('CVE-'));
      if (!rules.has(ruleId)) {
        rules.set(ruleId, {
          id: ruleId,
          name: aliases[0] ?? ruleId,
          shortDescription: { text: aliases[0] ?? ruleId },
          properties: { tags: ['security', 'sca', 'python'], aliases: vuln.aliases ?? [] }
        });
      }
      results.push({
        ruleId,
        level: 'error',
        message: {
          text: `${dep.name} ${dep.version} is affected by ${ruleId}${
            vuln.fix_versions?.length ? ` (fix: ${vuln.fix_versions.join(', ')})` : ''
          }`
        },
        locations: [
          {
            physicalLocation: {
              artifactLocation: { uri: target },
              region: { startLine: 1 }
            }
          }
        ],
        properties: { package: dep.name, version: dep.version, aliases: vuln.aliases ?? [] }
      });
    }
  }

  return baseSarif('pip-audit', [...rules.values()], results);
}

const raw = JSON.parse(readFileSync(inputPath, 'utf8'));
const target = targetArg ?? (kind === 'python' ? 'requirements.txt' : 'bun.lock');
const sarif = kind === 'python' ? buildPython(raw, target) : buildNode(raw, target);
writeFileSync(outputPath, JSON.stringify(sarif, null, 2));

const count = sarif.runs[0].results.length;
console.log(`${kind}: ${count} result(s) → ${outputPath}`);
if (count === 0) console.log('No known vulnerabilities in the audited dependency set.');
