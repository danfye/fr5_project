"""HTTP and WebSocket interface of the backend (aiohttp), UI spec §3.2.

The control site binds 127.0.0.1. POST routes need the shell's token (header ``X-FR5-Token``);
the control WebSocket ``/ws`` needs it as its first message, and only one control connection is
kept (a second one is refused). Connections without the token are read-only: they receive the
state but their ``hold``/``beat`` messages are ignored. Step availability comes from
:mod:`fr5desk.gating` only; every action checks it again here.
"""
from __future__ import annotations

import asyncio
import contextlib
import hmac
import importlib.metadata
import itertools
import json
import logging
import platform
import subprocess
import sys
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
from aiohttp import WSMsgType, web

from fr5desk import compare, config, gating, kinematics, report, station as station_module, words
from fr5desk.records import Session, unfinished
from fr5desk.station import Station
from fr5lab import frames
from fr5lab.model import forward_kinematics
from fr5lab.rigid_body import point_motion

STATUS_PERIOD_S = 0.1
LIVE_PERIOD_S = 0.04
# The page has this long to say that its call for the emergency stop is on the screen.
ALERT_SHOWN_WITHIN_S = 0.4
# A page that takes no data for this long, once the socket buffers are full, has hung.
SEND_WITHIN_S = 1.0
AUTH_TIMEOUT_S = 5.0
STL_NAMES = {"base", *(f"child{i}" for i in range(1, 8))}
REJECTED_CODE = 4001
ZERO_RATES = (0.0,) * 6
# The tables of fr5lab.robot.arm, which needs the vendor SDK; the backend also runs without it.
MODE_NAMES = {0: "自动", 1: "手动"}
REAL_IDLE = {"connected": False, "reasons": [], "needs_enable": None, "needs_auto": None, "start_reached": False}

log = logging.getLogger(__name__)


def _chrono_available() -> bool:
    try:
        from chrono_env import pychrono_available   # src/sim, on sys.path through fr5desk.kinematics
        return bool(pychrono_available())
    except Exception:       # a broken runtime must not stop the backend
        return False


class DeskApp:
    """State of one running backend: station, motion, the open session and the connections."""

    def __init__(self, station: Station, motion_factory: Callable[[Station], object], token: str, *,
                 shell_attached: bool = False, shell_send: Optional[Callable[[Dict[str, object]], None]] = None,
                 sessions_root: Optional[Path] = None):
        self.station = station
        self.motion_factory = motion_factory
        self.motion = motion_factory(station)
        self.token = token
        self.shell_attached = shell_attached
        self.shell_send = shell_send
        self.sessions_root = sessions_root or config.work_dir() / "sessions"
        self.layout_path = self.sessions_root.parent / "layout.json"
        self.session: Optional[Session] = None
        self.last_session = unfinished(self.sessions_root)      # offered until a session is open
        self.simulation_error = ""      # why the last simulation gave no result, for the teacher
        self.current_step = "prepare"
        self.maintenance = False
        self.control_ws: Optional[web.WebSocketResponse] = None
        self.viewers: set = set()
        self.messages: deque = deque(maxlen=40)
        self.busy: Optional[str] = None
        self._revision = itertools.count(1)     # snapshot order: a page drops a snapshot older than its own
        self.real: Dict[str, object] = dict(REAL_IDLE)
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.arm_access: Optional[asyncio.Lock] = None          # connecting, enabling and releasing, one at a time
        self.chrono = _chrono_available()
        self.commit = config.software_commit()
        self._tasks: List[asyncio.Task] = []
        self.arm_at_rest = True         # what closing the motion layer found; the backend's exit code
        self._transports: Dict[web.WebSocketResponse, object] = {}
        # Calls for the emergency stop, "alert" (the arm may be moving) and "estop_first" (it may still start):
        # the one the page says is on its screen (or None), since when one is due that it does not show,
        # when one was due last, and the calls left to the shell.
        self.page_shows: object = None
        self.window_active = True       # the shell says when another program is in front of its window
        self._alert_owed: Optional[float] = None
        self._alert_due_at = 0.0
        self._alert_told: set = set()

    # --- messages and pushes -------------------------------------------------------------------

    def note(self, text: str, level: str = "info") -> None:
        self.messages.append({"time": datetime.now().strftime("%H:%M:%S"), "level": level, "text": text})

    async def push(self, kind: str, data: object) -> None:
        message = json.dumps({"type": kind, "data": data}, ensure_ascii=False)
        targets = [ws for ws in [self.control_ws, *self.viewers] if ws is not None and not ws.closed]
        await asyncio.gather(*(self._send(ws, message) for ws in targets))

    async def _send(self, ws: web.WebSocketResponse, message: str) -> None:
        """To one page. One that has stopped reading is cut off: what waits for it must not hold up the others."""
        try:
            await asyncio.wait_for(ws.send_str(message), SEND_WITHIN_S)
        except asyncio.TimeoutError:
            self._cut_off(ws)
        except (ConnectionError, RuntimeError):
            pass

    async def _close(self, ws: web.WebSocketResponse) -> None:
        """Say goodbye to a page, but the arm waits for this: not longer than SEND_WITHIN_S."""
        try:
            await asyncio.wait_for(ws.close(), SEND_WITHIN_S)
        except asyncio.TimeoutError:
            self._cut_off(ws)
        except (ConnectionError, RuntimeError):
            pass

    def _cut_off(self, ws: web.WebSocketResponse) -> None:
        transport = self._transports.get(ws)
        if transport is not None:
            log.warning("一个页面不再接收数据，断开它")
            transport.abort()       # a close frame would only join the queue

    async def push_state(self) -> None:
        await self.push("state", self.snapshot())

    def push_soon(self, kind: str, data: object) -> None:
        """Push from a worker thread."""
        if self.loop is not None:
            asyncio.run_coroutine_threadsafe(self.push(kind, data), self.loop)

    # --- status --------------------------------------------------------------------------------

    def raw_status(self) -> Dict[str, object]:
        try:
            return dict(self.motion.status())
        except Exception as error:      # status must never break the page
            return {"reader": {"ok": False, "error": str(error)}}

    def robot_problems(self, raw: Dict[str, object]) -> List[str]:
        reader = raw.get("reader") or {}
        problems = []
        if reader.get("layout_mismatch"):
            problems.append("实时数据格式与控制器版本不符，请告诉老师")
        elif reader.get("age_ms") is not None and not reader.get("ok"):
            problems.append(words.STREAM_LOST)
        elif not reader.get("ok"):
            problems.append(words.NO_STREAM)
        return problems + [words.plain(item) for item in raw.get("faults") or []]    # the pressed e-stop is one of them

    def status(self) -> Dict[str, object]:
        raw = self.raw_status()
        reader = raw.get("reader") or {}
        problems = self.robot_problems(raw)
        moving = bool(raw.get("moving"))
        needs_real = self.current_step == "real"
        # The student sees one word; the 20004 detail is in the maintenance diagnostics.
        if reader.get("layout_mismatch"):
            controller = ("数据异常", "error")
        elif reader.get("age_ms") is not None and not reader.get("ok"):
            controller = ("中断", "error")
        elif not reader.get("ok"):
            controller = ("离线", "error" if self.station.robot_enabled else "idle")
        else:
            controller = ("在线", "ok")
        mode = MODE_NAMES.get(raw.get("mode"))
        enabled = raw.get("enabled")
        faults = [words.plain(item).removeprefix("故障") for item in raw.get("faults") or [] if item != config.ESTOP_PRESSED]
        items = [
            {"key": "state20004", "label": "控制器", "value": controller[0], "level": controller[1]},
            {"key": "command", "label": "机械臂", "value": "已连接" if raw.get("connected") else "未连接",
             "level": "ok" if raw.get("connected") else "idle"},
            {"key": "mode", "label": "模式", "value": mode or "—",
             "level": "warn" if needs_real and mode == "手动" else ("idle" if mode is None else "ok")},
            {"key": "enable", "label": "使能", "value": "—" if enabled is None else ("已使能" if enabled else "未使能"),
             "level": "warn" if needs_real and enabled is False else ("idle" if enabled is None else "ok")},
            {"key": "fault", "label": "故障", "value": "、".join(faults) if faults else "无",
             "level": "error" if faults else ("ok" if reader.get("ok") else "idle")},
            {"key": "estop", "label": "急停", "value": "已按下" if raw.get("estop") else ("未按下" if reader.get("ok") else "—"),
             "level": "error" if raw.get("estop") else ("ok" if reader.get("ok") else "idle")},
        ]
        return {"items": items, "moving": moving, "red": any(item["level"] == "error" for item in items),
                "q_deg": raw.get("q_deg"), "phase": raw.get("phase"), "armed": raw.get("armed"),
                "problems": problems, "enabled": enabled, "auto": None if raw.get("mode") is None else raw["mode"] == 0,
                "stop": raw.get("stop"),
                "blocking": [words.plain(item) for item in raw.get("blocking") or []] if reader.get("ok") else None}

    def _readiness(self, status: Dict[str, object]) -> Dict[str, object]:
        """The last 「连接机械臂」 result, with enable and mode as the controller reports them now."""
        connected = bool(self.real.get("connected"))
        reasons = dict.fromkeys(words.plain(text) for text in self.real.get("reasons") or [])
        preflight = [text for text in reasons if text not in status["problems"]]
        live = connected and status["enabled"] is not None and status["auto"] is not None
        return {"connected": connected, "preflight": preflight,
                "needs_enable": not status["enabled"] if live else self.real.get("needs_enable"),
                "needs_auto": not status["auto"] if live else self.real.get("needs_auto")}

    def _drop_settled(self, status: Dict[str, object]) -> bool:
        """Forget what the last 「连接机械臂」 found once the live stream no longer shows it; whether anything went."""
        found = self.real.get("reasons") or []
        if not self.real.get("connected") or status["blocking"] is None:
            return False
        self.real["reasons"] = [text for text in found if words.plain(text) in status["blocking"]]
        return len(self.real["reasons"]) < len(found)

    async def release_arm(self) -> None:
        """Leaving the real step, a new session or maintenance: disarm and disconnect.

        ``Motion.disconnect`` ends servo mode, switches to manual and disables the arm when the
        station asks for it (``restore_manual_on_exit``) and closes XMLRPC; 20004 stays open. It
        refuses (MotionError) while the arm is not proven at rest. A connecting or enabling under way
        ends first, so it cannot bring the arm back afterwards.
        """
        async with self.arm_access:
            await asyncio.to_thread(self.motion.disconnect)
            self.real = dict(REAL_IDLE)

    @contextlib.asynccontextmanager
    async def busy_with(self, what: str):
        """One long task at a time; the condition cannot change while it runs."""
        if self.busy:
            raise ValueError(f"正在{self.busy}，请稍候")
        self.busy = what
        try:
            yield
        finally:
            self.busy = None

    async def refresh_compare(self) -> None:
        """Bring the comparison to the latest complete run; returns with nothing newer in the records."""
        while self.session is not None and compare.outdated(self.session):
            if self.busy:
                await asyncio.sleep(0.05)
            else:
                async with self.busy_with("生成对照"):
                    await asyncio.to_thread(compare.build, self.session, compare.default_run(self.session))

    async def follow_runs(self) -> None:
        """The comparison is on the page while a run is added to the records."""
        try:
            await self.refresh_compare()
        except (ValueError, OSError) as error:
            log.exception("对照没有更新")
            self.note(words.plain(error), "warn")

    # --- gating --------------------------------------------------------------------------------

    @property
    def allow_slow(self) -> bool:
        return bool(self.station.get("motion.allow_slow"))

    def gate_inputs(self, status: Optional[Dict[str, object]] = None) -> gating.Inputs:
        status = status or self.status()
        session = self.session
        if session is None:
            return gating.Inputs(maintenance=self.maintenance, moving=status["moving"])
        progress = session.progress() if session.fingerprint else {}
        simulation = progress.get("simulation") or {}
        collision = simulation.get("collision") or {}
        done_elsewhere = set()
        for fingerprint, other in session.data["progress"].items():
            if fingerprint == session.fingerprint:
                continue
            done_elsewhere.update(key for key in ("theory", "compare", "report") if other.get(key))
            if (other.get("simulation") or {}).get("state") == "done":
                done_elsewhere.add("simulation")
            if other.get("handcalc"):
                done_elsewhere.add("handcalc")
            if any(run.get("outcome") == "completed" for run in other.get("runs", [])):
                done_elsewhere.add("real")
        return gating.Inputs(
            has_session=True,
            quiz_done=bool(session.data.get("quiz")),
            condition_ok=bool((progress.get("condition") or {}).get("ok")),
            handcalc_remaining=kinematics.handcalc_remaining(session) if session.fingerprint else None,
            theory_done=bool(progress.get("theory")),
            simulation_done=simulation.get("state") == "done",
            simulation_collision=None if collision.get("ok", True) else collision.get("message"),
            robot_enabled=self.station.robot_enabled,
            robot_problems=status["problems"] if self.station.robot_enabled else (),
            completed_runs=kinematics.completed_runs(session) if session.fingerprint else 0,
            analysis_done=compare.analysis_done(session) if session.fingerprint else False,
            analysis_overtaken=bool((progress.get("compare") or {}).get("analysis")),
            report_done=bool(progress.get("report")),
            moving=status["moving"],
            maintenance=self.maintenance,
            done_elsewhere=tuple(done_elsewhere),
        )

    def steps(self, status: Optional[Dict[str, object]] = None) -> List[Dict[str, object]]:
        return gating.evaluate(self.gate_inputs(status), self.current_step)

    def last_open_step(self, key: str) -> str:
        """The step itself, or the last one before it that is open under the rules of now."""
        steps = self.steps()
        return next((item for item in reversed(gating.KEYS[:gating.KEYS.index(key) + 1])
                     if gating.unlocked(steps, item)), gating.KEYS[0])

    def require(self, key: str) -> None:
        steps = self.steps()
        if not gating.unlocked(steps, key):
            raise web.HTTPConflict(text=json.dumps({"error": gating.reason(steps, key)}, ensure_ascii=False),
                                   content_type="application/json")

    # --- snapshot ------------------------------------------------------------------------------

    def snapshot(self) -> Dict[str, object]:
        status = self.status()
        inputs = self.gate_inputs(status)
        steps = gating.evaluate(inputs, self.current_step)
        session = self.session
        real_unlocked = gating.unlocked(steps, "real")
        arming = gating.arming_reason(inputs)
        runs = session.real_runs() if session and session.fingerprint else []
        phase = status.get("phase") or "idle"
        if phase == "at_start" and not self.real.get("start_reached"):
            phase = "idle"      # reached for an earlier condition
        condition = kinematics.condition_payload(session)
        hand = kinematics.handcalc_payload(session) if session and session.fingerprint else None
        theory = kinematics.theory_payload(session)
        simulation = kinematics.simulation_payload(session)
        result = compare.payload(session)
        return {
            "revision": next(self._revision),
            "app": {"name": config.APP_NAME, "subtitle": config.APP_SUBTITLE},
            "station": self.station.summary(),
            "status": status,
            "maintenance": self.maintenance,
            "busy": self.busy,
            "session": session.summary() if session else None,
            "resume": {"started_at": self.last_session.data["started_at"]} if self.last_session and not session else None,
            "current_step": self.current_step,
            "steps": steps,
            "prepare": kinematics.prepare_payload(session),
            **kinematics.presets_payload(self.allow_slow),
            "condition": condition,
            "handcalc": hand,
            "theory": theory,
            "simulation": simulation,
            "real": {"available": real_unlocked,
                     "reasons": (arming.split("；") if arming else []) if real_unlocked else [gating.reason(steps, "real")],
                     **self._readiness(status),
                     "armed": status.get("armed"), "phase": phase, "runs": runs,
                     "shell_attached": self.shell_attached},
            "compare": result,
            "report": report.payload(session),
            "report_outline": report.outline(session, condition, hand, theory, simulation, result),
            "messages": list(self.messages),
        }

    # --- lifecycle -----------------------------------------------------------------------------

    async def start(self, app: web.Application) -> None:
        self.loop = asyncio.get_running_loop()
        self.arm_access = asyncio.Lock()
        self.motion.start()
        self._tasks = [asyncio.create_task(loop()) for loop in (self._alert_loop, self._status_loop, self._live_loop)]

    async def stop(self, app: web.Application) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*(self._close(ws) for ws in [self.control_ws, *self.viewers]
                               if ws is not None and not ws.closed))
        self.arm_at_rest = await asyncio.to_thread(self.motion.close)

    def _check_alert(self, stop: Optional[Dict[str, object]]) -> None:
        """Leave a call for the emergency stop to the shell when the page does not show it: it may hang."""
        now = time.monotonic()
        call = next((name for name in ("alert", "estop_first") if stop and stop[name]), None)
        if call is not None:
            self._alert_due_at = now
        over = stop is None or now - self._alert_due_at >= ALERT_SHOWN_WITHIN_S     # a short break is no end
        if (over if call is None else self.window_active and call == self.page_shows):
            self._alert_owed, self._alert_told = None, set()
        elif call is not None:
            if self._alert_owed is None:
                self._alert_owed = now
            if call not in self._alert_told and now - self._alert_owed >= ALERT_SHOWN_WITHIN_S:
                self._alert_told.add(call)
                if self.shell_send is not None:
                    self.shell_send({"type": "alert"})

    def control_page_gone(self) -> None:
        """What it showed is gone with it: the shell takes over unless another page does."""
        self.page_shows, self._alert_owed, self._alert_told = None, None, set()

    async def _alert_loop(self) -> None:
        """Notices a stop that is overdue, with or without a page; on its own, so that no slow page delays it."""
        while True:
            await asyncio.sleep(STATUS_PERIOD_S)
            try:
                self._check_alert(self.raw_status().get("stop"))
            except Exception:
                log.exception("检查停止状态时出错")

    async def _status_loop(self) -> None:
        shown = None
        while True:
            await asyncio.sleep(STATUS_PERIOD_S)
            if self.control_ws is None and not self.viewers:
                continue
            try:
                status = self.status()
                await self.push("status", status)
                # What the real step shows besides the status bar. A job also ends without a run record
                # (disarm, reconnect), and a fault, the e-stop or the pendant can change the rest at any time.
                now = [status[key] for key in ("armed", "problems", "enabled", "auto")]
                if self._drop_settled(status) or now != shown:
                    shown = now
                    await self.push_state()
            except Exception:
                log.exception("更新状态时出错")

    async def _live_loop(self) -> None:
        while True:
            await asyncio.sleep(LIVE_PERIOD_S)
            try:
                live = self.motion.take_live()
            except Exception:
                continue
            q_rows = live.get("q_deg") or []
            if not q_rows:
                continue
            q = np.asarray(q_rows, dtype=float)
            poses = [forward_kinematics(row) for row in q]
            points = np.array([pose.point(kinematics.POINT) for pose in poses])
            times = np.asarray(live.get("t") or [], dtype=float)
            # |v| = |Σ q̇_i e_i × r_i| from the controller's joint rates: differencing the positions over
            # 20004 frame times (6/12 ms controller steps) would turn timing jitter into spikes.
            rates = live.get("qd_deg_s") or []
            speed = [round(float(np.linalg.norm(point_motion(pose, qd, ZERO_RATES, kinematics.POINT).velocity)), 3)
                     for pose, qd in zip(poses, rates)] if len(rates) == len(poses) else [None] * len(poses)
            await self.push("live", {"t": [round(float(t), 4) for t in times], "q_deg": np.round(q, 5).tolist(),
                                     "j4_cad": np.round(frames.base_point_to_cad(points), 5).tolist(),
                                     "speed_mm_s": speed})

    def run_finished_callback(self, session: Session, fingerprint: str) -> Callable[[object], None]:
        """``on_finished`` for Motion.arm: the record goes to the session and condition it was armed for."""
        def finished(record) -> None:     # motion thread
            if self.loop is not None:
                asyncio.run_coroutine_threadsafe(self._finish_run(session, fingerprint, record), self.loop)
        return finished

    async def _finish_run(self, session: Session, fingerprint: str, record) -> None:
        current = session is self.session and fingerprint == session.fingerprint
        reason = words.plain(record.reason)
        if reason != record.reason:
            log.warning("%s：%s", reason, record.reason)
        if record.phase == "start":
            if current:
                self.real["start_reached"] = record.outcome == "completed"
            session.event("start_finished", condition=fingerprint, outcome=record.outcome, reason=record.reason,
                          stop=record.stop)
            self.note("已移到起点" if record.outcome == "completed" else f"移到起点中断：{reason}",
                      "info" if record.outcome == "completed" else "warn")
        else:
            if current:
                self.real["start_reached"] = False
            if record.run_dir is not None:
                summary = await asyncio.to_thread(kinematics.finish_run, session, fingerprint, record)
                level = "info" if summary["outcome"] == "completed" else "warn"
                self.note(f"第 {summary['index']} 次运行" + ("完成" if level == "info" else f"中断：{summary['reason']}"), level)
                if self.current_step == "compare":      # the student went on before the run was in the records
                    await self.follow_runs()
        if record.outcome != "completed":
            await self.push("stopped", {"reason": reason, "phase": record.phase,
                                        "k": (record.stop or {}).get("k"), "time": datetime.now().strftime("%H:%M:%S.%f")[:-3]})
        await self.push_state()


# --- request helpers ---------------------------------------------------------------------------

DESK_KEY = web.AppKey("desk", DeskApp)


def _json_error(status: int, text: str, **extra: object) -> web.Response:
    return web.json_response({"error": text, **extra}, status=status, dumps=lambda d: json.dumps(d, ensure_ascii=False))


def _ok(desk: DeskApp, status: int = 200) -> web.Response:
    return web.json_response(desk.snapshot(), status=status, dumps=lambda d: json.dumps(d, ensure_ascii=False))


def _desk(request: web.Request) -> DeskApp:
    return request.app[DESK_KEY]


@web.middleware
async def guard(request: web.Request, handler):
    """Token on every POST; ValueError and friends become a 400 with the Chinese reason.

    After a POST every WebSocket client gets the new state, not only the caller (its response
    already carries it): viewers, and a page whose state another client changed, stay current.
    """
    desk = _desk(request)
    if request.method == "POST":
        supplied = request.headers.get("X-FR5-Token", "")
        if not hmac.compare_digest(supplied, desk.token):
            return _json_error(403, "这个窗口只能查看，不能操作")
    try:
        response = await handler(request)
    except web.HTTPException:
        raise
    except (ValueError, KeyError, RuntimeError) as error:
        text = words.plain(error)
        if text != str(error):
            log.warning("%s：%s", text, error)
        desk.note(text, "warn")
        response = _json_error(400, text)
    if request.method == "POST":
        await desk.push_state()
    return response


async def _body(request: web.Request) -> Dict[str, object]:
    if not request.can_read_body:
        return {}
    try:
        data = await request.json()
    except json.JSONDecodeError:
        raise ValueError("请求不是合法的 JSON")
    if not isinstance(data, dict):
        raise ValueError("请求应为 JSON 对象")
    return data


def _need_session(desk: DeskApp) -> Session:
    if desk.session is None:
        raise ValueError("请先开始实验")
    if desk.maintenance:
        raise ValueError("维护模式中，不能进行实验")
    return desk.session


def _not_moving(desk: DeskApp) -> None:
    if desk.status()["moving"]:
        raise web.HTTPConflict(text=json.dumps({"error": "运动中不能进行此操作"}, ensure_ascii=False),
                               content_type="application/json")


def _at_real_step(desk: DeskApp) -> None:
    """The arm is connected, enabled and armed on the page of the real step only; leaving it releases the arm."""
    desk.require("real")
    if desk.current_step != "real":
        raise ValueError("请先回到「实机」")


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
    desk = _desk(request)
    if desk.session is None:
        raise web.HTTPNotFound()
    root = desk.session.directory.resolve()
    path = (root / request.match_info["path"]).resolve()
    if root not in path.parents or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


@routes.get("/api/state")
async def get_state(request: web.Request) -> web.Response:
    return _ok(_desk(request))


@routes.get("/api/scene")
async def get_scene(request: web.Request) -> web.Response:
    return web.json_response(kinematics.scene())


@routes.get("/api/layout")
async def get_layout(request: web.Request) -> web.Response:
    """Where the dividers of the page were left; {} for the standard layout, also when the file is no good."""
    try:
        stored = json.loads(_desk(request).layout_path.read_text(encoding="utf-8"))
        return web.json_response(_layout(stored))
    except (OSError, ValueError, TypeError, AttributeError):
        return web.json_response({})


@routes.post("/api/layout")
async def save_layout(request: web.Request) -> web.Response:
    path = _desk(request).layout_path
    layout = _layout(await _body(request))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(layout), encoding="utf-8")
    return web.json_response(layout)


def _layout(sizes: Dict[str, object]) -> Dict[str, float]:
    """Widths of the step rail and the panel in px and the height of the 3D view in %, those that were changed."""
    return {key: float(sizes[key]) for key in ("rail", "panel", "split")
            if sizes.get(key) is not None and np.isfinite(float(sizes[key]))}


@routes.post("/api/session")
async def start_session(request: web.Request) -> web.Response:
    desk = _desk(request)
    _not_moving(desk)
    if desk.maintenance:
        raise ValueError("维护模式中，不能开始实验")
    body = await _body(request)
    students = [str(item).strip() for item in body.get("students", []) if str(item).strip()]
    if not students:
        raise ValueError("请至少填写一个学号")
    group = str(body.get("group", "")).strip() or "-".join(students)    # optional; seeds the hand-calc instant
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    await desk.release_arm()
    desk.session = Session.create(desk.sessions_root, station_id=desk.station.id, station_sha256=desk.station.sha256,
                                  group=group, students=students, experiment="e2", commit=desk.commit)
    desk.current_step = "prepare"
    desk.note("实验开始")
    return _ok(desk)


@routes.post("/api/session/resume")
async def resume_session(request: web.Request) -> web.Response:
    """Go on with the last session after the software ended in the middle of it."""
    desk = _desk(request)
    _not_moving(desk)
    if desk.maintenance:
        raise ValueError("维护模式中，不能开始实验")
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    session = desk.last_session
    if session is None or desk.session is not None:
        raise ValueError("没有可以继续的实验")
    async with desk.busy_with("打开上次的实验"):
        await desk.release_arm()
        try:
            await asyncio.to_thread(kinematics.reopen, session, desk.allow_slow)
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
    return _ok(desk)


@routes.post("/api/step")
async def set_step(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    _not_moving(desk)
    key = str((await _body(request)).get("step", ""))
    if key not in gating.KEYS:
        raise ValueError(f"没有步骤 {key}")
    desk.require(key)
    if key == "compare":
        await desk.refresh_compare()        # takes seconds, in which the page of the real step still works
    if desk.current_step == "real" and key != "real":
        _not_moving(desk)
        await desk.release_arm()
    desk.current_step = key
    session.enter_step(key)
    if key == "compare":
        await desk.follow_runs()            # a run can have ended while the arm was released
    return _ok(desk)


@routes.post("/api/e2/quiz")
async def quiz(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("prepare")
    kinematics.submit_quiz(session, dict((await _body(request)).get("answers") or {}))
    return _ok(desk)


@routes.post("/api/e2/condition")
async def condition(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    _not_moving(desk)
    desk.require("condition")
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，完成后再改工况")
    changed = await asyncio.to_thread(kinematics.set_condition, session, await _body(request), desk.allow_slow)
    if changed:
        await desk.release_arm()
    stored = kinematics.condition_payload(session)
    desk.note(f"已确定工况 {stored['preset']}" if stored["ok"] else f"工况 {stored['preset']} 的参数不能用",
              "info" if stored["ok"] else "warn")
    return _ok(desk)


@routes.post("/api/e2/handcalc")
async def submit_handcalc(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("handcalc")
    values = dict((await _body(request)).get("values") or {})
    await asyncio.to_thread(kinematics.submit_handcalc, session, values)
    return _ok(desk)


@routes.post("/api/e2/theory")
async def theory(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("theory")
    async with desk.busy_with("理论计算"):
        await asyncio.to_thread(kinematics.run_theory, session)
    desk.note("理论计算完成")
    return _ok(desk)


@routes.post("/api/e2/simulation")
async def simulation(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("simulation")
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    fingerprint = session.fingerprint
    session.update_progress(fingerprint=fingerprint, simulation={"state": "running", "progress": None})   # an earlier result is void
    desk.busy = "仿真"

    async def solve() -> None:
        try:
            await asyncio.to_thread(kinematics.run_simulation, session, fingerprint,
                                    lambda data: desk.push_soon("progress", data))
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
    return _ok(desk, status=202)


@routes.post("/api/e2/real/prepare")
async def real_prepare(request: web.Request) -> web.Response:
    desk = _desk(request)
    _need_session(desk)
    async with desk.arm_access:
        _at_real_step(desk)
        result = await asyncio.to_thread(desk.motion.prepare)
        desk.real.update(result)
    desk.session.event("real_prepare", connected=result.get("connected"), reasons=result.get("reasons"))
    return _ok(desk)


@routes.post("/api/e2/real/enable")
async def real_enable(request: web.Request) -> web.Response:
    desk = _desk(request)
    _need_session(desk)
    async with desk.arm_access:
        _at_real_step(desk)
        result = await asyncio.to_thread(desk.motion.enable_auto)
        desk.real.update(result)
    desk.session.event("real_enable", reasons=result.get("reasons"))
    return _ok(desk)


@routes.post("/api/e2/real/arm")
async def real_arm(request: web.Request) -> web.Response:
    desk = _desk(request)
    epoch = desk.motion.arm_epoch    # a disarm or disconnect from here on cancels this arming
    session = _need_session(desk)
    _at_real_step(desk)
    _not_moving(desk)
    phase = str((await _body(request)).get("phase", ""))
    if phase not in ("start", "trajectory"):
        raise ValueError("phase 只能是 start 或 trajectory")
    if not desk.real.get("connected"):
        raise ValueError("机械臂未连接，请先点「连接机械臂」")
    blocked = gating.arming_reason(desk.gate_inputs())
    if blocked:
        raise web.HTTPConflict(text=json.dumps({"error": blocked}, ensure_ascii=False), content_type="application/json")
    fingerprint = session.fingerprint
    item = kinematics.planned(session, fingerprint)
    run_dir = session.next_run_dir(fingerprint) if phase == "trajectory" else session.next_start_dir(fingerprint)
    await asyncio.to_thread(desk.motion.arm, phase, item.trajectory, run_dir,
                            desk.run_finished_callback(session, fingerprint), epoch)
    session.event("armed", phase=phase)
    desk.note("准备" + ("移到起点" if phase == "start" else "执行轨迹"))
    return _ok(desk)


@routes.post("/api/e2/real/disarm")
async def real_disarm(request: web.Request) -> web.Response:
    desk = _desk(request)
    await asyncio.to_thread(desk.motion.disarm)
    if desk.session is not None:
        desk.session.event("disarmed")
    return _ok(desk)


@routes.post("/api/e2/real/confirm-stopped")
async def real_confirm_stopped(request: web.Request) -> web.Response:
    """A teacher at the arm says it stands, when the controller's data cannot show it."""
    desk = _desk(request)
    await asyncio.to_thread(desk.motion.confirm_stopped)
    desk.note("老师确认机械臂已停止", "warn")
    if desk.session is not None:
        desk.session.event("stop_confirmed_by_teacher")
    return _ok(desk)


@routes.post("/api/e2/compare/select")
async def compare_select(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("compare")
    index = int((await _body(request)).get("run") or compare.default_run(session) or 0)
    async with desk.busy_with("生成对照"):
        await asyncio.to_thread(compare.build, session, index)
    return _ok(desk)


@routes.post("/api/e2/compare/analysis")
async def compare_analysis(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("compare")
    compare.set_analysis(session, str((await _body(request)).get("text", "")))
    return _ok(desk)


@routes.get("/api/e2/report/preview")
async def report_preview(request: web.Request) -> web.Response:
    """The report as an export would write it now, for the report step."""
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("report")
    page = await asyncio.to_thread(report.render, session, desk.station)
    return web.Response(text=page, content_type="text/html", headers={"Cache-Control": "no-store"})


@routes.post("/api/e2/report/export")
async def report_export(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    desk.require("report")
    async with desk.busy_with("导出报告"):
        stored = await asyncio.to_thread(report.export, session, desk.station)
    if desk.shell_send is not None:
        desk.shell_send({"type": "print_pdf", "url": stored["files"]["html"], "path": stored["pdf_path"]})
        desk.note("报告已导出")
    else:
        desk.note("报告已导出，没有软件窗口时不生成 PDF", "warn")
    return _ok(desk)


@routes.get("/api/e2/series/{kind}")
async def series(request: web.Request) -> web.Response:
    desk = _desk(request)
    session = _need_session(desk)
    kind = request.match_info["kind"]
    builders = {"condition": kinematics.condition_series, "theory": kinematics.theory_series,
                "simulation": kinematics.simulation_series, "compare": compare.series}
    if kind not in builders:
        raise web.HTTPNotFound()
    data = await asyncio.to_thread(builders[kind], session)
    return web.json_response(data)


# --- maintenance -------------------------------------------------------------------------------

@routes.post("/api/maintenance/enter")
async def maintenance_enter(request: web.Request) -> web.Response:
    desk = _desk(request)
    _not_moving(desk)
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    await desk.release_arm()
    desk.maintenance = True
    if desk.session is not None:
        desk.session.event("maintenance_enter")
    desk.note("进入维护模式", "warn")
    return _ok(desk)


@routes.post("/api/maintenance/exit")
async def maintenance_exit(request: web.Request) -> web.Response:
    desk = _desk(request)
    if not desk.maintenance:
        raise ValueError("不在维护模式")
    _not_moving(desk)
    reloaded = station_module.load(desk.station.path)
    if reloaded.values != desk.station.values or reloaded.problems != desk.station.problems:
        await asyncio.to_thread(desk.motion.close)
        desk.station = reloaded
        desk.motion = desk.motion_factory(reloaded)
        desk.motion.start()
        desk.real = dict(REAL_IDLE)
        if desk.session is not None and desk.session.fingerprint:
            await asyncio.to_thread(kinematics.recheck_condition, desk.session, desk.allow_slow)
    desk.maintenance = False
    desk.current_step = desk.last_open_step(desk.current_step)
    if desk.session is not None:
        desk.session.event("maintenance_exit")
    desk.note("退出维护模式")
    return _ok(desk)


@routes.get("/api/maintenance/station")
async def maintenance_station(request: web.Request) -> web.Response:
    desk = _desk(request)
    return web.json_response(station_module.form(station_module.load(desk.station.path)),
                             dumps=lambda d: json.dumps(d, ensure_ascii=False))


@routes.post("/api/maintenance/station")
async def maintenance_station_save(request: web.Request) -> web.Response:
    desk = _desk(request)
    if not desk.maintenance:
        raise ValueError("请先进入维护模式")
    values = dict((await _body(request)).get("values") or {})
    try:
        saved, backup = station_module.save(values, desk.station.path)
    except ValueError as error:
        return _json_error(400, "参数没有保存", problems=str(error).split("；"))
    desk.note(f"参数已保存{'，旧文件备份为 ' + backup.name if backup else ''}")
    return web.json_response(station_module.form(saved), dumps=lambda d: json.dumps(d, ensure_ascii=False))


@routes.post("/api/maintenance/station/test")
async def maintenance_station_test(request: web.Request) -> web.Response:
    desk = _desk(request)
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
    return web.json_response({"ok": not problems, "lines": lines}, dumps=lambda d: json.dumps(d, ensure_ascii=False))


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
    desk = _desk(request)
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
    return web.json_response({"rows": rows, "checks": checks}, dumps=lambda d: json.dumps(d, ensure_ascii=False))


# --- WebSocket ---------------------------------------------------------------------------------

@routes.get("/ws")
async def websocket(request: web.Request) -> web.WebSocketResponse:
    desk = _desk(request)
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


def create_app(desk: DeskApp) -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=4 * 1024 * 1024)
    app[DESK_KEY] = desk
    app.add_routes(routes)
    app.router.add_static("/static/", config.STATIC_DIR, show_index=False)
    app.on_startup.append(desk.start)
    # on_shutdown, not on_cleanup: aiohttp waits (60 s by default) for open handlers between the two,
    # and an open WebSocket only returns once desk.stop closes it.
    app.on_shutdown.append(desk.stop)
    return app
