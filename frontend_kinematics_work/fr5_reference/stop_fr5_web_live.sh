#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$(cd "${SCRIPT_DIR}/../.." && pwd)}"
cd "${PROJECT_DIR}"

PID_DIR="logs/novnc_pids"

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

mkdir -p logs "${PID_DIR}"

stop_pid_file "FR5 web server" "logs/fr5_web.pid"
stop_pid_file "Chrono demo" "${PID_DIR}/chrono.pid"
stop_pid_file "websockify" "${PID_DIR}/websockify.pid"
stop_pid_file "x11vnc" "${PID_DIR}/x11vnc.pid"
stop_pid_file "Xvfb" "${PID_DIR}/xvfb.pid"

echo "Stopping stale project Chrono/Docker processes if any"
pkill -f "${PROJECT_DIR}.*base_and_arm_7bodies_revolute_sensor_right" 2>/dev/null || true

echo "FR5 web/noVNC services stopped."
