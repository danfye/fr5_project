#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# The web app runs from src/web; logs and PID files go to work/logs.
PROJECT_DIR="${PROJECT_DIR:-${REPO_ROOT}/src/web}"
LOG_DIR="${REPO_ROOT}/work/logs"
cd "${PROJECT_DIR}"

mkdir -p "${LOG_DIR}"

PROJECT_HOME_ROOT="${REPO_ROOT}"
DEFAULT_FR5_WEB_PYTHON="${FR5_WEB_PYTHON:-python3}"
DEFAULT_KINEMATICS_PYTHON="${FR5_KINEMATICS_PYTHON:-${DEFAULT_FR5_WEB_PYTHON}}"
if [[ "${DEFAULT_KINEMATICS_PYTHON}" != */* ]] && ! command -v "${DEFAULT_KINEMATICS_PYTHON}" >/dev/null 2>&1; then
  DEFAULT_KINEMATICS_PYTHON="${DEFAULT_FR5_WEB_PYTHON}"
fi
DEFAULT_CHRONO_PROJECT_ROOT="${FR5_CHRONO_PROJECT_ROOT:-${PROJECT_HOME_ROOT}}"

WEB_PORT="${WEB_PORT:-8094}"
DISPLAY_ID="${DISPLAY_ID:-:104}"
VNC_PORT="${VNC_PORT:-5901}"
FR5_CHRONO_DISPLAY="${FR5_CHRONO_DISPLAY:-${DISPLAY_ID}}"
FR5_VNC_PORT="${FR5_VNC_PORT:-${VNC_PORT}}"
CONTROL_URL="http://127.0.0.1:${WEB_PORT}/"
PID_FILE="${LOG_DIR}/kinematics_web.pid"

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

RECOVERY_SERVER="${REPO_ROOT}/src/sim/web_server.py"
USE_RECOVERY="${FR5_USE_RECOVERY:-1}"

if [[ "${USE_RECOVERY}" == "1" && -f "${RECOVERY_SERVER}" ]]; then
  stop_pid_file "kinematics web server" "${PID_FILE}"
  stop_project_app_servers

  setsid env \
    FR5_WEB_HOST="${FR5_WEB_HOST:-127.0.0.1}" \
    FR5_WEB_PORT="${WEB_PORT}" \
    FR5_SIM_ENGINE="${FR5_SIM_ENGINE:-auto}" \
    FR5_KINEMATICS_PROJECT_ROOT="${REPO_ROOT}/src/kinematics" \
    FR5_CHRONO_PROJECT_ROOT="${DEFAULT_CHRONO_PROJECT_ROOT}" \
    FR5_KINEMATICS_PYTHON="${DEFAULT_KINEMATICS_PYTHON}" \
    FR5_WEB_PYTHON="${DEFAULT_FR5_WEB_PYTHON}" \
    "${DEFAULT_FR5_WEB_PYTHON}" -u "${RECOVERY_SERVER}" > "${LOG_DIR}/kinematics_web.log" 2>&1 < /dev/null &
  echo "$!" > "${PID_FILE}"
  START_MODE="recovery (theory + virtual simulation; no Docker/noVNC required)"
else
  if ! DISPLAY_ID="${DISPLAY_ID}" VNC_PORT="${FR5_VNC_PORT}" "${SCRIPT_DIR}/start_viewer_services.sh"; then
    echo "Viewer services failed to start; continuing with the web backend."
    echo "Chrono noVNC preview may be unavailable, but the kinematics page and APIs can still run."
  fi

  stop_pid_file "kinematics web server" "${PID_FILE}"
  stop_project_app_servers

  setsid env \
    FR5_WEB_PORT="${WEB_PORT}" \
    FR5_CHRONO_DISPLAY="${FR5_CHRONO_DISPLAY}" \
    FR5_VNC_PORT="${FR5_VNC_PORT}" \
    FR5_WEB_PYTHON="${DEFAULT_FR5_WEB_PYTHON}" \
    FR5_KINEMATICS_PYTHON="${DEFAULT_KINEMATICS_PYTHON}" \
    FR5_CHRONO_PROJECT_ROOT="${DEFAULT_CHRONO_PROJECT_ROOT}" \
    "${DEFAULT_FR5_WEB_PYTHON}" -u app.py > "${LOG_DIR}/kinematics_web.log" 2>&1 < /dev/null &
  echo "$!" > "${PID_FILE}"
  START_MODE="classic 8094 web (native Chrono executable/Docker path)"
fi

for _ in {1..30}; do
  if curl -fsS "${CONTROL_URL}" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 0.2
done

echo "Kinematics web service is running on http://127.0.0.1:${WEB_PORT}/"
echo "Mode: ${START_MODE}"
echo "Chrono display: ${FR5_CHRONO_DISPLAY}; VNC port: ${FR5_VNC_PORT}"
echo "Log: ${LOG_DIR}/kinematics_web.log"

if [[ "${ready:-0}" != "1" ]]; then
  echo "Warning: ${CONTROL_URL} did not pass the startup check yet."
  echo "Check ${LOG_DIR}/kinematics_web.log if the browser cannot load the page."
fi
