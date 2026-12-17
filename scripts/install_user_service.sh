#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${FR5_KINEMATICS_PYTHON:-$(command -v python3)}"
ENV_DIR="${HOME}/.config/fr5"
UNIT_DIR="${HOME}/.config/systemd/user"

mkdir -p "${ENV_DIR}" "${UNIT_DIR}"
cat > "${ENV_DIR}/fr5-8094.env" <<EOF
FR5_RECOVERY_ROOT=${REPO_ROOT}/src/sim
FR5_KINEMATICS_PROJECT_ROOT=${REPO_ROOT}/src/kinematics
FR5_SIM_ENGINE=${FR5_SIM_ENGINE:-auto}
FR5_WEB_HOST=${FR5_WEB_HOST:-127.0.0.1}
FR5_WEB_PORT=${FR5_WEB_PORT:-8094}
FR5_KINEMATICS_PYTHON=${PYTHON_BIN}
EOF
cp "${SCRIPT_DIR}/fr5-8094.service" "${UNIT_DIR}/fr5-8094.service"

if command -v systemctl >/dev/null 2>&1; then
  systemctl --user daemon-reload
  echo "Installed ${UNIT_DIR}/fr5-8094.service and ${ENV_DIR}/fr5-8094.env"
  echo "Enable and start with: systemctl --user enable --now fr5-8094.service"
else
  echo "Wrote ${ENV_DIR}/fr5-8094.env; copy ${SCRIPT_DIR}/fr5-8094.service into your user systemd directory manually."
fi
