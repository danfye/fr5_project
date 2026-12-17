#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# The web app runs from src/web; logs and PID files go to work/logs.
PROJECT_DIR="${PROJECT_DIR:-${REPO_ROOT}/src/web}"
LOG_DIR="${REPO_ROOT}/work/logs"
cd "${PROJECT_DIR}"

PID_FILE="${LOG_DIR}/kinematics_web.pid"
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

stop_project_app_servers() {
  local proc_dir pid cwd cmdline

  for proc_dir in /proc/[0-9]*; do
    [[ -d "${proc_dir}" ]] || continue
    pid="${proc_dir##*/}"
    [[ "${pid}" == "$$" ]] && continue
    cwd="$(readlink "${proc_dir}/cwd" 2>/dev/null || true)"
    [[ "${cwd}" == "${PROJECT_DIR}" ]] || continue
    cmdline="$(tr '\0' ' ' < "${proc_dir}/cmdline" 2>/dev/null || true)"
    [[ "${cmdline}" == *"app.py"* || "${cmdline}" == *"web_server.py"* ]] || continue
    echo "Stopping stale kinematics web server pid=${pid}"
    kill "${pid}" 2>/dev/null || true
  done
  sleep 0.3
}

stop_pid_file "kinematics web server" "${PID_FILE}"
stop_project_app_servers

"${SCRIPT_DIR}/stop_viewer_services.sh"

echo "Stopping stale project Chrono/Docker processes if any"
pkill -f "${PROJECT_DIR}.*base_and_arm_7bodies_revolute_sensor_right" 2>/dev/null || true

echo "Kinematics web service stopped."
