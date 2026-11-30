#!/usr/bin/env bash
# Push a SARIF report to the DevSecOps Hub control plane.
#
# Usage:
#   scripts/ci/ingest-sarif.sh <sarif-file> --hub <url> --token <bearer> \
#       [--service <name>] [--scanner <name>] [--branch <name>] [--sha <git-sha>] \
#       [--webhook-secret <hmac-secret>] [--exposure internet_facing_prod]
#
# - <service> defaults to the repository name (the backend resolves service_id by name, not UUID).
# - When --webhook-secret is given the body is signed (X-DSH-Signature / X-DSH-Timestamp) so the
#   fail-closed replay guard accepts it.
# - Exits non-zero when the policy gate verdict is FAIL, so the CI stage fails closed.
set -euo pipefail

SARIF_FILE="${1:-}"
if [[ -z "$SARIF_FILE" || ! -f "$SARIF_FILE" ]]; then
  echo "usage: $0 <sarif-file> --hub <url> --token <bearer> [options]" >&2
  exit 2
fi
shift

HUB=""
TOKEN=""
SERVICE="$(basename "$(git rev-parse --show-toplevel 2>/dev/null || pwd)")"
SCANNER="sarif"
BRANCH="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo main)"
SHA="$(git rev-parse --short HEAD 2>/dev/null || echo '')"
SECRET=""
EXPOSURE="internal_prod"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --hub) HUB="$2"; shift 2 ;;
    --token) TOKEN="$2"; shift 2 ;;
    --service) SERVICE="$2"; shift 2 ;;
    --scanner) SCANNER="$2"; shift 2 ;;
    --branch) BRANCH="$2"; shift 2 ;;
    --sha) SHA="$2"; shift 2 ;;
    --webhook-secret) SECRET="$2"; shift 2 ;;
    --exposure) EXPOSURE="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

[[ -n "$HUB" && -n "$TOKEN" ]] || { echo "--hub and --token are required" >&2; exit 2; }

BODY_FILE="$(mktemp)"
trap 'rm -f "$BODY_FILE"' EXIT

python3 - "$SARIF_FILE" "$BODY_FILE" "$SERVICE" "$SCANNER" "$BRANCH" "$SHA" "$EXPOSURE" <<'PY'
import json, sys

sarif_path, out_path, service, scanner, branch, sha, exposure = sys.argv[1:8]
sarif = json.load(open(sarif_path, encoding="utf-8"))
payload = {
    "service_id": service,
    "exposure": exposure,
    "scanner_name": scanner,
    "branch": branch,
    "git_sha": sha,
    "sarif": sarif,
}
json.dump(payload, open(out_path, "w", encoding="utf-8"))
PY

declare -a HEADERS=(-H "Content-Type: application/json" -H "Authorization: Bearer ${TOKEN}")
if [[ -n "$SECRET" ]]; then
  TS="$(date +%s)"
  SIG="$(python3 - "$BODY_FILE" "$TS" "$SECRET" <<'PY'
import hashlib, hmac, sys
body = open(sys.argv[1], "rb").read()
ts = sys.argv[2].encode()
secret = sys.argv[3].encode()
print("sha256=" + hmac.new(secret, ts + b"." + body, hashlib.sha256).hexdigest())
PY
)"
  HEADERS+=(-H "X-DSH-Timestamp: ${TS}" -H "X-DSH-Signature: ${SIG}")
fi

RESPONSE_FILE="$(mktemp)"
trap 'rm -f "$BODY_FILE" "$RESPONSE_FILE"' EXIT

HTTP_CODE="$(curl -sS -o "$RESPONSE_FILE" -w '%{http_code}' \
  -X POST "${HUB%/}/api/v1/ingest/sarif" \
  "${HEADERS[@]}" --data-binary "@${BODY_FILE}")"

echo "ingest HTTP ${HTTP_CODE}"
cat "$RESPONSE_FILE"; echo

if [[ "$HTTP_CODE" != "200" ]]; then
  echo "ingest failed" >&2
  exit 1
fi

DECISION="$(python3 -c "import json,sys;print((json.load(open(sys.argv[1])).get('gate') or {}).get('decision',''))" "$RESPONSE_FILE")"
echo "policy gate: ${DECISION:-unknown}"
if [[ "$DECISION" == "FAIL" ]]; then
  echo "policy gate FAILED: release blocked" >&2
  exit 1
fi
