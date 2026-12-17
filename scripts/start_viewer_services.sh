#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Relative logs/ paths below resolve to <repo>/work/logs.
mkdir -p "${SCRIPT_DIR}/../work"
cd "${SCRIPT_DIR}/../work"

DISPLAY_ID="${DISPLAY_ID:-:104}"
VNC_PORT="${VNC_PORT:-5901}"
WIDTH="${WIDTH:-1280}"
HEIGHT="${HEIGHT:-720}"
DEPTH="${DEPTH:-24}"
PID_DIR="logs/viewer_pids"
DISPLAY_NUMBER="${DISPLAY_ID#:}"
DISPLAY_NUMBER="${DISPLAY_NUMBER%%.*}"
DISPLAY_SOCKET="/tmp/.X11-unix/X${DISPLAY_NUMBER}"

mkdir -p logs "${PID_DIR}"

stop_pid_file() {
  local name="$1"
  local pid_file="${PID_DIR}/${name}.pid"

  if [[ -f "${pid_file}" ]]; then
    local pid
    pid="$(cat "${pid_file}" 2>/dev/null || true)"
    if [[ "${pid}" =~ ^[0-9]+$ ]] && kill -0 "${pid}" 2>/dev/null; then
      kill "${pid}" 2>/dev/null || true
      sleep 0.3
      kill -9 "${pid}" 2>/dev/null || true
    fi
    rm -f "${pid_file}"
  fi
}

start_detached() {
  local name="$1"
  local log_file="$2"
  shift 2

  setsid "$@" > "${log_file}" 2>&1 < /dev/null &
  echo "$!" > "${PID_DIR}/${name}.pid"
}

stop_matching_processes() {
  local pattern="$1"

  pkill -f "${pattern}" 2>/dev/null || true
  sleep 0.3
}

x11vnc_pid_for_display() {
  local proc_dir pid cmdline

  for proc_dir in /proc/[0-9]*; do
    [[ -d "${proc_dir}" ]] || continue
    pid="${proc_dir##*/}"
    [[ "${pid}" == "$$" ]] && continue
    cmdline="$(tr '\0' ' ' < "${proc_dir}/cmdline" 2>/dev/null || true)"
    [[ "${cmdline}" == *"x11vnc "* ]] || continue
    [[ "${cmdline}" == *" -display ${DISPLAY_ID} "* ]] || continue
    [[ "${cmdline}" == *" -rfbport ${VNC_PORT} "* ]] || continue
    echo "${pid}"
    return 0
  done

  return 1
}

xvfb_pid_for_display() {
  local proc_dir pid cmdline

  for proc_dir in /proc/[0-9]*; do
    [[ -d "${proc_dir}" ]] || continue
    pid="${proc_dir##*/}"
    [[ "${pid}" == "$$" ]] && continue
    cmdline="$(tr '\0' ' ' < "${proc_dir}/cmdline" 2>/dev/null || true)"
    [[ "${cmdline}" == *"Xvfb ${DISPLAY_ID} "* ]] || continue
    echo "${pid}"
    return 0
  done

  return 1
}

keep_pid_file_only_if_owned() {
  local name="$1"
  local actual_pid="$2"
  local pid_file="${PID_DIR}/${name}.pid"
  local recorded_pid

  recorded_pid="$(cat "${pid_file}" 2>/dev/null || true)"
  if [[ "${recorded_pid}" != "${actual_pid}" ]]; then
    rm -f "${pid_file}"
  fi
}

port_is_listening() {
  command -v lsof >/dev/null 2>&1 && lsof -iTCP:"${VNC_PORT}" -sTCP:LISTEN -P -n >/dev/null 2>&1
}

if DISPLAY="${DISPLAY_ID}" xdpyinfo >/dev/null 2>&1 && [[ -S "${DISPLAY_SOCKET}" ]]; then
  echo "Using existing X display ${DISPLAY_ID}."
  if xvfb_pid="$(xvfb_pid_for_display)"; then
    keep_pid_file_only_if_owned xvfb "${xvfb_pid}"
  else
    rm -f "${PID_DIR}/xvfb.pid"
  fi
else
  if DISPLAY="${DISPLAY_ID}" xdpyinfo >/dev/null 2>&1 && [[ ! -S "${DISPLAY_SOCKET}" ]]; then
    echo "Existing X display ${DISPLAY_ID} has no ${DISPLAY_SOCKET}; restarting it for Docker access."
  fi
  stop_pid_file xvfb
  stop_matching_processes "Xvfb ${DISPLAY_ID} "
  start_detached xvfb logs/viewer_xvfb.log \
    Xvfb "${DISPLAY_ID}" -screen 0 "${WIDTH}x${HEIGHT}x${DEPTH}" -nolisten tcp
  sleep 1
fi

if ! DISPLAY="${DISPLAY_ID}" xdpyinfo >/dev/null 2>&1 || [[ ! -S "${DISPLAY_SOCKET}" ]]; then
  echo "X display ${DISPLAY_ID} is not available. See logs/viewer_xvfb.log" >&2
  exit 1
fi

if x11vnc_pid="$(x11vnc_pid_for_display)"; then
  keep_pid_file_only_if_owned x11vnc "${x11vnc_pid}"
  echo "Using existing x11vnc service on display ${DISPLAY_ID}, port ${VNC_PORT}."
  echo "Viewer services are ready on display ${DISPLAY_ID}, VNC port ${VNC_PORT}."
  exit 0
fi

stop_pid_file x11vnc
stop_matching_processes "x11vnc .* -rfbport ${VNC_PORT}"

if port_is_listening; then
  echo "VNC port ${VNC_PORT} is already in use by another process." >&2
  exit 1
fi

start_detached x11vnc logs/viewer_x11vnc.log \
  x11vnc \
  -display "${DISPLAY_ID}" \
  -localhost \
  -nopw \
  -forever \
  -shared \
  -noxdamage \
  -noxfixes \
  -noscr \
  -nowf \
  -wait 20 \
  -defer 20 \
  -rfbport "${VNC_PORT}"
sleep 1

echo "Viewer services are ready on display ${DISPLAY_ID}, VNC port ${VNC_PORT}."
