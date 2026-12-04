#!/usr/bin/env bash
# Fail if a tracked file contains a high-confidence secret pattern.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

PATTERNS='(AKIA[0-9A-Z]{16}|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|xox[baprs]-[0-9A-Za-z-]{10,}|sk_live_[0-9A-Za-z]{16,}|dsh_mcp_[A-Za-z0-9_-]{24,})'
HITS="$(git grep -nE "$PATTERNS" -- . \
  ':!backend/tests/*' ':!frontend/src/**' ':!docs/**' ':!*.example' ':!*.md' || true)"

if [[ -n "$HITS" ]]; then
  echo "secret_scan_failed" >&2
  echo "$HITS" >&2
  exit 1
fi
echo "secret_scan_ok"
