#!/bin/bash
# Start the licence server locally in TEST mode for the Mac release gates (TEST builds call
# http://127.0.0.1:18791). It runs a private copy of licensing/worker outside this checkout with
# the repository's published TEST signing key, so no production key or service is involved.
#   macos/release/gates/test_licence_server.sh start   # copies, installs Mac packages once, migrates, starts
#   macos/release/gates/test_licence_server.sh stop
set -euo pipefail
repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd)"
home="${CRATOR_TEST_SERVER_HOME:-$HOME/Library/Caches/CRATOR-tests/licence-server}"
worker="$home/worker"
state="$home/state_TEST"
pidfile="$home/wrangler.pid"
export WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true WRANGLER_SEND_ERROR_REPORTS=false

stop() {
  # Every process of this private server (npm, wrangler, workerd) runs from "$home": stop them all.
  for pid in $(pgrep -f "$home/worker" 2>/dev/null) $(pgrep -f "npm exec wrangler dev --env test --port 18791" 2>/dev/null); do
    kill -TERM "$pid" 2>/dev/null || true
  done
  rm -f "$pidfile"
  for _ in $(seq 1 50); do
    lsof -nP -iTCP:18791 -sTCP:LISTEN >/dev/null 2>&1 || return 0
    sleep 0.2
  done
  for pid in $(pgrep -f "$home/worker" 2>/dev/null); do kill -KILL "$pid" 2>/dev/null || true; done
  sleep 0.5
  if lsof -nP -iTCP:18791 -sTCP:LISTEN >/dev/null 2>&1; then
    echo "Port 18791 is used by another program" >&2
    return 1
  fi
}

case "${1:-start}" in
  stop) stop; exit 0 ;;
  start) ;;
  *) echo "usage: $0 start|stop" >&2; exit 2 ;;
esac
stop || true
mkdir -p "$home"
# Fresh sources each time; node_modules is kept (Mac packages, installed from the lock file).
rsync -a --delete --exclude node_modules --exclude .wrangler --exclude '.dev.vars*' \
  "$repo/licensing/worker/" "$worker/"
# The worker imports ../../schema/telemetry.v1.json (licensing/schema in the repository).
rsync -a --delete "$repo/licensing/schema/" "$home/schema/"
if [ ! -x "$worker/node_modules/.bin/wrangler" ] || [ "$repo/licensing/worker/package-lock.json" -nt "$worker/node_modules/.package-lock.json" ]; then
  (cd "$worker" && npm ci --no-audit --no-fund >/dev/null)
fi
python3 - "$repo/tests/fixtures/licensing/keys_TEST_licence.json" "$worker/.dev.vars.test" <<'PY'
import base64, json, os, sys
keys = json.load(open(sys.argv[1]))
signing = {"test-2026a": keys["test-2026a"]["private_pkcs8_b64"]}
with open(sys.argv[2], "w") as out:
    out.write("SIGNING_KEYS=" + json.dumps(signing, separators=(",", ":")) + "\n")
    out.write("KEY_PEPPER=" + base64.b64encode(os.urandom(24)).decode() + "\n")
    out.write("KEY_ENC_KEY=" + base64.b64encode(os.urandom(32)).decode() + "\n")
PY
rm -rf "$state"
(cd "$worker" && npx wrangler d1 migrations apply crator-licence-test --env test --local --persist-to "$state" >/dev/null)
# Fully detached (new session, no inherited descriptors) so this script returns at once.
(cd "$worker" && exec /usr/bin/nohup /usr/bin/perl -e 'use POSIX; POSIX::setsid(); exec @ARGV' \
   npx wrangler dev --env test --port 18791 --ip 127.0.0.1 --local --persist-to "$state" \
   < /dev/null > "$home/wrangler.log" 2>&1 3>&- 4>&- 5>&- 6>&- 7>&- 8>&- 9>&- &
 echo $! > "$pidfile")
for _ in $(seq 1 150); do
  if curl -s -o /dev/null -m 2 -H "Host: admin.test" -H "X-Dev-Admin: owner@test.invalid" -f http://127.0.0.1:18791/admin/api/settings; then
    echo "TEST licence server ready on http://127.0.0.1:18791 (log: $home/wrangler.log)"
    exit 0
  fi
  sleep 0.2
done
echo "TEST licence server did not start; see $home/wrangler.log" >&2
exit 1
