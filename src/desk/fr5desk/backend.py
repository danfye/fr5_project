"""Backend process of the desktop software: ``python -m fr5desk.backend`` (UI spec §3.2).

Started by the shell (``--shell-pipe``) or alone for tests and the scripted acceptance. The
control site binds 127.0.0.1 only. The token comes from ``FR5DESK_TOKEN`` or is generated.

Shell channel (``--shell-pipe``):

- stdin, one JSON object per line from the shell: ``{"type": "beat"}`` every 100 ms,
  ``{"type": "event", "name": "blur|minimized|hidden|render-crash"}``,
  ``{"type": "active", "value": true}`` whether the window is the one in use,
  ``{"type": "pdf_done", "path": "...", "ok": true}``,
  ``{"type": "saved", "name": "...", "ok": true}`` when a download has ended. End of file means the
  shell is gone: the motion stops and the backend exits.
- stdout, lines ``FR5DESK-SHELL {json}`` to the shell: ``ready`` (port) once the site listens,
  ``print_pdf`` (url, path) when results are exported, ``arm`` (state ``disconnected``, ``stopped``,
  ``moving`` or ``unconfirmed``) whenever that changes, ``alert`` when the call for the
  emergency stop is not on the screen. Logs go to stderr.

Exit code: 0 normally, 2 when another backend uses the work directory, 3 when the arm was not
proven at rest before the backend had to leave.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import fcntl
import json
import logging
import os
import secrets
import sys
import threading
from pathlib import Path
from typing import Dict, Optional

from aiohttp import web

from fr5desk import api, config, results, station as station_module
from fr5desk.motion import SHELL_EVENTS, Motion, MotionSettings
from fr5desk.records import Session
from fr5desk.station import Station

SHELL_PREFIX = "FR5DESK-SHELL "
SHUTDOWN_TIMEOUT_S = 2.0  # bound on in-flight HTTP requests at exit; WebSockets are closed by DeskApp.stop
EXIT_IN_USE, EXIT_NOT_AT_REST = 2, 3
log = logging.getLogger("fr5desk")


def motion_settings(station: Station, shell_attached: bool) -> MotionSettings:
    return MotionSettings(
        robot_ip=station.robot_ip,
        robot_enabled=station.robot_enabled,
        global_speed=float(station.get("robot.global_speed")),
        move_speed=float(station.get("robot.move_speed")),
        beat_timeout_s=float(station.get("motion.beat_timeout_ms")) / 1000,
        shell_timeout_s=float(station.get("motion.shell_timeout_ms")) / 1000,
        shell_attached=shell_attached,
        stop_accel_deg_s2=float(station.get("motion.stop_accel_deg_s2")),
        stop_ramp_min_s=float(station.get("motion.stop_ramp_min_s")),
        restore_manual_on_exit=bool(station.get("robot.restore_manual_on_exit")),
    )


class _ShellOut:
    """Control lines to the shell on stdout; one writer at a time."""

    def __init__(self) -> None:
        self._lock = threading.Lock()

    def __call__(self, message: Dict[str, object]) -> None:
        line = SHELL_PREFIX + json.dumps(message, ensure_ascii=False)
        with self._lock:
            sys.stdout.write(line + "\n")
            sys.stdout.flush()


def _read_shell(desk: api.DeskApp, loop: asyncio.AbstractEventLoop, stop: asyncio.Event) -> None:
    """stdin reader thread: beats and events go straight to the motion layer (no event-loop hop)."""
    for line in sys.stdin:
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        kind = message.get("type")
        if kind == "beat":
            desk.motion.shell_beat()
        elif kind == "event":
            name = str(message.get("name", ""))
            desk.motion.shell_event(name)
            desk.note(SHELL_EVENTS.get(name, name), "warn")
        elif kind == "active":
            desk.window_active = bool(message.get("value"))
        elif kind == "pdf_done":
            asyncio.run_coroutine_threadsafe(_pdf_done(desk, message), loop)
        elif kind == "saved":
            saved = bool(message.get("ok"))
            desk.push_soon("toast", {"level": "ok" if saved else "warn",
                                     "text": f"{'已保存' if saved else '没有保存成功'}：{message.get('name')}"})
    desk.motion.shell_event("eof")
    loop.call_soon_threadsafe(stop.set)


async def _pdf_done(desk: api.DeskApp, message: Dict[str, object]) -> None:
    """The window has printed the results of a session, or could not."""
    path = Path(str(message.get("path")))
    sessions = [session for session in desk.sessions.values() if session.begun]
    if not any(path.parent.parent == session.directory for session in sessions):       # started over meanwhile
        with contextlib.suppress(ValueError):
            sessions = [Session.load(path.parent.parent)]
    try:
        if not message.get("ok"):
            raise OSError(message.get("error") or "未知原因")
        await asyncio.to_thread(results.pdf_written, sessions, path)
        desk.note("PDF 已生成")
    except OSError as error:
        log.warning("PDF 没有生成：%s", error)
        with contextlib.suppress(OSError):
            await asyncio.to_thread(results.pdf_failed, sessions, path)
        desk.note(f"PDF 没有生成：{error}", "warn")
        await desk.push("toast", {"level": "warn", "text": "PDF 没有生成，请重新导出。"})
    await desk.push_state()


def _lock(work: Path):
    """Single instance per work directory; the open file keeps the lock until the process ends."""
    work.mkdir(parents=True, exist_ok=True)
    handle = open(work / "desk.lock", "a+")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


async def serve(args: argparse.Namespace, station: Station, token: str) -> bool:
    """Run until the shell goes or a signal arrives; whether the arm was at rest at the end."""
    shell_out = _ShellOut() if args.shell_pipe else None
    work = config.work_dir() if args.work_dir is None else args.work_dir

    def arm_state(state: str) -> None:
        shell_out({"type": "arm", "state": state})

    def factory(current: Station) -> Motion:
        return Motion(motion_settings(current, shell_attached=args.shell_pipe),
                      on_state=arm_state if shell_out is not None else None)

    desk = api.DeskApp(station, factory, token, shell_attached=args.shell_pipe, shell_send=shell_out,
                       sessions_root=work / "sessions")
    runner = web.AppRunner(api.create_app(desk), access_log=None, shutdown_timeout=SHUTDOWN_TIMEOUT_S)
    await runner.setup()
    port = station.control_port if args.port is None else args.port
    site = web.TCPSite(runner, "127.0.0.1", port)
    await site.start()
    port = runner.addresses[0][1]
    url = f"http://127.0.0.1:{port}/#token={token}"
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    if shell_out is not None:
        shell_out({"type": "ready", "port": port})
        threading.Thread(target=_read_shell, args=(desk, loop, stop), name="fr5desk-shell-in", daemon=True).start()
    else:
        print(f"{config.APP_NAME} 后端：{url}", file=sys.stderr, flush=True)
    for signum in (2, 15):  # SIGINT, SIGTERM: controlled stop through Motion.close
        loop.add_signal_handler(signum, stop.set)
    await stop.wait()
    log.info("后端退出")
    await runner.cleanup()
    return desk.arm_at_rest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m fr5desk.backend", description=f"{config.APP_NAME} 后端")
    parser.add_argument("--port", type=int, default=None, help="控制站点端口（默认取工位配置；0 为任选空闲端口）")
    parser.add_argument("--work-dir", type=Path, default=None, help="会话目录的上级（默认 work/desk 或 FR5DESK_WORK）")
    parser.add_argument("--station", type=Path, default=None, help="工位配置文件（默认 FR5_STATION_CONFIG 或 ~/.config/fr5/station.toml）")
    parser.add_argument("--shell-pipe", action="store_true", help="由外壳启动：stdin 收心跳与事件，stdout 发控制行")
    return parser


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    work = args.work_dir or config.work_dir()
    handle = _lock(work)
    if handle is None:
        print(f"另一个后端正在使用 {work}（{work / 'desk.lock'}）", file=sys.stderr)
        return EXIT_IN_USE
    station = station_module.load(args.station)
    for problem in station.problems:
        log.warning("工位配置：%s", problem)
    token = os.environ.get(config.TOKEN_ENV) or secrets.token_urlsafe(24)
    try:
        at_rest = asyncio.run(serve(args, station, token))
    finally:
        handle.close()
    return 0 if at_rest else EXIT_NOT_AT_REST


if __name__ == "__main__":
    sys.exit(main())
