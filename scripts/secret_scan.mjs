#!/usr/bin/env node
// Cross-platform secret scan for tracked files. Exit 1 on a high-confidence hit.
import { spawnSync } from 'node:child_process';

const pattern =
  '(AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|xox[baprs]-[0-9A-Za-z-]{10,}|sk_live_[0-9A-Za-z]{16,}|dsh_mcp_[A-Za-z0-9_-]{24,})';

const result = spawnSync(
  'git',
  [
    'grep',
    '-nE',
    pattern,
    '--',
    '.',
    ':!backend/tests/*',
    ':!frontend/src/**',
    ':!docs/**',
    ':!*.example',
    ':!*.md'
  ],
  { encoding: 'utf8' }
);

if (result.error) {
  console.error(`secret_scan_error: ${result.error.message}`);
  process.exit(2);
}
if (result.status === 0) {
  console.error('secret_scan_failed');
  console.error(result.stdout.trim());
  process.exit(1);
}
if (result.status !== 1) {
  console.error(`secret_scan_git_error: status ${result.status}`);
  console.error(result.stderr.trim());
  process.exit(2);
}
console.log('secret_scan_ok');
