"""HTTP and WebSocket interface of the backend (aiohttp), UI spec §3.2.

The control site binds 127.0.0.1. POST routes need the shell's token (header ``X-FR5-Token``);
the control WebSocket ``/ws`` needs it as its first message, and only one control connection is
kept (a second one is refused). Connections without the token are read-only: they receive the
state but their ``hold``/``beat`` messages are ignored. Step availability comes from
:mod:`fr5desk.gating` only; every action checks it again here.

Routes under ``/api/e1``, ``/api/e2`` and ``/api/e3`` belong to the experiment of the open session and are refused
for the others. What only experiment 1 has is in :mod:`fr5desk.api_statics`, for experiment 3 in
:mod:`fr5desk.api_dynamics`; the recorded sessions for the teacher are in :mod:`fr5desk.api_history`.
"""
from __future__ import annotations

import asyncio
import hmac
import importlib.metadata
import json
import logging
import platform
import subprocess
import sys
from typing import Dict, Tuple

import numpy as np
from aiohttp import WSMsgType, web

from fr5desk import (api_dynamics, api_history, api_statics, compare, config, gating, history, kinematics, pushing,
                     station as station_module, statics, words)
from fr5desk.calibration import PUSH
from fr5desk.desk import (DESK_KEY, REAL_IDLE, DeskApp, at_arm_step, body_of, desk_of, json_error, need_session, not_busy,
                          not_moving, ok, reply, teacher, working_on)
from fr5desk.records import Session

AUTH_TIMEOUT_S = 5.0
REJECTED_CODE = 4001
STL_NAMES = {"base", *(f"child{i}" for i in range(1, 8))}
EXPERIMENT = "/api/{experiment:e1|e2|e3}"

log = logging.getLogger(__name__)


@web.middleware
async def guard(request: web.Request, handler):
    """Token on every POST; ValueError and friends become a 400 with the Chinese reason.

    After a POST every WebSocket client gets the new state, not only the caller (its response
    already carries it): viewers, and a page whose state another client changed, stay current.
    """
    desk = desk_of(request)
    if request.method == "POST":
        supplied = request.headers.get("X-FR5-Token", "")
        if not hmac.compare_digest(supplied, desk.token):
            return json_error(403, "这个窗口只能查看，不能操作")
    try:
        response = await handler(request)
    except web.HTTPException:
        raise
    except (ValueError, KeyError, RuntimeError) as error:
        text = words.plain(error)
        if text != str(error):
            log.warning("%s：%s", text, error)
        desk.note(text, "warn")
        response = json_error(400, text)
    if request.method == "POST":
        await desk.push_state()
    return response


def working(request: web.Request, experiment: str = "") -> Tuple[DeskApp, Session]:
    """The open session, which has to be of the experiment in the path (or the one given)."""
    desk = desk_of(request)
    return desk, working_on(desk, experiment or request.match_info["experiment"])


# --- routes ------------------------------------------------------------------------------------

routes = web.RouteTableDef()


@routes.get("/")
async def index(request: web.Request) -> web.StreamResponse:
    return web.FileResponse(config.STATIC_DIR / "index.html", headers={"Cache-Control": "no-store"})


@routes.get("/assets/stl/{name}.stl")
async def stl(request: web.Request) -> web.StreamResponse:
    name = request.match_info["name"]
    if name not in STL_NAMES:
        raise web.HTTPNotFound()
    return web.FileResponse(config.STL_DIR / f"{name}.stl", headers={"Content-Type": "model/stl"})


@routes.get("/files/{path:.+}")
async def session_file(request: web.Request) -> web.StreamResponse:
    desk = desk_of(request)
    if desk.session is None:
        raise web.HTTPNotFound()
    root = desk.session.directory.resolve()
    path = (root / request.match_info["path"]).resolve()
    if root not in path.parents or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


@routes.get("/api/state")
async def get_state(request: web.Request) -> web.Response:
    return ok(desk_of(request))


@routes.get("/api/scene")
async def get_scene(request: web.Request) -> web.Response:
    """The arm and the plate on it."""
    desk = desk_of(request)
    plate = desk.plate()
    if plate["kind"] == PUSH.key:
        shape = await asyncio.to_thread(pushing.scene, desk.place)
    else:
        shape = await asyncio.to_thread(statics.scene, plate["psi0_deg"], plate["thickness_mm"])
    return reply({**kinematics.scene(), "plate": plate, "shape": shape})


@routes.get("/api/layout")
async def get_layout(request: web.Request) -> web.Response:
    """Where the dividers of the page were left; {} for the standard layout, also when the file is no good."""
    try:
        stored = json.loads(desk_of(request).layout_path.read_text(encoding="utf-8"))
        return web.json_response(_layout(stored))
    except (OSError, ValueError, TypeError, AttributeError):
        return web.json_response({})


@routes.post("/api/layout")
async def save_layout(request: web.Request) -> web.Response:
    path = desk_of(request).layout_path
    layout = _layout(await body_of(request))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(layout), encoding="utf-8")
    return web.json_response(layout)


def _layout(sizes: Dict[str, object]) -> Dict[str, float]:
    """Width of the step panel in px and height of the 3D view in %, those that were changed."""
    return {key: float(sizes[key]) for key in ("panel", "split")
            if sizes.get(key) is not None and np.isfinite(float(sizes[key]))}


@routes.post("/api/session")
async def start_session(request: web.Request) -> web.Response:
    desk = desk_of(request)
    not_moving(desk)
    if desk.maintenance:
        raise ValueError("维护模式中，不能开始实验")
    body = await body_of(request)
    experiment = str(body.get("experiment") or "e2")
    if experiment not in config.STEPS:
        raise ValueError(f"没有实验 {experiment}")
    students = [str(item).strip() for item in body.get("students", []) if str(item).strip()]
    if not students:
        raise ValueError("请至少填写一个学号")
    group = str(body.get("group", "")).strip() or "-".join(students)    # optional; seeds the hand-calc instant
    not_busy(desk)
    await desk.release_arm()
    desk.session = Session.create(desk.sessions_root, station_id=desk.station.id, station_sha256=desk.station.sha256,
                                  group=group, students=students, experiment=experiment, commit=desk.commit)
    desk.current_step = "prepare"
    desk.note(f"{config.EXPERIMENT_NAMES[experiment]}开始")
    return ok(desk)


@routes.post("/api/session/resume")
async def resume_session(request: web.Request) -> web.Response:
    """Go on with the last session after the software ended in the middle of it."""
    desk = desk_of(request)
    not_moving(desk)
    if desk.maintenance:
        raise ValueError("维护模式中，不能开始实验")
    not_busy(desk)
    session = desk.last_session
    if session is None or desk.session is not None:
        raise ValueError("没有可以继续的实验")
    async with desk.busy_with("打开上次的实验"):
        await desk.release_arm()
        try:
            await asyncio.to_thread(desk.experiments[session.experiment].reopen, session)
            desk.session = session
            session.event("session_resumed")
            step = desk.last_open_step(session.last_step())
            desk.snapshot()                 # the page can show all of it
        except OSError:                     # the disk, not the file: worth another try
            desk.session = None
            raise
        except Exception as error:
            log.exception("上次的实验不能继续")
            desk.session = desk.last_session = None
            raise ValueError("上次的实验不能继续，请开始新实验") from error
    if step == "compare":
        try:
            await desk.refresh_compare()
        except (ValueError, OSError):       # its data are gone; the student can run again
            log.exception("上次的对照没有更新")
            step = desk.last_open_step("real")
    desk.current_step = step
    desk.note("继续上次的实验")
    return ok(desk)


@routes.post("/api/step")
async def set_step(request: web.Request) -> web.Response:
    desk = desk_of(request)
    session = need_session(desk)
    not_moving(desk)
    key = str((await body_of(request)).get("step", ""))
    if key not in config.STEP_KEYS[session.experiment]:
        raise ValueError(f"没有步骤 {key}")
    desk.require(key)
    if key == "compare":
        await desk.refresh_compare()        # takes seconds, in which the page of the real step still works
    await desk.stop_reading()
    if desk.current_step in gating.ARM_STEPS and key not in gating.ARM_STEPS:
        not_moving(desk)
        await desk.release_arm()
    desk.current_step = key
    session.enter_step(key)
    if key == "compare":
        await desk.follow_runs()            # a run can have ended while the arm was released
    return ok(desk)


@routes.post(EXPERIMENT + "/quiz")
async def quiz(request: web.Request) -> web.Response:
    desk, session = working(request)
    desk.require("prepare")
    desk.experiment.submit_quiz(session, dict((await body_of(request)).get("answers") or {}))
    return ok(desk)


@routes.post(EXPERIMENT + "/condition")
async def condition(request: web.Request) -> web.Response:
    desk, session = working(request)
    not_moving(desk)
    desk.require("condition")
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，完成后再改工况")
    changed, usable, text = await asyncio.to_thread(desk.experiment.set_condition, session, await body_of(request))
    if changed:
        await desk.release_arm()
    desk.note(text, "info" if usable else "warn")
    return ok(desk)


@routes.post(EXPERIMENT + "/handcalc")
async def submit_handcalc(request: web.Request) -> web.Response:
    desk, session = working(request)
    desk.require("handcalc")
    values = dict((await body_of(request)).get("values") or {})
    await asyncio.to_thread(desk.experiment.submit_handcalc, session, values)
    return ok(desk)


@routes.post(EXPERIMENT + "/theory")
async def theory(request: web.Request) -> web.Response:
    desk, session = working(request)
    desk.require("theory")
    async with desk.busy_with("理论计算"):
        await asyncio.to_thread(desk.experiment.run_theory, session)
    desk.note("理论计算完成")
    return ok(desk)


@routes.post(EXPERIMENT + "/simulation")
async def simulation(request: web.Request) -> web.Response:
    desk, session = working(request)
    desk.require("simulation")
    not_busy(desk)
    fingerprint, solver = session.fingerprint, desk.experiment
    session.update_progress(fingerprint=fingerprint, simulation={"state": "running", "progress": None})   # an earlier result is void
    desk.busy = "仿真"

    async def solve() -> None:
        try:
            await asyncio.to_thread(solver.run_simulation, session, fingerprint, lambda data: desk.push_soon("progress", data))
            desk.simulation_error = ""
            desk.note("仿真完成")
        except Exception as error:
            session.update_progress(fingerprint=fingerprint, simulation={"state": "failed", "message": str(error)})
            session.event("simulation_failed", reason=str(error))
            log.exception("仿真失败")
            desk.simulation_error = str(error) or type(error).__name__
            desk.note("仿真没有完成", "warn")
        finally:
            desk.busy = None
            await desk.push_state()

    asyncio.create_task(solve())
    return ok(desk, status=202)


# Connecting, enabling and releasing are the same in every experiment, and for the teacher in maintenance mode.

@routes.post(EXPERIMENT + "/real/prepare")
async def real_prepare(request: web.Request) -> web.Response:
    desk = desk_of(request)
    async with desk.arm_access:
        at_arm_step(desk)
        result = await asyncio.to_thread(desk.motion.prepare)
        desk.real.update(result)
        if result.get("connected"):
            await desk.ask_sensor()
    if desk.session is not None:
        desk.session.event("real_prepare", connected=result.get("connected"), reasons=result.get("reasons"))
    return ok(desk)


@routes.post(EXPERIMENT + "/real/enable")
async def real_enable(request: web.Request) -> web.Response:
    desk = desk_of(request)
    async with desk.arm_access:
        at_arm_step(desk)
        result = await asyncio.to_thread(desk.motion.enable_auto)
        desk.real.update(result)
    if desk.session is not None:
        desk.session.event("real_enable", reasons=result.get("reasons"))
    return ok(desk)


@routes.post("/api/e2/real/arm")
async def real_arm(request: web.Request) -> web.Response:
    epoch = desk_of(request).motion.arm_epoch    # a disarm or disconnect from here on cancels this arming
    desk, session = working(request, "e2")
    at_arm_step(desk)
    not_moving(desk)
    phase = str((await body_of(request)).get("phase", ""))
    if phase not in ("start", "trajectory"):
        raise ValueError("phase 只能是 start 或 trajectory")
    desk.may_arm()
    fingerprint = session.fingerprint
    item = kinematics.planned(session, fingerprint)
    run_dir = session.next_run_dir(fingerprint) if phase == "trajectory" else session.next_start_dir(fingerprint)
    await asyncio.to_thread(desk.motion.arm, phase, item.trajectory, run_dir,
                            desk.run_finished_callback(session, fingerprint, phase), epoch)
    session.event("armed", phase=phase)
    desk.note("准备" + ("移到起点" if phase == "start" else "执行轨迹"))
    return ok(desk)


@routes.post(EXPERIMENT + "/real/disarm")
async def real_disarm(request: web.Request) -> web.Response:
    desk = desk_of(request)
    await asyncio.to_thread(desk.motion.disarm)
    if desk.session is not None:
        desk.session.event("disarmed")
    return ok(desk)


@routes.post(EXPERIMENT + "/real/confirm-stopped")
async def real_confirm_stopped(request: web.Request) -> web.Response:
    """A teacher at the arm says it stands, when the controller's data cannot show it."""
    desk = desk_of(request)
    await asyncio.to_thread(desk.motion.confirm_stopped)
    desk.note("老师确认机械臂已停止", "warn")
    if desk.session is not None:
        desk.session.event("stop_confirmed_by_teacher")
    return ok(desk)


@routes.post("/api/e2/compare/select")
async def compare_select(request: web.Request) -> web.Response:
    desk, session = working(request, "e2")
    desk.require("compare")
    index = int((await body_of(request)).get("run") or compare.default_run(session) or 0)
    async with desk.busy_with("生成对照"):
        await asyncio.to_thread(compare.build, session, index)
    return ok(desk)


@routes.post(EXPERIMENT + "/compare/analysis")
async def compare_analysis(request: web.Request) -> web.Response:
    desk, session = working(request)
    desk.require("compare")
    desk.experiment.set_analysis(session, str((await body_of(request)).get("text", "")))
    return ok(desk)


@routes.get(EXPERIMENT + "/report/preview")
async def report_preview(request: web.Request) -> web.Response:
    """The report as an export would write it now, for the report step."""
    desk, session = working(request)
    desk.require("report")
    page = await asyncio.to_thread(desk.experiment.render, session)
    return web.Response(text=page, content_type="text/html", headers={"Cache-Control": "no-store"})


@routes.post(EXPERIMENT + "/report/export")
async def report_export(request: web.Request) -> web.Response:
    desk, session = working(request)
    desk.require("report")
    async with desk.busy_with("导出报告"):
        stored = await asyncio.to_thread(desk.experiment.export, session)
    if desk.shell_send is not None:
        desk.shell_send({"type": "print_pdf", "url": stored["files"]["html"], "path": stored["pdf_path"]})
        desk.note("报告已导出")
    else:
        desk.note("报告已导出，没有软件窗口时不生成 PDF", "warn")
    return ok(desk)


@routes.get(EXPERIMENT + "/series/{kind}")
async def series(request: web.Request) -> web.Response:
    desk, session = working(request)
    build = desk.experiment.series.get(request.match_info["kind"])
    if build is None:
        raise web.HTTPNotFound()
    return web.json_response(await asyncio.to_thread(build, session))


# --- maintenance -------------------------------------------------------------------------------

@routes.post("/api/maintenance/enter")
async def maintenance_enter(request: web.Request) -> web.Response:
    desk = desk_of(request)
    not_moving(desk)
    not_busy(desk)
    await desk.release_arm()
    desk.maintenance = True
    if desk.session is not None:
        desk.session.event("maintenance_enter")
    desk.note("进入维护模式", "warn")
    return ok(desk)


def _arm_settings(station: station_module.Station) -> Tuple[object, ...]:
    return (station.robot_ip, station.robot_enabled,
            {key: value for key, value in station.values.items() if key.startswith(("robot.", "motion."))})


async def _take_over(desk: DeskApp, station: station_module.Station) -> None:
    """Work with changed settings from here on; new ones for the arm itself need a new connection to it."""
    if station.values == desk.station.values and station.problems == desk.station.problems:
        return
    await asyncio.to_thread(desk.motion.disarm)         # what is ready to move was checked against the old ones
    connection = _arm_settings(station) != _arm_settings(desk.station)
    if connection:
        await desk.release_arm()
        await asyncio.to_thread(desk.motion.close)
    desk.use_station(station)
    if connection:
        desk.motion = desk.motion_factory(station)
        desk.motion.start()
        desk.real = dict(REAL_IDLE)
    if desk.session is not None and desk.session.fingerprint:
        await asyncio.to_thread(desk.experiment.recheck_condition, desk.session)


@routes.post("/api/maintenance/exit")
async def maintenance_exit(request: web.Request) -> web.Response:
    desk = desk_of(request)
    if not desk.maintenance:
        raise ValueError("不在维护模式")
    not_moving(desk)
    await desk.stop_reading()
    await desk.release_arm()
    await _take_over(desk, station_module.load(desk.station.path))
    desk.maintenance, desk.procedure = False, None
    await asyncio.to_thread(history.clear, api_history.zip_dir(desk))
    desk.current_step = desk.last_open_step(desk.current_step)
    if desk.session is not None:
        desk.session.event("maintenance_exit")
    desk.note("退出维护模式")
    return ok(desk)


@routes.get("/api/maintenance/station")
async def maintenance_station(request: web.Request) -> web.Response:
    desk = desk_of(request)
    return web.json_response(station_module.form(station_module.load(desk.station.path)))


@routes.post("/api/maintenance/station")
async def maintenance_station_save(request: web.Request) -> web.Response:
    desk = teacher(request)
    values = dict((await body_of(request)).get("values") or {})
    not_moving(desk)
    await desk.stop_reading()
    try:
        saved, backup = station_module.save(values, desk.station.path)
    except ValueError as error:
        return json_error(400, "参数没有保存", problems=str(error).split("；"))
    desk.note(f"参数已保存{'，旧文件备份为 ' + backup.name if backup else ''}")
    # At once: the arm may be moved before the teacher leaves, and the box stands where the new settings say.
    await _take_over(desk, station_module.load(desk.station.path))
    return reply(station_module.form(saved))


@routes.post("/api/maintenance/station/test")
async def maintenance_station_test(request: web.Request) -> web.Response:
    desk = desk_of(request)
    await asyncio.sleep(2.0)
    raw = desk.raw_status()
    reader = raw.get("reader") or {}
    lines = []
    if reader.get("layout_mismatch"):
        lines.append("实时数据：格式不符，SDK 与控制器的版本不一致")
    elif reader.get("ok"):
        lines.append(f"实时数据：正常，每秒 {reader.get('rate_hz') or 0:.0f} 帧，延迟 {reader.get('age_ms') or 0:.0f} ms")
    else:
        lines.append(f"实时数据：没有收到（{reader.get('error') or '控制器没有响应'}）")
    problems = desk.robot_problems(raw)
    lines.append("机械臂故障：无" if not raw.get("faults") else "机械臂故障：" + "、".join(map(str, raw["faults"])))
    return reply({"ok": not problems, "lines": lines})


def _fonts() -> str:
    try:
        output = subprocess.run(["fc-list", ":lang=zh", "family"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    families = sorted({line.split(",")[0].strip() for line in output.splitlines() if line.strip()})
    preferred = [name for name in families if "Noto Sans CJK" in name or "Source Han Sans" in name]
    return (preferred or families or [""])[0]


def _version(package: str) -> str:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return "未安装"


@routes.get("/api/maintenance/diagnostics")
async def maintenance_diagnostics(request: web.Request) -> web.Response:
    desk = desk_of(request)
    font = await asyncio.to_thread(_fonts)
    rows = [
        {"label": "软件版本", "value": desk.commit},
        {"label": "Python", "value": f"{platform.python_version()}（{sys.executable}）"},
        {"label": "aiohttp", "value": _version("aiohttp")},
        {"label": "PySide6", "value": _version("PySide6")},
        {"label": "参数文件", "value": str(desk.station.path)},
        {"label": "数据文件夹", "value": str(desk.sessions_root.parent)},
        {"label": "控制器地址", "value": desk.station.robot_ip if desk.station.robot_enabled else "未启用"},
        {"label": "软件窗口", "value": "已连接" if desk.shell_attached else "没有窗口"},
    ]
    checks = [
        {"label": "中文字体", "ok": bool(font), "detail": font or "未找到（fc-list :lang=zh）"},
        {"label": "仿真计算", "ok": desk.chrono and not desk.simulation_error,
         "detail": f"上次仿真失败：{desk.simulation_error}" if desk.simulation_error
         else "Chrono 8 可用" if desk.chrono else "Chrono 8 不可用，仿真和后面的实机步骤做不了"},
        {"label": "三维模型", "ok": all((config.STL_DIR / f"{name}.stl").is_file() for name in STL_NAMES),
         "detail": str(config.STL_DIR)},
        {"label": "参数设置", "ok": not desk.station.problems, "detail": "；".join(desk.station.problems) or "完整"},
    ]
    return reply({"rows": rows, "checks": checks})


# --- WebSocket ---------------------------------------------------------------------------------

@routes.get("/ws")
async def websocket(request: web.Request) -> web.WebSocketResponse:
    desk = desk_of(request)
    ws = web.WebSocketResponse(heartbeat=None)
    await ws.prepare(request)
    control = False
    try:
        first = await ws.receive(timeout=AUTH_TIMEOUT_S)
    except asyncio.TimeoutError:
        await ws.close()
        return ws
    if first.type == WSMsgType.TEXT:
        try:
            message = json.loads(first.data)
        except json.JSONDecodeError:
            message = {}
        supplied = str(message.get("token", "")) if message.get("type") == "auth" else ""
        if supplied and hmac.compare_digest(supplied, desk.token):
            if desk.control_ws is not None and not desk.control_ws.closed:
                await ws.send_str(json.dumps({"type": "rejected", "data": {"reason": "软件已在另一个窗口中打开，这里只能查看。"}},
                                             ensure_ascii=False))
                await ws.close(code=REJECTED_CODE)
                return ws
            desk.control_ws, control = ws, True
    if not control:
        desk.viewers.add(ws)
    desk._transports[ws] = request.transport
    try:
        await ws.send_str(json.dumps({"type": "hello", "data": {"control": control}}))
        await ws.send_str(json.dumps({"type": "state", "data": desk.snapshot()}, ensure_ascii=False))
        async for msg in ws:
            if msg.type != WSMsgType.TEXT or not control:
                continue
            try:
                message = json.loads(msg.data)
            except json.JSONDecodeError:
                continue
            kind = message.get("type")
            if kind == "beat":
                desk.motion.page_beat()
            elif kind == "alert_shown":
                desk.page_shows = message.get("call")
            elif kind == "hold":
                down = bool((message.get("data") or message).get("down"))
                desk.motion.hold(down)
                if desk.session is not None:
                    desk.session.event("hold", down=down)
    finally:
        desk._transports.pop(ws, None)
        if control:
            desk.control_ws = None
            desk.control_page_gone()
            await asyncio.to_thread(desk.motion.control_closed)
        else:
            desk.viewers.discard(ws)
    return ws


async def _clear_zip(app: web.Application) -> None:
    """A zip of student data does not stay behind when the software ended before the teacher left the page."""
    await asyncio.to_thread(history.clear, api_history.zip_dir(app[DESK_KEY]))


def create_app(desk: DeskApp) -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=4 * 1024 * 1024)
    app[DESK_KEY] = desk
    app.add_routes([*api_history.routes, *api_statics.routes, *api_dynamics.routes, *routes])
    app.router.add_static("/static/", config.STATIC_DIR, show_index=False)
    app.on_startup.append(_clear_zip)
    app.on_startup.append(desk.start)
    # on_shutdown, not on_cleanup: aiohttp waits (60 s by default) for open handlers between the two,
    # and an open WebSocket only returns once desk.stop closes it.
    app.on_shutdown.append(desk.stop)
    return app
