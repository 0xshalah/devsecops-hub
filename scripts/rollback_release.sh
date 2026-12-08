#!/usr/bin/env bash
set -euo pipefail
PYTHON_BIN="${PYTHON:-python}"
"$PYTHON_BIN" scripts/rollback_release.py "$@"
