#!/usr/bin/env bash
# Kills every duplicate hub-tunnel supervisor, then starts exactly one.
#
# Why: two supervisors fight over hub_url.txt and over the SSH forward, which shows up as
# random 502s. Run this before a demo, not during one.
set -u

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE" || exit 1

echo "killing existing tunnel processes"
powershell.exe -NoProfile -Command '
  Get-CimInstance Win32_Process -Filter "Name=''bash.exe''" |
    Where-Object { $_.CommandLine -like "*hub-tunnel*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
  Get-CimInstance Win32_Process -Filter "Name=''ssh.exe''" |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
' >/dev/null 2>&1

sleep 3
rm -f "$HERE/hub_url.txt"

echo "starting one supervisor"
nohup bash "$HERE/hub-tunnel-lhr.sh" 8000 > "$HERE/hub-supervisor.out" 2>&1 &

for i in $(seq 1 30); do
  if [ -s "$HERE/hub_url.txt" ]; then break; fi
  sleep 2
done

URL=$(cat "$HERE/hub_url.txt" 2>/dev/null)
echo "url=$URL"
if [ -n "$URL" ]; then
  curl -s -o /dev/null -m 20 -w "health=%{http_code}\n" "$URL/health"
else
  echo "no url yet, check hub-supervisor.out"
fi
