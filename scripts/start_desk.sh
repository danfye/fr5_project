#!/usr/bin/env bash
# Start the desktop software 机械臂理论力学实验平台 (src/desk/app.py) in the foreground; arguments pass through
# (see --help). The window starts its own backend; stderr is also appended to work/logs/desk.log.
# Env: FR5_PYTHON (an interpreter with PySide6, aiohttp and tomli-w, e.g. the fr5-local conda env),
#      FR5_STATION_CONFIG (station file, default ~/.config/fr5/station.toml), FR5_ROBOT_IP.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOG_DIR="${REPO_ROOT}/work/logs"
PYTHON_BIN="${FR5_PYTHON:-python3}"

if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
  echo "Python executable not found: ${PYTHON_BIN}" >&2
  exit 1
fi
if ! "${PYTHON_BIN}" -c "import PySide6.QtWebEngineWidgets, aiohttp, tomli_w" 2>/dev/null; then
  echo "${PYTHON_BIN} lacks PySide6 (QtWebEngine), aiohttp or tomli-w; use the env of src/sim/environment.yml" >&2
  exit 1
fi
mkdir -p "${LOG_DIR}"
exec "${PYTHON_BIN}" "${REPO_ROOT}/src/desk/app.py" "$@" 2> >(tee -a "${LOG_DIR}/desk.log" >&2)
