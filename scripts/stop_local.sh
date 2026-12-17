#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="${SCRIPT_DIR}/../work/logs/fr5-rebuild-8094.pid"

if [[ ! -f "${PID_FILE}" ]]; then
  echo "No local FR5 recovery PID file found."
  exit 0
fi

PID="$(cat "${PID_FILE}")"
if [[ "${PID}" =~ ^[0-9]+$ ]] && kill -0 "${PID}" 2>/dev/null; then
  kill "${PID}"
  for _ in {1..20}; do
    kill -0 "${PID}" 2>/dev/null || break
    sleep 0.1
  done
fi
rm -f "${PID_FILE}"
echo "Stopped local FR5 recovery server."
