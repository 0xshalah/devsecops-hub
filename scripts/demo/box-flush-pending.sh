#!/bin/sh
# Runs on the CI machine: retries SARIF payloads that could not reach the hub during a build.
# The build step writes them to /workspace/pending-sarif; this loop drains that folder whenever
# the hub tunnel is healthy again. Run once with setsid nohup so it survives the shell.
set -u

DIR=/workspace/pending-sarif
HUB="__HUB_URL__"
mkdir -p "$DIR"

token=""
for src in /var/lib/jenkins/.dsh-token /tmp/.dsh-token; do
  if [ -r "$src" ]; then token=$(cat "$src"); break; fi
done
[ -z "$token" ] && exit 0

while true; do
  for f in "$DIR"/*.json; do
    [ -e "$f" ] || continue
    code=$(curl -s -o /dev/null -m 45 -w '%{http_code}' -X POST "$HUB/api/v1/ingest/sarif" \
      -H "Authorization: Bearer $token" -H 'Content-Type: application/json' \
      --data-binary "@$f" 2>/dev/null)
    if [ "$code" = "200" ]; then
      rm -f "$f"
      echo "$(date -u) flushed $f"
    fi
  done
  sleep 60
done
