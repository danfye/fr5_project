"""State of one running backend: :class:`DeskApp`, and what the routes share.

``DeskApp`` holds the station, the motion layer, the force sensor, the connections and one session of each
experiment, one of which is open; it decides what the page may show and do (step availability comes from :mod:`fr5desk.gating` only) and
pushes the state. The routes are in :mod:`fr5desk.api_statics`, :mod:`fr5desk.api_dynamics` and :mod:`fr5desk.api`.
"""
from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import logging
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from aiohttp import web

from fr5desk import calibration, config, dynamics, gating, kinematics, password, pushing, results, words
from fr5desk.calibration import Attachment, Calibration
from fr5desk.experiments import EXPERIMENTS
from fr5desk.records import Session, last_visit
from fr5desk.sensing import Cancelled, Reading, Sensor
from fr5desk.station import Station
from fr5lab import frames, ft
from fr5lab.experiments.statics import calibration as sensor_limits
from fr5lab.model import forward_kinematics
from fr5lab.rigid_body import point_motion

STATUS_PERIOD_S = 0.1
LIVE_PERIOD_S = 0.04
# The page has this long to say that its call for the emergency stop is on the screen.
ALERT_SHOWN_WITHIN_S = 0.4
# A page that takes no data for this long, once the socket buffers are full, has hung.
SEND_WITHIN_S = 1.0
ZERO_RATES = (0.0,) * 6
# The tables of fr5lab.robot.arm, which needs the vendor SDK; the backend also runs without it.
MODE_NAMES = {0: "自动", 1: "手动"}
REAL_IDLE = {"connected": False, "reasons": [], "needs_enable": None, "needs_auto": None, "start_reached": False}
READING = "读数"
STILL_THERE = f"{calibration.LOADED}；确实没有砝码时请告诉老师"
LEFT_DOWN = "推板还停在沙箱里，请老师在「教师维护」的「传感器标定」里抬出"

log = logging.getLogger(__name__)


def _chrono_available() -> bool:
    try:
        from chrono_env import pychrono_available   # src/sim, on sys.path through fr5desk.kinematics
        return bool(pychrono_available())
    except Exception:       # a broken runtime must not stop the backend
        return False


class DeskApp:
    """Station, motion, sensor, the sessions and the connections."""

    def __init__(self, station: Station, motion_factory: Callable[[Station], object], token: str, *,
                 shell_attached: bool = False, shell_send: Optional[Callable[[Dict[str, object]], None]] = None,
                 sessions_root: Optional[Path] = None):
        self.motion_factory = motion_factory
        self.motion = motion_factory(station)
        self.sessions: Dict[str, Session] = {}
        self.token = token
        self.shell_attached = shell_attached
        self.shell_send = shell_send
        self.sessions_root = sessions_root or config.work_dir() / "sessions"
        self.layout_path = self.sessions_root.parent / "layout.json"
        self.commit = config.software_commit()
        self.opened = "e1"              # the experiment on the page
        self.procedure: Optional[calibration.Procedure] = None      # a teacher is calibrating the sensor
        self.use_station(station)
        self.sensor = Sensor(lambda seconds: self.motion.recent_frames(seconds))
        self._reading: Optional[asyncio.Task] = None
        self.sensor_found: Optional[List[int]] = None   # its settings in the controller, asked for on connecting
        self.steps_at: Dict[str, str] = {}      # the step each experiment is at
        self.students: List[str] = []           # optional; the same in all three
        self.start_over(config.STEPS)
        self.last_visit = last_visit(self.sessions_root)        # offered until something is done
        self.simulation_error = ""      # why the last simulation gave no result, for the teacher
        self.maintenance = False
        self.lift_only = False          # in maintenance mode without the password, to lift the push plate out
        self.control_ws: Optional[web.WebSocketResponse] = None
        self.viewers: set = set()
        self.messages: deque = deque(maxlen=40)
        self.busy: Optional[str] = None
        self._revision = itertools.count(1)     # snapshot order: a page drops a snapshot older than its own
        self.real: Dict[str, object] = dict(REAL_IDLE)
        self.motion_for = ""            # what the motion armed last is for: "start", "trajectory", "push" or "lift"
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.arm_access: Optional[asyncio.Lock] = None          # connecting, enabling and releasing, one at a time
        self.chrono = _chrono_available()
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

    # --- the sessions --------------------------------------------------------------------------

    def start_over(self, experiments: Iterable[str]) -> None:
        """New drafts for these experiments; what was recorded stays on the disk. All of them: another group."""
        experiments = tuple(experiments)
        if set(experiments) == set(config.STEPS):
            self.visit, self.students = f"{datetime.now():%Y%m%d-%H%M%S-%f}", []
        for key in experiments:
            self.sessions[key] = Session.draft(self.sessions_root, station_id=self.station.id, station_sha256=self.station.sha256,
                                               experiment=key, commit=self.commit, visit=self.visit, students=self.students)
            self.steps_at[key] = "prepare"

    @property
    def session(self) -> Session:
        """The one of the experiment on the page."""
        return self.sessions[self.opened]

    @property
    def current_step(self) -> str:
        return self.steps_at[self.opened]

    @current_step.setter
    def current_step(self, key: str) -> None:
        self.steps_at[self.opened] = key

    @property
    def begun(self) -> List[str]:
        """The experiments in which something was done."""
        return [key for key, session in self.sessions.items() if session.begun]

    def take_up(self, session: Session) -> None:
        """Open a session from the disk where it was left."""
        self.visit = session.data.setdefault("visit", self.visit)
        self.students = list(session.data["students"]) or self.students
        self.sessions[session.experiment], self.opened = session, session.experiment
        for other in self.sessions.values():
            if not other.begun:         # what is begun from now on belongs to this visit
                other.data.update(visit=self.visit, students=list(self.students))
        session.event("session_resumed")
        self.current_step = self.last_open_step(session.last_step())
        self.snapshot()                 # the page can show all of it

    def recheck_conditions(self) -> None:
        """Settings or a calibration changed: look again at what was chosen under the old ones."""
        for session in self.sessions.values():
            if session.fingerprint:
                self.experiments[session.experiment].recheck_condition(session)

    # --- settings ------------------------------------------------------------------------------

    def use_station(self, station: Station) -> None:
        self.station = station
        for session in self.sessions.values():
            if not session.begun:           # it will be done under these settings
                session.data.update(station=station.id, station_config_sha256=station.sha256)
        self.use_calibration()

    def use_calibration(self) -> None:
        """Take over the station's settings and the sensor calibrations now in use, one per plate."""
        self.calibrations: Dict[str, Optional[Calibration]] = {}
        self.calibration_errors: Dict[str, str] = {}
        for key, attachment in calibration.ATTACHMENTS.items():
            try:
                self.calibrations[key] = calibration.current(self.calibration_root(attachment))
            except ValueError as error:
                log.warning("%s", error)
                self.calibrations[key], self.calibration_errors[key] = None, str(error)
        self.experiments = {key: kind(self.station, self.calibrations[kind.attachment.key] if kind.attachment else None)
                            for key, kind in EXPERIMENTS.items()}

    def calibration_root(self, attachment: Attachment) -> Path:
        return self.sessions_root.parent / attachment.folder

    @property
    def experiment(self):
        """The one on the page."""
        return self.experiments[self.opened]

    @property
    def attachment(self) -> Attachment:
        """The plate that is on the sensor: the one being calibrated, else the one of the experiment."""
        return self.procedure.attachment if self.procedure is not None else self.experiment.attachment or calibration.HOLES

    @property
    def calibration(self) -> Optional[Calibration]:
        """The one in use for this plate."""
        return self.calibrations[self.attachment.key]

    @property
    def place(self) -> pushing.Place:
        """Where the sand box stands."""
        return pushing.place_of(self.station, self.calibrations[calibration.PUSH.key])

    def plate(self) -> Dict[str, object]:
        """The plate and how it sits on the flange, for the 3D view; the push plate with the box in front of it."""
        plate = {"kind": self.attachment.key, "psi0_deg": self.calibration.frame.psi0_deg if self.calibration else 0.0,
                 "thickness_mm": float(self.station.get("ft_sensor.thickness_mm"))}
        if self.attachment is calibration.PUSH:
            plate["box"] = {"start_mm": list(self.place.start_mm), "push_deg": self.place.push_deg}
        return plate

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
        needs_real = self.current_step in gating.ARM_STEPS or self.procedure is not None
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
                "stop": raw.get("stop"), "sensor": self._sensor_status(raw.get("q_deg")), "low": self.low(raw.get("q_deg")),
                "blocking": [words.plain(item) for item in raw.get("blocking") or []] if reader.get("ok") else None}

    def reads(self) -> bool:
        """Whether readings of the force sensor are taken on the page that is open."""
        if self.procedure is not None:
            return True
        return self.experiment.attachment is not None and self.session.fingerprint is not None \
            and self.current_step in gating.ARM_STEPS and not self.maintenance

    def where(self, q_deg: Optional[Sequence[float]]) -> Dict[str, bool]:
        """``at_pose``: the arm stands where the next reading is taken. Only while :meth:`reads`."""
        if q_deg is None:
            return {"at_pose": False}
        if self.procedure is not None:
            return {"at_pose": calibration.at_pose(q_deg, self.procedure.pose_of(self.procedure.next_key or "P10").q_deg)}
        return self.experiment.where(self.session, q_deg)

    def low(self, q_deg: Optional[Sequence[float]]) -> bool:
        """The push plate is down in the sand box, from where it may only be lifted out."""
        concerned = self.maintenance or self.attachment is calibration.PUSH and self.current_step in gating.ARM_STEPS
        return bool(concerned and q_deg is not None and pushing.low(q_deg, self.place))

    @property
    def _in_sand(self) -> Path:
        return self.sessions_root.parent / "plate_in_sand"

    def plate_in_sand(self, there: bool) -> None:
        """Kept on disk from the beginning of a push until the plate is out again."""
        if there:
            self._in_sand.touch()
        else:
            self._in_sand.unlink(missing_ok=True)

    def plate_left_down(self) -> bool:
        """A push ended in the sand and the arm still stands there, whichever experiment is open now.

        Without the mark the pose alone says nothing: in experiment 2 the arm moves there without plate and box.
        """
        q_deg = self.raw_status().get("q_deg")
        return bool(q_deg is not None and self._in_sand.exists() and pushing.low(q_deg, self.place)
                    and pushing.held_case(q_deg, self.place))

    def _plate_askew(self) -> bool:
        """The same, but the plate was turned since: it cannot be lifted out along itself.

        The mark can be an old one, so this counts only where no motion of experiment 1 or 2 may begin anyway.
        """
        q_deg = self.raw_status().get("q_deg")
        return bool(q_deg is not None and self._in_sand.exists() and pushing.low(q_deg, self.place)
                    and any(not low <= q <= high for q, (low, high) in zip(q_deg, calibration.travel_range_deg())))

    def _sensor_status(self, q_deg: Optional[Sequence[float]]) -> Optional[Dict[str, object]]:
        """What the force sensor shows now; ``load`` is without the plate once an unloaded reading was taken."""
        if not self.reads():
            return None
        live, load, zeroed = self.sensor.live(), None, False
        if live is not None:
            shown = live["raw"]
            if self.procedure is None and self.calibration is not None:
                left = self.experiment.load_now(self.session, live)
                shown, zeroed = (self.calibration.wrench(live["raw"]), False) if left is None else (left, True)
            load = [round(float(value), 3) + 0.0 for value in shown]
        return {"active": live is not None, **self.where(q_deg), "load": load, "zeroed": zeroed, "reading": self.sensor.state}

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
        """Leaving the last step at the arm, the experiment or maintenance: disarm and disconnect.

        ``Motion.disconnect`` ends servo mode, switches to manual and disables the arm when the
        station asks for it (``restore_manual_on_exit``) and closes XMLRPC; 20004 stays open. It
        refuses (MotionError) while the arm is not proven at rest. A connecting or enabling under way
        ends first, so it cannot bring the arm back afterwards.
        """
        async with self.arm_access:
            await asyncio.to_thread(self.motion.disconnect)
            self.real, self.sensor_found = dict(REAL_IDLE), None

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
        while self.experiment.outdated(self.session):
            if self.busy:
                await asyncio.sleep(0.05)
            else:
                async with self.busy_with("生成对照"):
                    await asyncio.to_thread(self.experiment.refresh, self.session)

    async def follow_runs(self) -> None:
        """The comparison is on the page while a run is added to the records."""
        try:
            await self.refresh_compare()
        except (ValueError, OSError) as error:
            log.exception("对照没有更新")
            self.note(words.plain(error), "warn")

    # --- readings of the force sensor ----------------------------------------------------------

    def start_reading(self, key: str, files: Path, store: Callable[[Reading], None]) -> None:
        """Take one reading in the background and give it to ``store``."""
        if self.busy:
            raise ValueError(f"正在{self.busy}，请稍候")
        if not self.reads():
            steps = dict(config.STEPS[self.experiment.key])
            raise ValueError("请先回到" + "或".join(f"「{steps[key]}」" for key in steps if key in gating.ARM_STEPS))
        status = self.status()
        if status["moving"] or status["armed"]:
            raise ValueError("机械臂运行时不能读数")
        if not status["sensor"]["at_pose"]:
            raise ValueError(f"请先把机械臂移到{'测量位形' if self.procedure is not None else self.experiment.goal}")
        self.busy = READING
        self._reading = asyncio.create_task(self._read(key, files, store))

    def may_arm(self, lifting: bool = False) -> None:
        """Refuses while the arm is not connected or the status bar shows a problem."""
        if not self.real.get("connected"):
            raise ValueError("机械臂未连接，请先点「连接机械臂」")
        if not lifting and self.plate_left_down():
            raise ValueError(pushing.IN_BOX if self.maintenance or self.attachment is calibration.PUSH else LEFT_DOWN)
        if not lifting and self._plate_askew():
            raise ValueError(pushing.ASKEW)
        blocked = gating.arming_reason(self.gate_inputs()) if not self.maintenance else "；".join(self.status()["problems"])
        if blocked:
            raise conflict(blocked)

    async def _read(self, key: str, files: Path, store: Callable[[Reading], None]) -> None:
        try:
            reading = await asyncio.to_thread(self.sensor.read, key, lambda q_deg: self.where(q_deg)["at_pose"], files)
            store(reading)          # here, not in the thread: the snapshots read what it changes
        except Cancelled:
            self.note("读数已取消")
        except ValueError as error:
            self.note(str(error), "warn")
            await self.push("toast", {"level": "warn", "text": str(error)})
        except Exception:
            log.exception("读数没有完成")
            self.note("读数没有完成，请重试", "warn")
            await self.push("toast", {"level": "warn", "text": "读数没有完成，请重试"})
        finally:
            self.busy, self._reading = None, None
            await self.push_state()

    async def stop_reading(self) -> None:
        reading = self._reading
        while reading is not None and not reading.done():
            self.sensor.cancel()
            await asyncio.sleep(0.02)

    async def ask_sensor(self) -> None:
        """How the controller has the force sensor set; it has to be as it was when the teacher calibrated it."""
        if self.maintenance or self.experiment.attachment is None:
            return
        try:
            self.sensor_found = await asyncio.to_thread(self.motion.sensor_config)
        except Exception:
            log.exception("读不出传感器的设置")
            self.sensor_found = []

    def sensor_problem(self) -> Optional[str]:
        """Why students may not use the force sensor."""
        if self.calibration_errors.get(self.attachment.key):
            return "传感器的标定文件不能用，请联系教师"
        return calibration.problem(self.calibration, float(self.station.get("ft_sensor.calibration_valid_days")), self.sensor_found,
                                   self.attachment)

    def loaded(self) -> Optional[str]:
        """Why the arm may not move with the plate on: something still hangs on it, or it cannot be told."""
        live = self.sensor.live()
        if self.procedure is not None:
            return self.procedure.still_loaded(live)
        if self.calibration is None:
            return self.attachment.missing
        if live is None:
            return f"{calibration.NO_SENSOR_DATA}，请告诉老师"
        load, limit = self._pull(self.opened, live)
        return None if float(np.linalg.norm(load[:3])) <= limit else STILL_THERE

    def _pull(self, key: str, live: Mapping[str, np.ndarray]) -> Tuple[np.ndarray, float]:
        """What hangs on the plate of an experiment now, in S, and how much of it (N) may be an error."""
        experiment, sensor = self.experiments[key], self.calibrations[self.experiments[key].attachment.key]
        load = experiment.load_now(self.sessions[key], live)
        if load is not None:
            return load, calibration.STILL_LOADED_N
        # No unloaded reading yet: against the teacher's, whose zero may have drifted.
        return sensor.fit.zero_change(live["q_deg"], sensor.wrench(live["raw"]), experiment.gravity), sensor_limits.ZERO_FORCE_N

    def weights_left(self) -> Optional[str]:
        """Why the arm may not move in experiment 2, which needs neither plate nor sensor: weights of experiment 1 hang there.

        They pull downwards; a plate that was taken off pulls less than before, which is as it should be. Without a
        calibration no weights were hung for experiment 1, and none could be told.
        """
        sensor, live = self.calibrations[calibration.HOLES.key], self.sensor.live()
        if sensor is None:
            return None
        if live is None:
            begun = self.experiments["e1"].has_zero(self.sessions["e1"])
            return f"{calibration.NO_SENSOR_DATA}，请告诉老师" if begun else None
        load, limit = self._pull("e1", live)
        down = ft.gravity_in_sensor(live["q_deg"], sensor.frame.psi0_deg, 1.0)
        return STILL_THERE if float(load[:3] @ down) > limit else None

    # --- gating --------------------------------------------------------------------------------

    def gate_inputs(self, status: Optional[Dict[str, object]] = None) -> gating.Inputs:
        status = status or self.status()
        session = self.session
        progress = session.progress() if session.fingerprint else {}
        special = self.experiment.gate(session)
        if self.experiment.attachment is not None:
            special["sensor_problem"] = self.sensor_problem()
        return gating.Inputs(
            experiment=session.experiment,
            quiz_done=bool(session.data.get("quiz")),
            condition_ok=bool((progress.get("condition") or {}).get("ok")),
            theory_done=bool(progress.get("theory")),
            simulation_done=(progress.get("simulation") or {}).get("state") == "done",
            robot_enabled=self.station.robot_enabled,
            robot_problems=status["problems"] if self.station.robot_enabled else (),
            compared=bool(progress.get("compared")),
            report_done=bool(progress.get("report")),
            moving=status["moving"],
            maintenance=self.maintenance,
            **special,
        )

    def steps(self, status: Optional[Dict[str, object]] = None) -> List[Dict[str, object]]:
        return gating.evaluate(self.gate_inputs(status), self.current_step)

    def last_open_step(self, key: str) -> str:
        """The step itself, or the last one before it that is open under the rules of now."""
        steps, keys = self.steps(), config.STEP_KEYS[self.experiment.key]
        return next((item for item in reversed(keys[:keys.index(key) + 1]) if gating.unlocked(steps, item)), keys[0])

    def require(self, key: str) -> None:
        steps = self.steps()
        if not gating.unlocked(steps, key):
            raise conflict(gating.reason(steps, key))

    # --- snapshot ------------------------------------------------------------------------------

    def snapshot(self) -> Dict[str, object]:
        status = self.status()
        inputs = self.gate_inputs(status)
        steps = gating.evaluate(inputs, self.current_step)
        session = self.session
        at_arm = self.current_step if self.current_step in gating.ARM_STEPS else "real"
        real_unlocked = self.maintenance or gating.unlocked(steps, at_arm)
        arming = gating.arming_reason(inputs)
        runs = session.real_runs() if session.fingerprint else []
        phase = status.get("phase") or "idle"
        if phase == "at_start" and not self.real.get("start_reached"):
            phase = "idle"      # reached for an earlier condition
        return {
            "revision": next(self._revision),
            "app": {"name": config.APP_NAME, "subtitle": config.APP_SUBTITLE, "demo": config.demo(),
                    "experiments": [{"key": key, "name": config.EXPERIMENT_NAMES[key], "subject": config.EXPERIMENT_SUBJECTS[key]}
                                    for key in config.STEPS]},
            "station": self.station.summary(),
            "status": status,
            "maintenance": self.maintenance,
            "lift_only": self.lift_only,
            "entry": {"password": password.is_set(password.path_beside(self.station.path)), "lift": self.plate_left_down()},
            "busy": self.busy,
            "session": session.summary() if session.begun else None,
            "begun": self.begun,
            "students": self.students,
            "resume": {"started_at": self.last_visit[-1].data["started_at"],
                       "experiments": sorted(item.experiment for item in self.last_visit)}
            if self.last_visit and not self.begun else None,
            "current_step": self.current_step,
            "steps": steps,
            "experiment": self.opened,
            "plate": self.plate(),
            **self.experiment.page(session),
            "real": {"available": real_unlocked,
                     "reasons": (arming.split("；") if arming else []) if real_unlocked else [gating.reason(steps, at_arm)],
                     **self._readiness(status),
                     "armed": status.get("armed"), "motion": self.motion_for, "phase": phase, "runs": runs,
                     "shell_attached": self.shell_attached},
            "report": results.payload(session),
            "procedure": self.procedure.payload() if self.procedure is not None else None,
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
        await self.stop_reading()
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
                                     "speed_mm_s": speed, "force": self._live_forces(q, live)})

    def _live_forces(self, q_deg: np.ndarray, live: Dict[str, object]) -> Optional[Dict[str, object]]:
        """Resistance over the push distance, while the sand is pushed."""
        raw = live.get("ft_raw") or []
        if self.motion_for != "push" or self.calibration is None or len(raw) != len(q_deg):
            return None
        try:
            return dynamics.live_forces(self.session, self.calibration, q_deg, np.asarray(raw, dtype=float))
        except Exception:       # the curve is a convenience; the arm must not notice
            log.exception("实时的力曲线算不出来")
            return None

    def run_finished_callback(self, session: Optional[Session], fingerprint: Optional[str], motion_for: str) -> Callable[[object], None]:
        """``on_finished`` for Motion.arm: the record goes to the session and condition it was armed for, if any."""
        self.motion_for = motion_for

        def finished(record) -> None:     # motion thread
            if self.loop is not None:
                asyncio.run_coroutine_threadsafe(self._finish_run(session, fingerprint, record, motion_for), self.loop)
        return finished

    async def _finish_run(self, session: Optional[Session], fingerprint: Optional[str], record, motion_for: str) -> None:
        current = session is None or (session is self.session and fingerprint == session.fingerprint)
        experiment = self.experiments[session.experiment] if session is not None else None
        done = record.outcome == "completed"
        reason = words.plain(record.reason)
        if reason != record.reason:
            log.warning("%s：%s", reason, record.reason)
        if record.phase == "start":
            if current:
                self.real["start_reached"] = done
            if session is not None:
                session.event("start_finished", condition=fingerprint, outcome=record.outcome, reason=record.reason,
                              stop=record.stop)
            goal = experiment.goal if experiment is not None else "测量位形"
            self.note(f"已移到{goal}" if done else f"移到{goal}中断：{reason}", "info" if done else "warn")
        else:
            if current:
                self.real["start_reached"] = False
            if motion_for == "lift":
                if session is not None:
                    session.event("lift_finished", condition=fingerprint, outcome=record.outcome, reason=record.reason, stop=record.stop)
                reason = reason.replace("请先移到起点", "请再点一次「抬出推板」")
                self.note("推板已抬出" if done else f"抬出推板中断：{reason}", "info" if done else "warn")
            elif record.run_dir is not None:
                try:
                    told = await asyncio.to_thread(experiment.finish_run, session, fingerprint, record)
                except Exception:
                    log.exception("这次运行没有记下来")
                    told = "这次运行的数据没有保存好，请重新运行一次", "warn"
                self.note(*told)
                if self.current_step == "compare":      # the student went on before the run was in the records
                    await self.follow_runs()
            if done and motion_for in ("push", "lift"):
                self.plate_in_sand(False)
        if not done:
            await self.push("stopped", {"reason": reason, "phase": record.phase,
                                        "k": (record.stop or {}).get("k"), "time": datetime.now().strftime("%H:%M:%S.%f")[:-3]})
        await self.push_state()


# --- request helpers ---------------------------------------------------------------------------

DESK_KEY = web.AppKey("desk", DeskApp)


def conflict(text: str) -> web.HTTPConflict:
    return web.HTTPConflict(text=json.dumps({"error": text}, ensure_ascii=False), content_type="application/json")


def reply(data: object) -> web.Response:
    return web.json_response(data, dumps=lambda d: json.dumps(d, ensure_ascii=False))


def json_error(status: int, text: str, **extra: object) -> web.Response:
    return web.json_response({"error": text, **extra}, status=status, dumps=lambda d: json.dumps(d, ensure_ascii=False))


def ok(desk: DeskApp, status: int = 200) -> web.Response:
    return web.json_response(desk.snapshot(), status=status, dumps=lambda d: json.dumps(d, ensure_ascii=False))


def desk_of(request: web.Request) -> DeskApp:
    return request.app[DESK_KEY]


async def body_of(request: web.Request) -> Dict[str, object]:
    if not request.can_read_body:
        return {}
    try:
        data = await request.json()
    except json.JSONDecodeError:
        raise ValueError("请求不是合法的 JSON")
    if not isinstance(data, dict):
        raise ValueError("请求应为 JSON 对象")
    return data


def need_session(desk: DeskApp) -> Session:
    if desk.maintenance:
        raise ValueError("维护模式中，不能进行实验")
    return desk.session


def working_on(desk: DeskApp, experiment: str, step: Optional[str] = None) -> Session:
    """The session on the page, which has to be of ``experiment`` and, when given, on ``step``."""
    session = need_session(desk)
    if session.experiment != experiment:
        raise ValueError(f"现在打开的是{config.EXPERIMENT_NAMES[session.experiment]}")
    if step is not None:
        desk.require(step)
        if desk.current_step != step:
            raise ValueError("请先回到这一步")
    return session


def teacher(request: web.Request) -> DeskApp:
    """For what only the teacher may do."""
    desk = desk_of(request)
    if not desk.maintenance or desk.lift_only:
        raise ValueError("请先进入教师维护")
    return desk


def not_moving(desk: DeskApp) -> None:
    if desk.status()["moving"]:
        raise conflict("运动中不能进行此操作")


def not_busy(desk: DeskApp) -> None:
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")


def next_path(folder: Path, name: str) -> Path:
    """``<folder>/<number>_<name>``, numbered in the order things were taken."""
    count = sum(1 for _ in folder.glob("[0-9]*")) if folder.is_dir() else 0
    return folder / f"{count + 1:03d}_{name}"


def at_arm_step(desk: DeskApp) -> None:
    """The arm is connected, enabled and armed on the pages that use it only; leaving them releases the arm.

    In maintenance mode the teacher moves it for the calibration of the sensor.
    """
    if desk.maintenance:
        return
    session = need_session(desk)
    at_arm = [(key, title) for key, title in config.STEPS[session.experiment] if key in gating.ARM_STEPS]
    here = desk.current_step in gating.ARM_STEPS
    desk.require(desk.current_step if here else at_arm[0][0])
    if not here:
        raise ValueError("请先回到" + "或".join(f"「{title}」" for _, title in at_arm))
