#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$(cd "${SCRIPT_DIR}/../.." && pwd)}"
cd "${PROJECT_DIR}"

REMOTE_HOST="${REMOTE_HOST:-127.0.0.1}"
REMOTE_USER="${REMOTE_USER:-$(id -un)}"
WEB_PORT="${WEB_PORT:-8080}"
LOCAL_PORT="${LOCAL_PORT:-8080}"
CONTROL_URL="http://127.0.0.1:${WEB_PORT}/"
LOCAL_URL="http://127.0.0.1:${LOCAL_PORT}/"
PID_FILE="logs/fr5_web.pid"

mkdir -p logs

START_WEBSOCKIFY=0 ./start_chrono_novnc.sh

if [[ -f "${PID_FILE}" ]]; then
  old_pid="$(cat "${PID_FILE}")"
  if [[ "${old_pid}" =~ ^[0-9]+$ ]] && kill -0 "${old_pid}" 2>/dev/null; then
    kill "${old_pid}" 2>/dev/null || true
    sleep 0.3
    kill -9 "${old_pid}" 2>/dev/null || true
  fi
  rm -f "${PID_FILE}"
fi

setsid env FR5_WEB_PORT="${WEB_PORT}" python3 app.py > logs/fr5_web.log 2>&1 < /dev/null &
echo "$!" > "${PID_FILE}"

for _ in {1..30}; do
  if curl -fsS "${CONTROL_URL}" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 0.2
done

cat <<EOF

FR5 web live service is running.

On your local computer, keep this SSH tunnel open:
  ssh -L ${LOCAL_PORT}:127.0.0.1:${WEB_PORT} ${REMOTE_USER}@${REMOTE_HOST}

Then open this in your local browser:
  ${LOCAL_URL}

How to view results:
  1. Open ${LOCAL_URL}
  2. Click "开始仿真".
  3. Watch the live Chrono/noVNC view on the right side of the page.
  4. After the run finishes, use the "速度结果" section to view the velocity plot and download CSV data.

Useful remote commands:
  cd ${PROJECT_DIR}
  tail -f logs/fr5_web.log
  ./stop_fr5_web_live.sh

EOF

if [[ "${ready:-0}" != "1" ]]; then
  echo "Warning: ${CONTROL_URL} did not pass the startup check yet."
  echo "Check logs/fr5_web.log if the browser cannot load the page."
fi
