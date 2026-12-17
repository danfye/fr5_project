#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SIM_DIR="${REPO_ROOT}/src/sim"
LOG_DIR="${REPO_ROOT}/work/logs"
PYTHON_BIN="${FR5_PYTHON:-${PYTHON:-python3}}"
WEB_HOST="${FR5_WEB_HOST:-127.0.0.1}"
WEB_PORT="${FR5_WEB_PORT:-8094}"
SIM_ENGINE="${FR5_SIM_ENGINE:-auto}"
BACKGROUND="${FR5_BACKGROUND:-0}"

if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1 && [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Python executable not found: ${PYTHON_BIN}" >&2
  exit 1
fi

if [[ "${SIM_ENGINE}" == "auto" ]]; then
  if "${PYTHON_BIN}" -c 'import importlib.util, sys; sys.path.insert(0, sys.argv[1]); sys.exit(0 if importlib.util.find_spec("pychrono") else 1)' "${SIM_DIR}/vendor/chrono8" >/dev/null 2>&1; then
    SIM_ENGINE="chrono"
  else
    SIM_ENGINE="preview"
  fi
fi

case "${SIM_ENGINE}" in
  preview|chrono) ;;
  *) echo "FR5_SIM_ENGINE must be preview or chrono, got ${SIM_ENGINE}" >&2; exit 1 ;;
esac

if [[ "${SIM_ENGINE}" == "chrono" ]] && ! "${PYTHON_BIN}" -c 'import sys; sys.path.insert(0, sys.argv[1]); import pychrono' "${SIM_DIR}/vendor/chrono8" >/dev/null 2>&1; then
  echo "FR5_SIM_ENGINE=chrono requires an importable Project Chrono 8 Python binding (pychrono)." >&2
  echo "Use FR5_SIM_ENGINE=preview to run without PyChrono, or follow docs/sim_render/仿真模块说明.md to install it." >&2
  exit 1
fi

export FR5_KINEMATICS_PROJECT_ROOT="${FR5_KINEMATICS_PROJECT_ROOT:-${REPO_ROOT}/src/kinematics}"
export FR5_RECOVERY_ENGINE="${SIM_ENGINE}"
export FR5_SIM_ENGINE="${SIM_ENGINE}"
export FR5_WEB_HOST="${WEB_HOST}"
export FR5_WEB_PORT="${WEB_PORT}"
export FR5_KINEMATICS_PYTHON="${FR5_KINEMATICS_PYTHON:-${PYTHON_BIN}}"

mkdir -p "${LOG_DIR}"
if [[ "${BACKGROUND}" == "1" ]]; then
  PID_FILE="${LOG_DIR}/fr5-rebuild-8094.pid"
  LOG_FILE="${LOG_DIR}/fr5-rebuild-8094.log"
  if [[ -f "${PID_FILE}" ]] && kill -0 "$(cat "${PID_FILE}")" 2>/dev/null; then
    echo "FR5 recovery server is already running with PID $(cat "${PID_FILE}")."
    exit 0
  fi
  setsid "${PYTHON_BIN}" -u "${SIM_DIR}/web_server.py" >"${LOG_FILE}" 2>&1 < /dev/null &
  echo "$!" >"${PID_FILE}"
  echo "FR5 recovery server started at http://${WEB_HOST}:${WEB_PORT}/"
  echo "Engine: ${SIM_ENGINE}"
  echo "Log: ${LOG_FILE}"
else
  exec "${PYTHON_BIN}" -u "${SIM_DIR}/web_server.py"
fi
