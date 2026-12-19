#!/usr/bin/env bash
# Stop the server started by start_web.sh (PID file only; never scans for other processes).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="${SCRIPT_DIR}/../work/logs/web_8094.pid"

if [[ ! -f "${PID_FILE}" ]]; then
  echo "FR5 web is not running (no PID file)."
  exit 0
fi
PID="$(cat "${PID_FILE}")"
if [[ ! "${PID}" =~ ^[0-9]+$ ]] || ! kill -0 "${PID}" 2>/dev/null; then
  rm -f "${PID_FILE}"
  echo "FR5 web is not running (stale PID file removed)."
  exit 0
fi

# start_web.sh uses setsid, so the PID is also the process group id.
kill -TERM -- "-${PID}" 2>/dev/null || kill -TERM "${PID}" 2>/dev/null || true
for _ in $(seq 1 50); do
  kill -0 "${PID}" 2>/dev/null || break
  sleep 0.1
done
if kill -0 "${PID}" 2>/dev/null; then
  kill -KILL -- "-${PID}" 2>/dev/null || kill -KILL "${PID}" 2>/dev/null || true
fi
rm -f "${PID_FILE}"
echo "FR5 web stopped (PID ${PID})."
