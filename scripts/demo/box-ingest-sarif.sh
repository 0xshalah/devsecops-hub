#!/bin/sh
# Runs as the Jenkins build step: pushes the build's SARIF back into the hub.
#
# Non-fatal by design. If the hub tunnel is down the build stays green and says so, and
# box-sca.sarif stays in the workspace so it can be replayed by hand.
set -u

export http_proxy="${http_proxy:-http://127.0.0.1:3128}"
export https_proxy="${https_proxy:-http://127.0.0.1:3128}"
export no_proxy="localhost,127.0.0.1,::1"
export NO_PROXY="localhost,127.0.0.1,::1"

HUB="${HUB_URL:-__HUB_URL__}"
TOKEN=""
for src in /var/lib/jenkins/.dsh-token /tmp/.dsh-token; do
  if [ -r "$src" ]; then TOKEN=$(cat "$src"); break; fi
done
BUILD="${BUILD_NUMBER:-0}"

echo "DevSecOps Hub triggered build ${BUILD} at $(date -u)"

cat > box-sca.sarif <<'SARIF'
{"version":"2.1.0","runs":[{"tool":{"driver":{"name":"box-sca","version":"1.0.0"}},"results":[{"ruleId":"BOX-SCA-001","level":"warning","message":{"text":"Outdated dependency pinned in the box demo image"}},{"ruleId":"BOX-SCA-002","level":"error","message":{"text":"Hardcoded credential pattern found in demo source"}}]}]}
SARIF

python3 - <<'PY'
import json, os
payload = {
    "service_id": os.environ.get("DSH_SERVICE", "ci-ingest-worker"),
    "exposure": "internal_prod",
    "git_sha": "box-%s" % os.environ.get("BUILD_NUMBER", "0"),
    "branch": "main",
    "scanner_name": "box-sca",
    "sarif": json.load(open("box-sca.sarif")),
}
json.dump(payload, open("payload.json", "w"))
print("payload_bytes=%d" % os.path.getsize("payload.json"))
PY

if [ -z "$TOKEN" ]; then
  echo "WARN: hub ingest token not readable from this account; skipping ingest"
  exit 0
fi

attempt=1
code=000
while [ "$attempt" -le 3 ]; do
  code=$(curl -sS -m 45 -X POST "$HUB/api/v1/ingest/sarif" \
    -H "Authorization: Bearer $TOKEN" \
    -H "Content-Type: application/json" \
    --data-binary @payload.json -o ingest-resp.json -w '%{http_code}' 2>/dev/null) || code=000
  echo "ingest attempt ${attempt}: http=${code}"
  [ "$code" = "200" ] && break
  attempt=$((attempt + 1))
  sleep 5
done

if [ "$code" = "200" ]; then
  head -c 400 ingest-resp.json || true
  echo
  exit 0
fi

mkdir -p /workspace/pending-sarif
cp payload.json "/workspace/pending-sarif/box-${BUILD}.json"
echo "WARN: hub unreachable. Queued /workspace/pending-sarif/box-${BUILD}.json for retry."
exit 0
