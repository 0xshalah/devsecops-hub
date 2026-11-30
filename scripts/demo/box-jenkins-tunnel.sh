#!/bin/sh
# Runs on the CI machine (e.g. a Simular box) and keeps Jenkins reachable from the hub.
#
# Why a tunnel: the box has no public IP and its egress goes through an HTTP proxy, so
# cloudflared cannot dial its edge. An SSH reverse tunnel through that proxy does work.
#
# What it does, in a loop:
#   1. start `ssh -R 80:localhost:8080 serveo.net`
#   2. parse the public URL and write it to /workspace/jenkins_url.txt
#   3. PATCH the hub connector so its base_url follows the new URL (serveo URLs rotate
#      on every reconnect)
#   4. ping the hub tunnel every 45 s, because serveo closes idle tunnels
#
# Fill in the three placeholders before use:
#   __HUB_URL__        public URL of the hub backend (see scripts/demo/hub-tunnel.sh)
#   __CONNECTOR_ID__   id of the Jenkins connector in the hub
#   __WORKSPACE_ID__   workspace id that owns the connector
set -u

LOG=/workspace/jenkins_tunnel.log
URLF=/workspace/jenkins_url.txt
HUB="__HUB_URL__"
CONNECTOR=__CONNECTOR_ID__
WS=__WORKSPACE_ID__

keepalive() {
  while true; do
    curl -s -o /dev/null -m 20 "$HUB/health" 2>/dev/null
    sleep 45
  done
}

register() {
  url=$1
  token=""
  # The hub token lives next to the Jenkins home, readable only by the Jenkins account.
  for src in /var/lib/jenkins/.dsh-token /tmp/.dsh-token; do
    if [ -r "$src" ]; then token=$(cat "$src"); break; fi
  done
  [ -z "$token" ] && return 0
  code=$(curl -s -o /dev/null -m 30 -w '%{http_code}' -X PATCH "$HUB/api/v1/connectors/$CONNECTOR" \
    -H "Authorization: Bearer $token" -H "x-workspace-id: $WS" \
    -H 'Content-Type: application/json' -d "{\"base_url\":\"$url\"}" 2>/dev/null)
  echo "$(date -u) connector base_url -> $url (http ${code})"
}

if [ "${1:-}" = "--keepalive" ]; then
  keepalive
  exit 0
fi

: > "$LOG"
setsid sh "$0" --keepalive </dev/null >/workspace/keepalive.log 2>&1 &

while true; do
  ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
      -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=2 \
      -o ProxyCommand='nc -X connect -x 127.0.0.1:3128 %h %p' \
      -R 80:localhost:8080 serveo.net >> "$LOG" 2>&1 &
  pid=$!
  i=0
  while [ "$i" -lt 30 ]; do
    url=$(tail -5 "$LOG" | grep -oE 'https://[a-z0-9-]+\.serveousercontent\.com' | tail -1)
    if [ -n "$url" ]; then
      echo "$url" > "$URLF"
      echo "$(date -u) tunnel up: $url"
      register "$url"
      break
    fi
    i=$((i + 1))
    sleep 2
  done
  wait $pid
  echo "$(date -u) tunnel dropped, reconnecting"
  sleep 3
done
