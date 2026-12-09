#!/usr/bin/env node
/**
 * Push every SARIF report in a directory to the DevSecOps Hub ingest endpoint.
 *
 *   node scripts/ci/push-sca.mjs --hub https://hub.example --token <bearer> \
 *        --service <name> --dir backend/build-reports [--scanner pip-audit]
 *
 * Fails closed: exit 1 if any upload errors or any policy gate returns FAIL.
 * Cross-platform on purpose (Node fetch), so it works from a Windows Jenkins agent without bash.
 */
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

function parseArgs(argv) {
  const out = {};
  for (let i = 0; i < argv.length; i += 1) {
    const key = argv[i];
    if (!key.startsWith('--')) continue;
    out[key.slice(2)] = argv[i + 1];
    i += 1;
  }
  return out;
}

const args = parseArgs(process.argv.slice(2));
const hub = (args.hub ?? '').replace(/\/$/, '');
const token = args.token ?? '';
const service = args.service ?? 'devsecops-hub';
const dir = args.dir ?? 'backend/build-reports';
const branch = args.branch ?? process.env.GIT_BRANCH ?? 'main';
const sha = args.sha ?? process.env.GIT_COMMIT ?? '';
const runId = (args['run-id'] ?? process.env.BUILD_NUMBER ?? '').trim();

if (!hub || !token) {
  console.error('usage: push-sca.mjs --hub <url> --token <bearer> --service <name> --dir <dir>');
  process.exit(2);
}

let files = [];
try {
  files = readdirSync(dir).filter((f) => f.toLowerCase().endsWith('.sarif'));
} catch (err) {
  console.error(`cannot read ${dir}: ${err.message}`);
  process.exit(1);
}

if (files.length === 0) {
  console.log(`no SARIF reports in ${dir}; nothing to push`);
  process.exit(0);
}

let blocking = 0;

for (const file of files) {
  const path = join(dir, file);
  if (statSync(path).size === 0) {
    console.log(`skip ${file}: empty`);
    continue;
  }
  const scanner = file.replace(/^sca-/, '').replace(/\.sarif$/i, '') || 'sarif';
  const body = {
    service_name: service,
    scanner_name: scanner,
    branch,
    git_sha: String(sha).slice(0, 12),
    ...(runId ? { external_run_id: runId } : {}),
    sarif: JSON.parse(readFileSync(path, 'utf8'))
  };

  let response;
  try {
    response = await fetch(`${hub}/api/v1/ingest/sarif`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify(body)
    });
  } catch (err) {
    console.error(`${file}: transport error ${err.message}`);
    blocking += 1;
    continue;
  }

  const text = await response.text();
  if (!response.ok) {
    console.error(`${file}: HTTP ${response.status} ${text.slice(0, 200)}`);
    blocking += 1;
    continue;
  }

  let decision = 'unknown';
  try {
    decision = JSON.parse(text)?.gate?.decision ?? 'unknown';
  } catch {
    /* keep unknown */
  }
  console.log(`${file}: HTTP ${response.status} gate=${decision}`);
  if (decision === 'FAIL') blocking += 1;
}

if (blocking > 0) {
  console.error(`${blocking} report(s) failed the policy gate`);
  process.exit(1);
}
console.log('all reported scans passed the policy gate');
