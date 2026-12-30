#!/usr/bin/env bash
# Open the desktop software without a robot: simulated arm, force sensor, weights and sand (tests/desk_demo.py).
# For trying the experiments and for showing them; never moves a real arm. Arguments pass through (e.g. --size
# 1920x1080). Sessions are kept in work/desk_demo.
# Env: FR5_PYTHON (an interpreter with PySide6, aiohttp and the vendor SDK, e.g. the fr5-local conda env).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${FR5_PYTHON:-python3}"

if ! "${PYTHON_BIN}" -c "import PySide6.QtWebEngineWidgets, aiohttp, tomli_w, akai_fr_xmlrpc" 2>/dev/null; then
  echo "${PYTHON_BIN} lacks PySide6 (QtWebEngine), aiohttp, tomli-w or the vendor SDK; use the env of src/sim/environment.yml" >&2
  exit 1
fi
exec "${PYTHON_BIN}" "${REPO_ROOT}/tests/desk_demo.py" "$@"
