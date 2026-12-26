#!/usr/bin/env bash
# Starts DataMate: the API on http://127.0.0.1:8210 and the page on http://127.0.0.1:3210.
# Both listen on this computer only. Ctrl+C stops both. Ports and addresses: DATAMATE_... in .env
#   bash scripts/start.sh          # production build (built on the first run and after changes)
#   bash scripts/start.sh --dev    # Next.js dev server (reloads on changes)
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
# activate.sh keeps every cache (npm, pip, tmp) inside the project
# shellcheck disable=SC1091
source scripts/activate.sh
export XDG_CONFIG_HOME="$PWD/.cache/xdg-config"      # Next.js writes a small settings file

if [ "$(df -Pm / | awk 'NR==2 {print $4}')" -lt 500 ]; then
  echo "DataMate: less than 500 MB free on /. Free some space first." >&2; exit 1
fi
for tool in node npm; do
  command -v "$tool" >/dev/null || { echo "DataMate: $tool is not installed (Node.js 20.9 or newer)." >&2; exit 1; }
done
[ -f .env ] || { echo "DataMate: .env is missing. Copy .env.example to .env and fill it in." >&2; exit 1; }
# only these settings are read here; the environment wins over .env
for name in DATAMATE_API_PORT DATAMATE_WEB_PORT DATAMATE_API_URL; do
  [ -n "${!name:-}" ] || export "$name=$(sed -n "s/^$name=//p" .env | tail -1 | tr -d "\"' \r")"
done
export DATAMATE_API_PORT="${DATAMATE_API_PORT:-8210}" DATAMATE_WEB_PORT="${DATAMATE_WEB_PORT:-3210}"
export DATAMATE_API_URL="${DATAMATE_API_URL:-http://127.0.0.1:$DATAMATE_API_PORT}"
API_PORT=$DATAMATE_API_PORT WEB_PORT=$DATAMATE_WEB_PORT
case "$API_PORT$WEB_PORT" in *[!0-9]*) echo "DataMate: the ports in .env must be numbers." >&2; exit 1;; esac
for port in $API_PORT $WEB_PORT; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
    echo "DataMate: port $port is in use. Is DataMate already running?" >&2; exit 1
  fi
done

if [ ! -d frontend/node_modules ] || [ frontend/package-lock.json -nt frontend/node_modules/.package-lock.json ]; then
  echo "Installing the frontend packages into frontend/node_modules..."
  (cd frontend && npm ci --no-audit --no-fund)
fi
if [ "${1:-}" = "--dev" ]; then
  mode=dev
else
  mode=start
  DIST=${DATAMATE_WEB_DIST:-.next}
  # the address of the API is part of the built page
  if [ ! -f frontend/$DIST/BUILD_ID ] || [ "$(cat frontend/$DIST/datamate-api 2>/dev/null)" != "$DATAMATE_API_URL" ] \
      || [ -n "$(find frontend/app frontend/components frontend/lib frontend/public frontend/*.ts \
      frontend/package.json -newer frontend/$DIST/BUILD_ID -type f -not -name next-env.d.ts -print -quit)" ]; then
    echo "Building the page..."
    (cd frontend && npm run build)
    echo "$DATAMATE_API_URL" > frontend/$DIST/datamate-api
  fi
fi

# each server gets its own process group, so that nothing it started is left behind
pids=()
cleanup() {
  trap - INT TERM HUP EXIT
  for p in "${pids[@]}"; do kill -TERM -- "-$p" 2>/dev/null || true; done
  for _ in $(seq 50); do
    alive=0; for p in "${pids[@]}"; do kill -0 -- "-$p" 2>/dev/null && alive=1; done
    [ $alive = 0 ] && break; sleep 0.1
  done
  for p in "${pids[@]}"; do kill -KILL -- "-$p" 2>/dev/null || true; done
  echo "DataMate stopped."
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

(exec setsid python -m datamate serve --port $API_PORT) & pids+=($!)
(cd frontend && exec setsid node node_modules/next/dist/bin/next $mode -H 127.0.0.1 -p $WEB_PORT) & pids+=($!)

for _ in $(seq 150); do
  if curl -sf -o /dev/null "http://127.0.0.1:$API_PORT/api/health" && curl -sf -o /dev/null "http://127.0.0.1:$WEB_PORT"; then
    echo; echo "  DataMate:  http://127.0.0.1:$WEB_PORT"; echo "  Ctrl+C stops both servers."; echo; break
  fi
  for p in "${pids[@]}"; do kill -0 "$p" 2>/dev/null || { echo "DataMate: a server could not start, see above." >&2; exit 1; }; done
  sleep 0.2
done
wait -n "${pids[@]}" || true
echo "DataMate: one of the servers ended, stopping the other." >&2
