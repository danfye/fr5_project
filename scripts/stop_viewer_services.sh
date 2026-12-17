#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Relative logs/ paths below resolve to <repo>/work/logs.
mkdir -p "${SCRIPT_DIR}/../work"
cd "${SCRIPT_DIR}/../work"

PID_DIR="logs/viewer_pids"
DISPLAY_ID="${DISPLAY_ID:-:104}"
VNC_PORT="${VNC_PORT:-5901}"

stop_pid_file() {
  local label="$1"
  local pid_file="$2"

  if [[ ! -f "${pid_file}" ]]; then
    return
  fi

  local pid
  pid="$(cat "${pid_file}" 2>/dev/null || true)"
  if [[ "${pid}" =~ ^[0-9]+$ ]] && kill -0 "${pid}" 2>/dev/null; then
    echo "Stopping ${label} pid=${pid}"
    kill "${pid}" 2>/dev/null || true
    sleep 0.3
    kill -9 "${pid}" 2>/dev/null || true
  fi
  rm -f "${pid_file}"
}

mkdir -p "${PID_DIR}"

stop_pid_file "x11vnc" "${PID_DIR}/x11vnc.pid"
stop_pid_file "Xvfb" "${PID_DIR}/xvfb.pid"

echo "Viewer services stopped for display ${DISPLAY_ID}, VNC port ${VNC_PORT}."
