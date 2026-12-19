#!/usr/bin/env bash
# Start the 8094 page (src/web/app.py). Background by default; --foreground or FR5_FOREGROUND=1 runs in place.
# Env: FR5_PYTHON, FR5_WEB_HOST, FR5_WEB_PORT, FR5_SIM_ENGINE (auto|preview|chrono), FR5_KINEMATICS_PYTHON,
#      FR5_WEB_ENTRY (override the entry script, for testing).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOG_DIR="${REPO_ROOT}/work/logs"
LOG_FILE="${LOG_DIR}/web_8094.log"
PID_FILE="${LOG_DIR}/web_8094.pid"
PYTHON_BIN="${FR5_PYTHON:-python3}"
ENTRY="${FR5_WEB_ENTRY:-${REPO_ROOT}/src/web/app.py}"
FOREGROUND="${FR5_FOREGROUND:-0}"

case "${1:-}" in
  "") ;;
  --foreground) FOREGROUND=1 ;;
  -h|--help) sed -n 2,4p "${BASH_SOURCE[0]}"; exit 0 ;;
  *) echo "Usage: $0 [--foreground]" >&2; exit 2 ;;
esac

export FR5_WEB_HOST="${FR5_WEB_HOST:-127.0.0.1}"
export FR5_WEB_PORT="${FR5_WEB_PORT:-8094}"
export FR5_SIM_ENGINE="${FR5_SIM_ENGINE:-auto}"
case "${FR5_SIM_ENGINE}" in
  auto|preview|chrono) ;;
  *) echo "FR5_SIM_ENGINE must be auto, preview or chrono, got ${FR5_SIM_ENGINE}" >&2; exit 1 ;;
esac
if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
  echo "Python executable not found: ${PYTHON_BIN}" >&2
  exit 1
fi
export FR5_KINEMATICS_PYTHON="${FR5_KINEMATICS_PYTHON:-$(command -v "${PYTHON_BIN}")}"
URL="http://${FR5_WEB_HOST}:${FR5_WEB_PORT}/"

if [[ "${FOREGROUND}" == "1" ]]; then
  exec "${PYTHON_BIN}" -u "${ENTRY}"
fi

mkdir -p "${LOG_DIR}"
if [[ -f "${PID_FILE}" ]]; then
  OLD_PID="$(cat "${PID_FILE}")"
  if [[ "${OLD_PID}" =~ ^[0-9]+$ ]] && kill -0 "${OLD_PID}" 2>/dev/null; then
    echo "Already running with PID ${OLD_PID}: ${URL}" >&2
    exit 1
  fi
  rm -f "${PID_FILE}"
fi

setsid "${PYTHON_BIN}" -u "${ENTRY}" >"${LOG_FILE}" 2>&1 </dev/null &
PID=$!
echo "${PID}" >"${PID_FILE}"

for _ in $(seq 1 50); do
  if ! kill -0 "${PID}" 2>/dev/null; then
    rm -f "${PID_FILE}"
    echo "Server exited during startup; last log lines:" >&2
    tail -n 20 "${LOG_FILE}" >&2 || true
    exit 1
  fi
  if "${PYTHON_BIN}" -c 'import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=1)' "${URL}api/status" >/dev/null 2>&1; then
    echo "FR5 web started (PID ${PID}): ${URL}"
    echo "Engine: ${FR5_SIM_ENGINE}"
    echo "Log: ${LOG_FILE}"
    exit 0
  fi
  sleep 0.2
done
echo "PID ${PID} is alive but ${URL}api/status did not answer within 10 s; check ${LOG_FILE}" >&2
tail -n 20 "${LOG_FILE}" >&2 || true
exit 1
