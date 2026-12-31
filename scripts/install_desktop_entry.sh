#!/usr/bin/env bash
# Put 机械臂理论力学实验平台 into the applications menu and on the desktop of this user, and remember the Python
# interpreter it runs with. No sudo. Run it again after moving the repository or the environment.
#
#   scripts/install_desktop_entry.sh [--demo] [--python PATH]
#   scripts/install_desktop_entry.sh --remove
#
# --demo adds a second icon for the demonstration without a robot (scripts/start_desk_demo.sh).
# In a checkout of another look of the software (src/desk/variant.json) only the icon of that look is put there or
# taken away: it opens the demonstration with all experiments done, so that every page can be seen at once.
# --python: an interpreter with the dependencies of src/sim/environment.yml; default FR5_PYTHON, else the one
#   remembered last, else python3.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_DIR="${HOME}/.config/fr5"
ENV_FILE="${CONFIG_DIR}/fr5-desk.env"
MENU_DIR="${XDG_DATA_HOME:-${HOME}/.local/share}/applications"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
DESKTOP_DIR="${DESKTOP_DIR:-${HOME}/Desktop}"
NAME="机械臂理论力学实验平台"
VARIANT="${REPO_ROOT}/src/desk/variant.json"
variant() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "${VARIANT}"; }

DEMO=0
REMOVE=0
PYTHON_BIN="${FR5_PYTHON:-}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --demo) DEMO=1 ;;
    --remove) REMOVE=1 ;;
    --python) PYTHON_BIN="${2:?--python needs a path}"; shift ;;
    -h|--help) sed -n '2,11p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done

IDS=(fr5-desk fr5-desk-demo)
if [[ -f "${VARIANT}" ]]; then
  IDS=("fr5-desk-ui$(variant id)")
fi

if [[ ${REMOVE} -eq 1 ]]; then
  for id in "${IDS[@]}"; do
    rm -f "${MENU_DIR}/${id}.desktop"
    # On a desktop that is the home folder itself nothing else is touched either.
    rm -f "${DESKTOP_DIR}/${id}.desktop"
  done
  if [[ -f "${VARIANT}" ]]; then
    echo "Removed the icon of this look."
    exit 0
  fi
  rm -f "${ENV_FILE}"
  echo "Removed the icons and ${ENV_FILE}; experiments, station settings and the repository stay."
  exit 0
fi

if [[ -z "${PYTHON_BIN}" && -f "${ENV_FILE}" ]]; then
  PYTHON_BIN="$(sed -n 's/^FR5_PYTHON=//p' "${ENV_FILE}" | tail -n 1)"
fi
PYTHON_BIN="$(command -v "${PYTHON_BIN:-python3}")" || { echo "Python executable not found" >&2; exit 1; }
PYTHON_BIN="$(cd "$(dirname "${PYTHON_BIN}")" && pwd)/$(basename "${PYTHON_BIN}")"
if ! "${PYTHON_BIN}" -c "import PySide6.QtWebEngineWidgets, aiohttp, tomli_w, openpyxl, akai_fr_xmlrpc, fr5lab"; then
  echo "${PYTHON_BIN} lacks something the software needs; create the env of src/sim/environment.yml first" >&2
  exit 1
fi

mkdir -p "${CONFIG_DIR}" "${MENU_DIR}"
if [[ ! -f "${VARIANT}" || ! -f "${ENV_FILE}" ]]; then
  printf 'FR5_PYTHON=%s\n' "${PYTHON_BIN}" > "${ENV_FILE}"
fi

install_entry() {   # id, name, comment, arguments
  local target="${MENU_DIR}/$1.desktop"
  local command="\"${REPO_ROOT}/scripts/start_desk.sh\"$4"
  python_fill "${SCRIPT_DIR}/fr5-desk.desktop.in" "${target}" \
    "NAME=$2" "COMMENT=$3" "EXEC=${command}" "ICON=${REPO_ROOT}/src/desk/static/assets/icon-256.png" "WMCLASS=$1"
  chmod 755 "${target}"
  if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "${target}"
  fi
  if [[ -d "${DESKTOP_DIR}" && "${DESKTOP_DIR}" != "${HOME}" ]]; then
    cp "${target}" "${DESKTOP_DIR}/$1.desktop"
    # GNOME starts an icon on the desktop only when the user trusts it. It reads the mark again when the
    # attributes of the file change, so chmod comes last.
    if ! gio set "${DESKTOP_DIR}/$1.desktop" metadata::trusted true 2>/dev/null; then
      echo "Right-click the icon on the desktop and choose 「允许启动」 once."
    fi
    chmod 755 "${DESKTOP_DIR}/$1.desktop"
  fi
  echo "Installed $2: ${target}"
}

python_fill() {     # template, target, KEY=value...
  "${PYTHON_BIN}" - "$@" <<'PY'
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
for item in sys.argv[3:]:
    key, _, value = item.partition("=")
    text = text.replace(f"@{key}@", value)
Path(sys.argv[2]).write_text(text, encoding="utf-8")
PY
}

if [[ -f "${VARIANT}" ]]; then
  # An address of its own for the simulated controller: two looks can be open side by side.
  install_entry "${IDS[0]}" "$(variant name)" "机械臂、传感器和沙都是模拟的，每一步都可以打开" \
    " --demo --finished --controller 127.0.0.1$(variant id)"
else
  install_entry fr5-desk "${NAME}" "静力学、运动学、动力学实验" ""
fi
if [[ ${DEMO} -eq 1 && ! -f "${VARIANT}" ]]; then
  install_entry fr5-desk-demo "实验平台演示（不接机械臂）" "机械臂、传感器和沙都是模拟的" " --demo"
fi
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "${MENU_DIR}" 2>/dev/null || true
if [[ ! -f "${CONFIG_DIR}/station.toml" && ! -f "${VARIANT}" ]]; then
  echo "No ${CONFIG_DIR}/station.toml yet: open the software, 帮助 → 教师维护 → 参数设置, and enter the address of the controller."
fi
