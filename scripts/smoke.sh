#!/usr/bin/env bash
# Smoke test for a running stack (docker compose up -d). Checks every service's health endpoint.
# Usage: bash scripts/smoke.sh        (exit code 0 = everything answers)
set -u
fail=0
check() {  # name url [expected text]
  local name=$1 url=$2 want=${3:-}
  for i in $(seq 1 30); do
    body=$(curl -fsS --max-time 5 "$url" 2>/dev/null) && { [ -z "$want" ] || grep -q "$want" <<<"$body"; } && {
      echo "OK    $name  $url"; return 0; }
    sleep 2
  done
  echo "FAIL  $name  $url  (last answer: ${body:-none})"; fail=1
}
check "api"            http://127.0.0.1:8000/health '"ok"'
check "api ready"      http://127.0.0.1:8000/health/ready '"redis":"ok"'
check "voice-worker"   http://127.0.0.1:8100/health '"voice-worker"'
check "jobs"           http://127.0.0.1:8200/health '"redis": "ok"'
check "web page"       http://127.0.0.1:3000/ar/health
check "web -> api"     http://127.0.0.1:3000/api/health '"ok"'
check "web manifest"   http://127.0.0.1:3000/manifest.webmanifest 'standalone'
check "service worker" http://127.0.0.1:3000/sw.js 'nida'
exit $fail
