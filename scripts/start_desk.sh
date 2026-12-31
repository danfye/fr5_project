#!/usr/bin/env bash
# Start the desktop software 机械臂理论力学实验平台 (src/desk/app.py) in the foreground; arguments pass through
# (see --help). The window starts its own backend; stderr is also appended to work/logs/desk.log.
# The icon on the desktop (scripts/install_desktop_entry.sh) runs this script too.
# With --demo first: the same software with a simulated arm, sensor, weights and sand (tests/desk_demo.py), which
# never reaches a real arm; its sessions are in work/desk_demo.
# Env: FR5_PYTHON (an interpreter with PySide6, aiohttp, tomli-w and openpyxl, e.g. the fr5-local conda env; without it
#      the one the install script wrote to ~/.config/fr5/fr5-desk.env, else python3),
#      FR5_STATION_CONFIG (station file, default ~/.config/fr5/station.toml), FR5_ROBOT_IP.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
LOG_DIR="${REPO_ROOT}/work/logs"
ENV_FILE="${HOME}/.config/fr5/fr5-desk.env"

fail() {    # started from the icon nobody sees a terminal
  echo "$1" >&2
  if [[ ! -t 2 && -n "${DISPLAY:-}" ]] && command -v zenity >/dev/null 2>&1; then
    zenity --error --no-markup --width=420 --title="机械臂理论力学实验平台" --text="$2" >/dev/null 2>&1 || true
  fi
  exit "${3:-1}"
}

PYTHON_BIN="${FR5_PYTHON:-}"
if [[ -z "${PYTHON_BIN}" && -f "${ENV_FILE}" ]]; then
  PYTHON_BIN="$(sed -n 's/^FR5_PYTHON=//p' "${ENV_FILE}" | tail -n 1)"
fi
PYTHON_BIN="${PYTHON_BIN:-python3}"

ENTRY="src/desk/app.py"
MODULES="PySide6.QtWebEngineWidgets, aiohttp, tomli_w, openpyxl"
if [[ "${1:-}" == "--demo" ]]; then
  shift
  ENTRY="tests/desk_demo.py"
  MODULES="${MODULES}, akai_fr_xmlrpc"
fi

if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
  fail "Python executable not found: ${PYTHON_BIN}" "找不到 Python：${PYTHON_BIN}。请重新运行 scripts/install_desktop_entry.sh。"
fi
if ! "${PYTHON_BIN}" -c "import ${MODULES}" 2>/dev/null; then
  fail "${PYTHON_BIN} cannot import ${MODULES}; use the env of src/sim/environment.yml" \
       "软件的运行环境不完整，请按《实机控制依赖与配置说明》重新安装。"
fi

# Under Wayland a program may not put its window in front, which the call for the emergency stop needs.
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-xcb}"
if ! mkdir -p "${LOG_DIR}" || ! touch "${LOG_DIR}/desk.log"; then
  fail "cannot write to ${LOG_DIR}" "软件不能在 ${REPO_ROOT}/work 里保存数据，请检查磁盘空间和文件夹权限。"
fi

# The script stays while the software runs, to say so when the software ends before its window is there.
"${PYTHON_BIN}" "${REPO_ROOT}/${ENTRY}" "$@" 2> >(tee -a "${LOG_DIR}/desk.log" >&2) &
CHILD=$!
STOPPED=""
trap 'STOPPED=1; kill -TERM "${CHILD}" 2>/dev/null || true' INT TERM HUP
CODE=0
wait "${CHILD}" || CODE=$?
if [[ -n "${STOPPED}" ]]; then
  CODE=0
  wait "${CHILD}" || CODE=$?      # the first one ended with the signal, not with the software
fi
if [[ "${CODE}" -ne 0 && -z "${STOPPED}" && "${SECONDS}" -lt 30 ]]; then
  fail "the software ended with code ${CODE}" "软件没有正常打开。请把 ${LOG_DIR}/desk.log 发给负责维护的老师。" "${CODE}"
fi
exit "${CODE}"
