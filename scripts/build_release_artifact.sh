#!/usr/bin/env bash
# Build and verify immutable release artifact bundle with CycloneDX 1.5 SBOM and Ed25519 provenance.
set -euo pipefail

OUT_DIR="${1:-artifacts/release}"
PYTHON_BIN="${PYTHON:-python}"

"$PYTHON_BIN" scripts/build_release_artifact.py --out-dir "$OUT_DIR" --ephemeral-key
"$PYTHON_BIN" scripts/verify_release_artifact.py --dir "$OUT_DIR"
