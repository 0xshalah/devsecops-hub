#!/usr/bin/env bash
# Monthly game-day rehearsal: stop the local database container briefly, verify readiness detection,
# restart it, and measure recovery time (RTO). Never deletes containers or volumes.
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"
CONTAINER="${GAME_DAY_CONTAINER:-dsh-pg}"
OUTAGE_SECONDS="${OUTAGE_SECONDS:-60}"

ensure_db_running() {
  docker start "$CONTAINER" >/dev/null 2>&1 || true
}
trap ensure_db_running EXIT

iso_now() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

epoch_now() {
  date -u +%s
}

http_code() {
  curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$BASE_URL/api/v1/health/ready" || echo "000"
}

PRE_CODE="$(http_code)"
if [[ "$PRE_CODE" != "200" ]]; then
  echo "preflight_failed url=$BASE_URL/api/v1/health/ready status=$PRE_CODE" >&2
  exit 2
fi
echo "preflight_ok status=$PRE_CODE at=$(iso_now)"

STOP_ISO="$(iso_now)"
STOP_EPOCH="$(epoch_now)"
echo "outage_started_at=$STOP_ISO container=$CONTAINER"
docker stop "$CONTAINER" >/dev/null

DETECTED_ISO=""
DETECTED_EPOCH=""
for _ in $(seq 1 30); do
  CODE="$(http_code)"
  if [[ "$CODE" == "503" ]]; then
    DETECTED_ISO="$(iso_now)"
    DETECTED_EPOCH="$(epoch_now)"
    break
  fi
  sleep 1
done

if [[ -z "$DETECTED_ISO" ]]; then
  echo "detection_failed expected=503 got=$CODE" >&2
  exit 3
fi
echo "detected_at=$DETECTED_ISO detect_seconds=$((DETECTED_EPOCH - STOP_EPOCH))"

sleep "$OUTAGE_SECONDS"

RESTART_ISO="$(iso_now)"
RESTART_EPOCH="$(epoch_now)"
echo "restart_started_at=$RESTART_ISO"
docker start "$CONTAINER" >/dev/null

RECOVERED_ISO=""
RECOVERED_EPOCH=""
for _ in $(seq 1 60); do
  CODE="$(http_code)"
  if [[ "$CODE" == "200" ]]; then
    RECOVERED_ISO="$(iso_now)"
    RECOVERED_EPOCH="$(epoch_now)"
    break
  fi
  sleep 1
done

if [[ -z "$RECOVERED_ISO" ]]; then
  echo "recovery_failed expected=200 got=$CODE" >&2
  exit 4
fi

RTO_SECONDS=$((RECOVERED_EPOCH - RESTART_EPOCH))
TOTAL_OUTAGE_SECONDS=$((RECOVERED_EPOCH - STOP_EPOCH))
echo "recovered_at=$RECOVERED_ISO"
echo "rto_seconds=$RTO_SECONDS"
echo "total_outage_seconds=$TOTAL_OUTAGE_SECONDS"
echo "game_day_ok"
