#!/usr/bin/env bash
# Keeps a public HTTPS tunnel to the LOCAL hub backend (:8000) alive.
#
# Why: the local hub must be reachable from the CI machine (for example a Jenkins in a
# Simular box) so a finished build can push its SARIF back. serveo hands out a random
# hostname on every reconnect and drops idle tunnels, so this loop restarts it and
# records the current URL in hub_url.txt next to this script.
#
# Usage:  bash scripts/demo/hub-tunnel.sh [local_port]
# Output: scripts/demo/hub_url.txt  (current public URL)
set -u

PORT="${1:-8000}"
HERE="$(cd "$(dirname "$0")" && pwd)"
URLFILE="$HERE/hub_url.txt"
LOG="$HERE/hub-tunnel.log"
: > "$LOG"

while true; do
  ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
      -o ExitOnForwardFailure=yes \
      -o ServerAliveInterval=15 -o ServerAliveCountMax=2 \
      -R "80:localhost:${PORT}" serveo.net >> "$LOG" 2>&1 &
  pid=$!

  i=0
  while [ "$i" -lt 30 ]; do
    url=$(tail -5 "$LOG" | grep -oE 'https://[a-z0-9-]+\.serveousercontent\.com' | tail -1)
    if [ -n "$url" ]; then
      printf '%s' "$url" > "$URLFILE"
      echo "$(date -u +%FT%TZ) tunnel up: $url"
      # keep it warm: serveo closes tunnels that go idle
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
