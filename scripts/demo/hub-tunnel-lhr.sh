#!/usr/bin/env bash
# Keeps a public HTTPS tunnel to the LOCAL hub backend (:8000) alive via localhost.run.
#
# Used when serveo starts refusing this host (it returns 502 for every request once it
# throttles a free client). localhost.run is a plain SSH reverse tunnel, no binary needed.
#
# Usage:  bash scripts/demo/hub-tunnel-lhr.sh [local_port]
# Output: scripts/demo/hub_url.txt
set -u

PORT="${1:-8000}"
HERE="$(cd "$(dirname "$0")" && pwd)"
URLFILE="$HERE/hub_url.txt"
LOG="$HERE/hub-tunnel-lhr.log"
: > "$LOG"

while true; do
  ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
      -o ExitOnForwardFailure=yes \
      -o ServerAliveInterval=15 -o ServerAliveCountMax=2 \
      -R "80:127.0.0.1:${PORT}" nokey@localhost.run >> "$LOG" 2>&1 &
  pid=$!

  i=0
  while [ "$i" -lt 40 ]; do
    url=$(grep -oE 'https://[a-z0-9]+\.app\.lhr\.life' "$LOG" | tail -1)
    if [ -n "$url" ]; then
      printf '%s' "$url" > "$URLFILE"
      echo "$(date -u +%FT%TZ) tunnel up: $url"
      while kill -0 "$pid" 2>/dev/null; do
        curl -s -o /dev/null -m 15 "$url/health" 2>/dev/null
        sleep 40
      done
      break
    fi
    i=$((i + 1))
    sleep 2
  done

  wait "$pid" 2>/dev/null
  echo "$(date -u +%FT%TZ) tunnel dropped, reconnecting"
  sleep 3
done
