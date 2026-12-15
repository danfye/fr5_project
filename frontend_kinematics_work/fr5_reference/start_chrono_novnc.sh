#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${FR5_CHRONO_PROJECT_ROOT:-$(cd "${SCRIPT_DIR}/../.." && pwd)}"
cd "${PROJECT_DIR}"

DISPLAY_ID="${DISPLAY_ID:-:102}"
VNC_PORT="${VNC_PORT:-5901}"
NOVNC_PORT="${NOVNC_PORT:-14600}"
WIDTH="${WIDTH:-1280}"
HEIGHT="${HEIGHT:-720}"
DEPTH="${DEPTH:-24}"
PID_DIR="logs/novnc_pids"
START_CHRONO="${START_CHRONO:-0}"
START_WEBSOCKIFY="${START_WEBSOCKIFY:-1}"

mkdir -p logs "${PID_DIR}" web_runs/novnc_live

stop_pid_file() {
  local name="$1"
  local pid_file="${PID_DIR}/${name}.pid"

  if [[ -f "${pid_file}" ]]; then
    local pid
    pid="$(cat "${pid_file}")"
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

stop_pid_file chrono
stop_pid_file websockify
stop_pid_file x11vnc

if DISPLAY="${DISPLAY_ID}" xdpyinfo >/dev/null 2>&1; then
  echo "Using existing X display ${DISPLAY_ID}."
else
  stop_pid_file xvfb
  start_detached xvfb logs/novnc_xvfb.log \
    Xvfb "${DISPLAY_ID}" -screen 0 "${WIDTH}x${HEIGHT}x${DEPTH}" -nolisten tcp
  sleep 1
fi

if ! DISPLAY="${DISPLAY_ID}" xdpyinfo >/dev/null 2>&1; then
  echo "X display ${DISPLAY_ID} is not available. See logs/novnc_xvfb.log" >&2
  exit 1
fi

start_detached x11vnc logs/novnc_x11vnc.log \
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

if [[ "${START_WEBSOCKIFY}" == "1" ]]; then
  start_detached websockify logs/novnc_websockify.log \
    websockify \
    --web=/usr/share/novnc \
    "127.0.0.1:${NOVNC_PORT}" \
    "127.0.0.1:${VNC_PORT}"
  sleep 1
fi

if [[ "${START_CHRONO}" == "1" ]]; then
  start_detached chrono logs/novnc_chrono.log \
    docker run --rm \
    --user "$(id -u):$(id -g)" \
    -v "${PROJECT_DIR}:${PROJECT_DIR}" \
    -v /tmp/.X11-unix:/tmp/.X11-unix \
    -w "${PROJECT_DIR}" \
    -e DISPLAY="${DISPLAY_ID}" \
    -e LD_LIBRARY_PATH="${PROJECT_DIR}/install/occt_jammy/lib:${PROJECT_DIR}/install/chrono_jammy/lib" \
    -e LIBGL_ALWAYS_SOFTWARE=1 \
    -e MESA_LOADER_DRIVER_OVERRIDE=llvmpipe \
    chrono_gpu_ready:latest \
    ./build_web/base_and_arm_7bodies_revolute_sensor_right/base_and_arm_7bodies_revolute_sensor_right \
      --web-control \
      --joint-speeds "${JOINT_SPEEDS:-0.3,0.2,0,0,0,0}" \
      --start-times "${START_TIMES:-0,1,0,0,0,0}" \
      --duration "${DURATION:-600}" \
      --step-dt "${STEP_DT:-0.002}" \
      --frame-interval 1 \
      --frame-dir "${PROJECT_DIR}/web_runs/novnc_live"
fi

if [[ "${START_WEBSOCKIFY}" == "1" ]]; then
  echo "standalone noVNC is listening on http://127.0.0.1:${NOVNC_PORT}/vnc.html"
else
  echo "standalone noVNC websockify is disabled; the FR5 web page proxies noVNC through port 8080."
fi
if [[ "${START_CHRONO}" == "1" ]]; then
  echo "Chrono log: ${PROJECT_DIR}/logs/novnc_chrono.log"
else
  echo "Chrono is controlled by the web page. Set START_CHRONO=1 to launch a demo immediately."
fi
