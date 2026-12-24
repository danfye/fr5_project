"""Real-arm motion of the desktop software: hold-to-run, watchdogs and the controlled stop.

:class:`Motion` owns the only 20004 reader (read-only, opened by :meth:`Motion.start`) and the
XMLRPC connection (opened by :meth:`Motion.prepare`). After :meth:`Motion.arm` a motion thread
waits for a press of the run button that comes after the arming, then

- phase ``start``: sends a non-blocking MoveJ to the trajectory's first point at
  ``move_speed``; a release or any stop condition sends StopMotion and the next press sends
  the same MoveJ again. The phase completes when the arm stands at the point.
- phase ``trajectory``: streams ServoJ every 8 ms. Before each point it checks the continue
  condition (button held, page and shell heartbeats, fresh 20004 frame, no fault, no stop
  request). When the condition fails at point k it sends the stop ramp planned for k, then
  ServoMoveEnd, and StopMotion if that fails or the arm does not report stopped within 0.5 s.

Behaviour: docs/frontend/桌面实验软件界面规格.md §6.2–6.6. Interface: the fr5desk contract §8.

Threads: hold, beats, shell events, status and take_live come from the backend's asyncio
thread; the state they share with the motion thread is guarded by one lock and timed with
``time.perf_counter``, the clock of ``StateFrame.pc_time_s`` and of the ServoJ send times.
``on_finished`` runs on the motion thread. XMLRPC calls are serialised by a second lock; the
API methods that use XMLRPC refuse while a job is armed, so they never wait on a running motion.
"""
from __future__ import annotations

import contextlib
import json
import logging
import math
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from fr5desk import config
from fr5lab.robot import config as robot_config
from fr5lab.trajectory import (
    JointTrajectory,
    StopRamp,
    plan_stop_ramps,
    save_angles,
    validate_pose,
    validate_servo_steps,
)

try:
    from fr5lab.robot import arm as robot_arm
    from fr5lab.robot.state import PAYLOAD_BYTES, StateReader, write_state_csv
except ImportError as exc:  # no vendor SDK: nothing connects, status() says why
    robot_arm = None
    SDK_ERROR: Optional[str] = f"未安装厂商 SDK akai_fr_xmlrpc（{exc}），请运行 scripts/install_robot_sdk.sh"
else:
    SDK_ERROR = None

log = logging.getLogger(__name__)

STATE_CSV = "actual_state_20004.csv"  # fr5lab.experiments.kinematics.measured.STATE_CSV
TRAJECTORY_TXT = "trajectory.txt"
METADATA_TXT = "metadata.txt"
STOP_JSON = "stop.json"

# Frames recorded after the last ServoJ of a completed run; the arm follows it for about 0.2 s.
RECORD_TAIL_S = 0.3
# After ServoMoveEnd (or StopMotion) the arm must report robot_state 1 within this time.
STOPPED_WITHIN_S = 0.5
ENABLE_TIMEOUT_S = 3.0
# A MoveJ counts as arrived only this long after it was sent, so a frame from before it cannot end it.
ARRIVAL_MIN_S = 0.1
POLL_S = 0.01
RATE_WINDOW_S = 1.0
# The reader stays open while the student is on the real-arm step; keep about 10 min of 20004
# at 100 Hz (90 MB) rather than every frame (0.54 GB per hour). A run records seconds.
KEEP_FRAMES = 60_000
# The desk's MoveJ (blendT=0) returns once the controller accepts it; the vendor transport would
# wait 600 s for any Move* reply, during which a release could not reach StopMotion.
MOVEJ_REPLY_TIMEOUT_S = 5.0

RELEASED = "松开运行按钮"
CONTROL_CLOSED = "控制连接断开"
DISARMED = "已取消运行"
DISCONNECTING = "断开实机连接"
CLOSING = "软件退出"
SHELL_EVENTS = {
    "blur": "窗口失去焦点",
    "minimized": "窗口被最小化",
    "hidden": "窗口被隐藏",
    "render-crash": "软件界面出错",
    "eof": "软件窗口异常关闭",
}
# Shell events after which the run cannot go on without arming again; the others act as a release.
ENDING_SHELL_EVENTS = ("render-crash", "eof")


@contextlib.contextmanager
def _blocking_reply_timeout(seconds: float):
    """Shorten the vendor transport's reply timeout for Move* calls (callers hold the RPC lock)."""
    try:
        from akai_fr_xmlrpc import connection
    except ImportError:     # the tests' virtual arm
        yield
        return
    saved = connection.XMLRPC_BLOCKING_TIMEOUT_S
    connection.XMLRPC_BLOCKING_TIMEOUT_S = seconds
    try:
        yield
    finally:
        connection.XMLRPC_BLOCKING_TIMEOUT_S = saved


def emergency_stop(robot_ip: str) -> Tuple[bool, str]:
    """ServoMoveEnd then StopMotion over a new XMLRPC connection: whether the controller took StopMotion, and the log text.

    The shell calls this when the backend process dies, possibly in the middle of a ServoJ stream.
    """
    if robot_arm is None:
        return False, SDK_ERROR or "未安装厂商 SDK"
    try:
        connection = robot_arm.connect(robot_ip)
    except Exception as error:
        return False, f"无法连接控制器发停止指令：{error}"
    results, stopped = [], False
    for label, call in (("ServoMoveEnd", lambda: robot_arm.end_servo(connection)),
                        ("StopMotion", lambda: robot_arm.stop_motion(connection))):
        try:
            code = call()
            results.append(f"{label} 返回 {code}")
            stopped = stopped or (label == "StopMotion" and code == 0)
        except Exception as error:
            results.append(f"{label} 失败：{error}")
    try:
        connection.CloseRPC()
    except Exception:
        pass
    return stopped, "；".join(results)


class MotionError(RuntimeError):
    """A request the motion layer refuses; the message is Chinese and shown to the student."""


@dataclass
class MotionSettings:
    robot_ip: str
    robot_enabled: bool
    global_speed: float = 30.0          # %
    move_speed: float = 20.0            # % MoveJ
    beat_timeout_s: float = 0.2
    shell_timeout_s: float = 0.3
    shell_attached: bool = True         # False when the backend runs headless
    stop_accel_deg_s2: float = 500.0
    stop_ramp_min_s: float = 0.1
    restore_manual_on_exit: bool = True


@dataclass
class RunRecord:
    phase: str                    # "start" | "trajectory"
    outcome: str                  # "completed" | "interrupted" | "failed"
    reason: str                   # 中文
    run_dir: Optional[Path] = None   # trajectory runs: actual_state_20004.csv, trajectory.txt, metadata.txt, stop.json
    stop: Optional[dict] = None      # what stop.json holds
    frames: list = field(default_factory=list)       # StateFrame list (trajectory runs)
    origin: Optional[object] = None                   # StateFrame at the first ServoJ
    send_times: List[float] = field(default_factory=list)
    started_at: str = ""
    servo_stalls: List[Tuple[int, float]] = field(default_factory=list)


@dataclass
class _Job:
    phase: str
    trajectory: JointTrajectory
    run_dir: Optional[Path]
    on_finished: Callable[[RunRecord], None]
    ramps: List[StopRamp]
    presses_seen: int
    moved: bool = False
    thread: Optional[threading.Thread] = None


def _now() -> float:
    return time.perf_counter()


def _wall(stamp: Optional[datetime] = None) -> str:
    return (stamp or datetime.now()).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def _ms(seconds: Optional[float]) -> Optional[float]:
    return None if seconds is None else round(seconds * 1000.0, 1)


def _age_text(seconds: float) -> str:
    return "从未收到" if math.isinf(seconds) else f"{seconds * 1000:.0f} ms 未收到"


def _faults(pkg) -> List[str]:
    """Controller conditions that are faults: fault code, emergency stop, collision, safety stop."""
    faults = []
    if pkg.main_code or pkg.sub_code:
        faults.append(f"故障代码 {pkg.main_code}-{pkg.sub_code}")
    if pkg.EmergencyStop:
        faults.append(config.ESTOP_PRESSED)
    if pkg.collisionState:
        faults.append("碰撞检测被触发")
    if pkg.safety_stop0_state or pkg.safety_stop1_state:
        faults.append(f"安全停止有效({pkg.safety_stop0_state},{pkg.safety_stop1_state})")
    return faults


def _motion_faults(pkg) -> List[str]:
    """Faults plus a lost enable or auto mode: the controller has stopped following commands."""
    faults = _faults(pkg)
    if pkg.rbtEnableState == 0:
        faults.append(robot_arm.NOT_ENABLED)
    if pkg.robot_mode != 0:
        faults.append(robot_arm.NOT_AUTO)
    return faults


class Motion:
    """The real arm for one desk backend; see the module docstring."""

    def __init__(self, settings: MotionSettings, *, reader_factory: Optional[Callable[[str], object]] = None,
                 connect: Optional[Callable[[str], object]] = None):
        self.settings = settings
        self._reader_factory = reader_factory or (lambda ip: StateReader(ip, keep_frames=KEEP_FRAMES))
        self._connect = connect or (lambda ip: robot_arm.connect(ip))
        self._lock = threading.Condition()  # guards the fields below; notified on press, release, abort
        self._rpc = threading.Lock()        # one XMLRPC call at a time
        self._opening = threading.Lock()    # one reader being opened at a time
        self._reader = None
        self._reader_problem: Optional[str] = None
        self._arm = None
        self._configured = False
        self._job: Optional[_Job] = None
        self._phase = "idle"
        self._moving = False
        self._held = False
        self._presses = 0
        self._released_at: Optional[float] = None
        self._release_reason = RELEASED
        self._page_beat = -math.inf
        self._shell_beat = -math.inf
        self._abort_reason: Optional[str] = None
        self._arm_epoch = 0                 # +1 on every disarm-like request, so one during arm() cancels it
        self._closed = False
        self._live_next: Optional[int] = None
        self._live_end: Optional[int] = None
        self._live_t0 = None

    # Connection ---------------------------------------------------------------------

    def start(self) -> None:
        """Open the read-only 20004 stream in the background; problems show in status()."""
        problem = self._unavailable()
        if problem:
            with self._lock:
                self._reader_problem = problem
            return
        threading.Thread(target=self._ensure_reader, name="fr5desk-20004-open", daemon=True).start()

    def _unavailable(self) -> Optional[str]:
        if not self.settings.robot_enabled:
            return "这台电脑没有连接机械臂"
        return SDK_ERROR

    def _ensure_reader(self) -> Optional[str]:
        """Open a reader unless a healthy one runs; returns the problem, None when it runs."""
        with self._opening:
            with self._lock:
                current = self._reader
            if current is not None and current.error is None:
                return None
            try:
                reader = self._reader_factory(self.settings.robot_ip)
                reader.start()
            except Exception as exc:
                problem = f"20004 连接失败：{type(exc).__name__}: {exc}"
                with self._lock:
                    self._reader_problem = problem
                return problem
            with self._lock:
                closed = self._closed
                if not closed:
                    self._reader, self._reader_problem = reader, None
            if closed:      # close() ran while the reader opened: 20004 takes one client only
                reader.stop()
                return "软件正在退出"
            if current is not None:
                current.stop()
            return None

    def prepare(self) -> dict:
        """Connect XMLRPC (and reopen a dead 20004 reader); report what still blocks motion."""
        self._require_no_job("连接机械臂")
        problem = self._unavailable() or self._ensure_reader()
        if problem:
            return self._readiness_failed(problem)
        with self._lock:
            arm = self._arm
        if arm is None:
            try:
                arm = self._connect(self.settings.robot_ip)
            except Exception as exc:
                return self._readiness_failed(f"连接机械臂失败：{type(exc).__name__}: {exc}")
            with self._lock:
                self._arm, self._configured = arm, False
        return self._readiness()

    def enable_auto(self) -> dict:
        """Enable the arm and switch to auto mode where needed, waiting for 20004 to show it."""
        self._require_no_job("使能")
        arm, reader = self._require_connection()
        frame = self._fresh_frame()
        with self._rpc:
            if frame.pkg.rbtEnableState == 0:
                self._rpc_check(lambda: arm.RobotEnable(1), "RobotEnable(1)")
                if not robot_arm.wait_enable_state(reader, 1, ENABLE_TIMEOUT_S):
                    raise MotionError(f"使能后 {ENABLE_TIMEOUT_S:g} s 内控制器仍显示未使能")
            if frame.pkg.robot_mode != 0:
                self._rpc_check(lambda: arm.Mode(0), "Mode(0) 切自动模式")
                if not self._wait_for(lambda pkg: pkg.robot_mode == 0, ENABLE_TIMEOUT_S):
                    raise MotionError(f"切自动模式后 {ENABLE_TIMEOUT_S:g} s 内控制器仍显示手动模式")
        return self._readiness()

    @property
    def arm_epoch(self) -> int:
        """Bumped by everything that cancels an arming in flight."""
        with self._lock:
            return self._arm_epoch

    def disconnect(self, reason: str = DISCONNECTING) -> None:
        """Stop any job, end servo, restore manual mode and disable if configured, close XMLRPC."""
        with self._lock:
            self._arm_epoch += 1     # an arming in flight must not outlive the connection
        self._abort_and_join(reason)
        with self._lock:
            arm, self._arm, self._configured = self._arm, None, False
        if arm is None:
            return
        with self._rpc:
            self._attempt("ServoMoveEnd", lambda: robot_arm.end_servo(arm))
            if self.settings.restore_manual_on_exit:
                self._attempt("Mode(1) 切手动模式", lambda: arm.Mode(1))
                self._attempt("RobotEnable(0) 去使能", lambda: arm.RobotEnable(0))
            self._attempt("关闭 XMLRPC 连接", arm.CloseRPC)

    def close(self) -> None:
        """Controlled stop if moving, then disconnect and stop the 20004 reader."""
        with self._lock:
            self._closed = True
        self.disconnect(CLOSING)        # also cancels an arming in flight
        with self._lock:
            reader, self._reader = self._reader, None
        if reader is not None:
            reader.stop()

    # Status -------------------------------------------------------------------------

    def status(self) -> dict:
        """Raw state for the status bar and the gating; never raises, never calls XMLRPC."""
        now = _now()
        with self._lock:
            reader, problem = self._reader, self._reader_problem
            job = self._job
            result = {
                "robot_enabled": self.settings.robot_enabled,
                "connected": self._arm is not None,
                "phase": self._phase,
                "armed": job.phase if job is not None else None,
                "moving": self._moving,
            }
        frame = reader.latest() if reader is not None else None
        result["reader"] = self._reader_status(reader, frame, problem, now)
        pkg = frame.pkg if frame is not None else None
        result.update({
            "mode": int(pkg.robot_mode) if pkg is not None else None,
            "enabled": bool(pkg.rbtEnableState) if pkg is not None else None,
            "robot_state": int(pkg.robot_state) if pkg is not None else None,
            "fault_code": [int(pkg.main_code), int(pkg.sub_code)] if pkg is not None else None,
            "faults": _faults(pkg) if pkg is not None else [],
            "blocking": self._blocking_without_enable(frame) if frame is not None else [],
            "estop": bool(pkg.EmergencyStop) if pkg is not None else None,
            "q_deg": frame.value("jt_cur_pos") if frame is not None else None,
        })
        return result

    @staticmethod
    def _reader_status(reader, frame, problem: Optional[str], now: float) -> dict:
        if reader is None:
            return {"ok": False, "age_ms": None, "rate_hz": None, "error": problem, "layout_mismatch": False}
        foreign = reader.counters()["foreign_lengths"]
        mismatch = bool(foreign) and frame is None
        error = reader.error
        if mismatch:
            error = (f"控制器 20004 帧长与 SDK 结构体不符：SDK 数据段 {PAYLOAD_BYTES} 字节，收到 {foreign}；"
                     "请用 scripts/install_robot_sdk.sh 安装仓库内的 SDK")
        age = now - frame.pc_time_s if frame is not None else None
        recent = [item.pc_time_s for item in reader.recent(200) if now - item.pc_time_s <= RATE_WINDOW_S]
        rate = (len(recent) - 1) / (recent[-1] - recent[0]) if len(recent) > 1 and recent[-1] > recent[0] else 0.0
        return {
            "ok": frame is not None and error is None and age <= robot_arm.FRESH_FRAME_S,
            "age_ms": _ms(age),
            "rate_hz": round(rate, 1),
            "error": error,
            "layout_mismatch": mismatch,
        }

    def take_live(self) -> dict:
        """20004 samples of the current or last motion not taken yet: t (s, controller clock), q, q̇."""
        empty = {"t": [], "q_deg": [], "qd_deg_s": []}
        with self._lock:
            reader, start, end = self._reader, self._live_next, self._live_end
        if reader is None or start is None:
            return empty
        try:
            frames = reader.frames(start, end)
        except IndexError:  # not taken for ~10 min: the samples are gone and no longer live
            with self._lock:
                if self._live_next == start:
                    self._live_next = None
            return empty
        if not frames:
            return empty
        with self._lock:
            if self._live_next != start:
                return empty
            self._live_next = start + len(frames)
            if self._live_t0 is None:
                self._live_t0 = frames[0].controller_time
            t0 = self._live_t0
        return {
            "t": [round((frame.controller_time - t0).total_seconds(), 3) for frame in frames],
            "q_deg": [frame.value("jt_cur_pos") for frame in frames],
            "qd_deg_s": [frame.value("actual_qd") for frame in frames],
        }

    # Arming and the run button ------------------------------------------------------

    def arm(self, phase: str, trajectory: JointTrajectory, run_dir: Optional[Path],
            on_finished: Callable[[RunRecord], None], epoch: Optional[int] = None) -> None:
        """Check everything, plan the stop ramps and wait (on the motion thread) for a new press.

        ``on_finished(RunRecord)`` is called on the motion thread once the job has moved the arm
        (or found it at the start already); a job disarmed before that ends without it.
        ``epoch`` is :attr:`arm_epoch` read when the request arrived: a disarm, disconnect or
        reconnect after that cancels this arming.
        """
        if phase not in ("start", "trajectory"):
            raise MotionError(f"未知的运动阶段 {phase}")
        if epoch is None:
            epoch = self.arm_epoch
        self._replace_waiting_job()
        arm, _ = self._require_connection()
        frame = self._fresh_frame()
        reasons = robot_arm.blocking_reasons(frame)
        if reasons:
            raise MotionError("；".join(reasons))
        with self._lock:
            shell_age = _now() - self._shell_beat
        if self.settings.shell_attached and shell_age > self.settings.shell_timeout_s:
            raise MotionError(f"软件窗口没有响应（{_age_text(shell_age)}），不能运行")
        ramps: List[StopRamp] = []
        try:
            validate_pose("轨迹起点", trajectory.q_deg[0])
            if phase == "trajectory":
                if run_dir is None:
                    raise MotionError("轨迹运行需要输出目录")
                robot_arm.check_start_pose(frame, trajectory.q_deg[0])
                validate_servo_steps(trajectory.q_deg, robot_config.MAX_SERVO_RATE_DEG_S,
                                     robot_config.MAX_SERVO_ACCEL_DEG_S2, trajectory.sample_period)
                ramps = plan_stop_ramps(trajectory, self.settings.stop_accel_deg_s2, self.settings.stop_ramp_min_s,
                                        robot_config.MAX_SERVO_RATE_DEG_S, robot_config.MAX_SERVO_ACCEL_DEG_S2)
        except ValueError as exc:
            raise MotionError(f"轨迹检查没有通过：{exc}") from exc
        except RuntimeError as exc:  # check_start_pose
            raise MotionError(str(exc)) from exc
        self._configure(arm)
        with self._lock:
            if self._closed:
                raise MotionError("软件正在退出")
            if self._arm_epoch != epoch:
                raise MotionError(f"操作已取消（{self._abort_reason or DISARMED}），请重新选择")
            if self._job is not None:
                raise MotionError("已经选择了要执行的动作")
            job = _Job(phase, trajectory, Path(run_dir) if run_dir is not None else None, on_finished, ramps,
                       presses_seen=self._presses)
            job.thread = threading.Thread(target=self._run_job, args=(job,), name=f"fr5desk-motion-{phase}",
                                          daemon=True)
            self._job, self._abort_reason = job, None
        job.thread.start()

    def disarm(self) -> None:
        """End the armed job (or the arming in progress); a motion gets the controlled stop. Does not wait."""
        with self._lock:
            self._arm_epoch += 1
            if self._job is not None:
                self._abort_reason = self._abort_reason or DISARMED
                self._lock.notify_all()

    def hold(self, down: bool) -> None:
        now = _now()
        with self._lock:
            if down:
                if not self._held:
                    self._held, self._presses = True, self._presses + 1
                self._page_beat = now
            elif self._held:
                self._held, self._released_at, self._release_reason = False, now, RELEASED
            self._lock.notify_all()

    def page_beat(self) -> None:
        with self._lock:
            self._page_beat = _now()

    def shell_beat(self) -> None:
        with self._lock:
            self._shell_beat = _now()

    def shell_event(self, name: str) -> None:
        """Window focus lost, minimised or hidden act as a release; a render crash or EOF also ends the job."""
        reason = SHELL_EVENTS.get(name, f"窗口事件 {name}")
        now = _now()
        with self._lock:
            if self._held:
                self._held, self._released_at, self._release_reason = False, now, reason
            if name in ENDING_SHELL_EVENTS:
                self._arm_epoch += 1
                self._abort_reason = self._abort_reason or reason
            self._lock.notify_all()

    def control_closed(self) -> None:
        """The control WebSocket closed: stop, and require arming again after a reconnect."""
        now = _now()
        with self._lock:
            if self._held:
                self._held, self._released_at, self._release_reason = False, now, CONTROL_CLOSED
            self._arm_epoch += 1
            self._abort_reason = self._abort_reason or CONTROL_CLOSED
            self._lock.notify_all()

    # Guards and helpers -------------------------------------------------------------

    def _require_no_job(self, action: str) -> None:
        with self._lock:
            if self._closed:
                raise MotionError("软件正在退出")
            if self._job is not None:
                raise MotionError(f"已选择动作或正在运动，不能{action}；请先点「取消」")

    def _require_connection(self):
        problem = self._unavailable()
        if problem:
            raise MotionError(problem)
        with self._lock:
            arm, reader = self._arm, self._reader
        if arm is None or reader is None:
            raise MotionError("机械臂未连接，请先点「连接机械臂」")
        return arm, reader

    def _fresh_frame(self):
        with self._lock:
            reader = self._reader
        if reader is None:
            raise MotionError("没有实时数据，请检查控制器是否开机")
        try:
            return robot_arm.latest_frame(reader)
        except Exception as exc:
            raise MotionError(f"实时数据不可用：{exc}") from exc

    def _blocking_without_enable(self, frame) -> List[str]:
        return [reason for reason in robot_arm.blocking_reasons(frame)
                if reason not in (robot_arm.NOT_ENABLED, robot_arm.NOT_AUTO)]

    def _readiness(self) -> dict:
        try:
            frame = self._fresh_frame()
        except MotionError as exc:
            return self._readiness_failed(str(exc))
        reasons = robot_arm.blocking_reasons(frame)
        return {
            "connected": True,
            "reasons": self._blocking_without_enable(frame),
            "needs_enable": robot_arm.NOT_ENABLED in reasons,
            "needs_auto": robot_arm.NOT_AUTO in reasons,
        }

    def _readiness_failed(self, problem: str) -> dict:
        with self._lock:
            connected = self._arm is not None
        return {"connected": connected, "reasons": [problem], "needs_enable": False, "needs_auto": False}

    def _rpc_check(self, call: Callable[[], object], label: str) -> None:
        try:
            robot_arm.check(call(), label)
        except Exception as exc:
            raise MotionError(str(exc) if isinstance(exc, RuntimeError) else f"{label} 失败：{exc}") from exc

    @staticmethod
    def _attempt(label: str, call: Callable[[], object]):
        """Run one cleanup call; log and return the error text instead of raising."""
        try:
            return call()
        except Exception as exc:
            message = f"{label} 失败：{type(exc).__name__}: {exc}"
            log.warning(message)
            return message

    def _configure(self, arm) -> None:
        """Tool 1 and the global speed, once per XMLRPC connection (both need auto mode)."""
        with self._lock:
            if self._configured:
                return
        with self._rpc:
            try:
                robot_arm.configure_tool(arm)
            except RuntimeError as exc:
                raise MotionError(str(exc)) from exc
            self._rpc_check(lambda: arm.SetSpeed(self.settings.global_speed), f"SetSpeed({self.settings.global_speed})")
        with self._lock:
            self._configured = True

    def _wait_for(self, predicate: Callable[[object], bool], timeout_s: float) -> bool:
        deadline = _now() + timeout_s
        while _now() < deadline:
            with self._lock:
                reader = self._reader
            frame = reader.latest() if reader is not None else None
            if frame is not None and predicate(frame.pkg):
                return True
            time.sleep(POLL_S)
        return False

    def _wait_stopped(self, timeout_s: float) -> Optional[float]:
        """Seconds until a fresh frame shows robot_state 1, None if none does within ``timeout_s``."""
        started = _now()
        while True:
            now = _now()
            with self._lock:
                reader = self._reader
            frame = reader.latest() if reader is not None else None
            if frame is not None and now - frame.pc_time_s <= robot_arm.FRESH_FRAME_S and frame.pkg.robot_state == 1:
                return now - started
            if now - started >= timeout_s:
                return None
            time.sleep(POLL_S)

    def _replace_waiting_job(self) -> None:
        """Arming again ends a job that waits for a press; a job that is moving the arm refuses."""
        with self._lock:
            job = self._job
            if job is None:
                return
            if self._moving:
                raise MotionError("机械臂正在运动")
        self._abort_and_join(DISARMED)
        with self._lock:
            if self._job is not None:
                raise MotionError("上一次运动尚未结束，请稍后再试")

    def _abort_and_join(self, reason: str, timeout_s: float = 5.0) -> None:
        with self._lock:
            job = self._job
            if job is None:
                return
            self._abort_reason = self._abort_reason or reason
            self._lock.notify_all()
        if job.thread is not None and job.thread is not threading.current_thread():
            job.thread.join(timeout_s)

    def _stop_reason(self) -> Tuple[Optional[str], Optional[float]]:
        """Why the motion must stop now (None to continue), and the release time if a release caused it."""
        now = _now()
        settings = self.settings
        with self._lock:
            if self._abort_reason:
                return self._abort_reason, None
            if not self._held:
                return self._release_reason, self._released_at
            page_age, shell_age, reader = now - self._page_beat, now - self._shell_beat, self._reader
        if page_age > settings.beat_timeout_s:
            return f"软件界面没有响应（{_age_text(page_age)}）", None
        if settings.shell_attached and shell_age > settings.shell_timeout_s:
            return f"软件窗口没有响应（{_age_text(shell_age)}）", None
        if reader is None or reader.error:
            return f"实时数据中断：{reader.error if reader is not None else '未连接'}", None
        frame = reader.latest()
        age = now - frame.pc_time_s if frame is not None else math.inf
        if age > robot_arm.FRESH_FRAME_S:
            return f"实时数据中断（{_age_text(age)}）", None
        faults = _motion_faults(frame.pkg)
        if faults:
            return "控制器报告：" + "；".join(faults), None
        return None, None

    def _wait_for_press(self, job: _Job) -> bool:
        """Block until a press newer than the last one the job used; False once the job is aborted."""
        with self._lock:
            while True:
                if self._abort_reason:
                    return False
                if self._held and self._presses > job.presses_seen:
                    job.presses_seen = self._presses
                    return True
                self._lock.wait(0.05)

    def _set_motion(self, phase: str, moving: bool) -> None:
        with self._lock:
            self._phase, self._moving = phase, moving

    def _begin_live(self) -> int:
        with self._lock:
            mark = self._reader.mark()
            self._live_next, self._live_end, self._live_t0 = mark, None, None
        return mark

    # The motion thread --------------------------------------------------------------

    def _run_job(self, job: _Job) -> None:
        record: Optional[RunRecord] = None
        try:
            record = self._run_start(job) if job.phase == "start" else self._run_trajectory(job)
        except Exception as exc:  # the thread must not die silently with the arm possibly moving
            log.exception("运动线程异常")
            if job.moved:
                with self._rpc:
                    self._attempt("StopMotion", lambda: robot_arm.stop_motion(self._arm))
                record = RunRecord(job.phase, "failed", f"运动线程异常：{type(exc).__name__}: {exc}", job.run_dir)
        finally:
            with self._lock:
                if self._job is job:
                    self._job = None
                self._moving = False
                if self._phase != "at_start":
                    self._phase = "idle"
                if self._live_next is not None and self._live_end is None and self._reader is not None:
                    self._live_end = self._reader.mark()
        if record is not None:
            try:
                job.on_finished(record)
            except Exception:
                log.exception("on_finished 回调失败")

    def _run_start(self, job: _Job) -> Optional[RunRecord]:
        """MoveJ to the first point while held; StopMotion on release, the same MoveJ on the next press."""
        target = [float(value) for value in job.trajectory.q_deg[0]]
        started_at, last_stop = _wall(), None
        while True:
            if not self._wait_for_press(job):
                if not job.moved:
                    return None
                with self._lock:
                    reason = self._abort_reason
                return self._finish_start(job, "interrupted", reason, last_stop, started_at)
            reason, _ = self._stop_reason()
            if reason is not None:
                log.warning("按下运行按钮但不能运动：%s", reason)
                continue
            if self._arrived(target, None):
                self._set_motion("at_start", False)
                return self._finish_start(job, "completed", "机械臂已在轨迹起点", None, started_at)
            with self._rpc:
                reason, _ = self._stop_reason()     # released while waiting for the lock
                if reason is None:
                    with _blocking_reply_timeout(MOVEJ_REPLY_TIMEOUT_S):
                        code = self._attempt("MoveJ 到轨迹起点", lambda: self._arm.MoveJ(
                            target, robot_config.TOOL_ID, robot_config.USER_ID, vel=self.settings.move_speed,
                            blendT=0.0))
            if reason is not None:
                continue
            if code != 0:
                if isinstance(code, str):   # no reply: the controller may have accepted the move
                    with self._rpc:
                        self._attempt("StopMotion", self._arm.StopMotion)
                reason = code if isinstance(code, str) else f"MoveJ 到轨迹起点失败，错误码 {code}"
                return RunRecord("start", "failed", reason, job.run_dir, started_at=started_at)
            sent_at = _now()
            if not job.moved:
                self._begin_live()  # one live stream per job, across releases and presses
            job.moved = True
            self._set_motion("moving_to_start", True)
            while True:
                reason, released_at = self._stop_reason()
                if reason is not None:
                    last_stop = self._stop_move(reason, released_at)
                    self._set_motion("idle", False)
                    break
                if self._arrived(target, sent_at):
                    self._set_motion("at_start", False)
                    return self._finish_start(job, "completed", "已到达轨迹起点", None, started_at)
                time.sleep(POLL_S)

    def _arrived(self, target: List[float], sent_at: Optional[float]) -> bool:
        """At the target, stopped and ready, by a fresh frame newer than ``sent_at``."""
        now = _now()
        if sent_at is not None and now - sent_at < ARRIVAL_MIN_S:
            return False
        frame = self._reader.latest()
        if frame is None or now - frame.pc_time_s > robot_arm.FRESH_FRAME_S or robot_arm.blocking_reasons(frame):
            return False
        try:
            robot_arm.check_start_pose(frame, target)
        except RuntimeError:
            return False
        return True

    def _stop_move(self, reason: str, released_at: Optional[float]) -> dict:
        detected, wall = _now(), _wall()
        with self._rpc:
            result = self._attempt("StopMotion", lambda: robot_arm.stop_motion(self._arm))
        sent = _now()
        stopped = self._wait_stopped(STOPPED_WITHIN_S)
        frame = self._reader.latest()
        log.info("MoveJ 阶段停止：%s", reason)
        return {
            "reason": reason,
            "phase": "start",
            "k": None,
            "time": wall,
            "stop_motion_used": True,
            "stop_motion_result": result,
            "release_to_stop_ms": _ms(sent - released_at) if released_at is not None else None,
            "detect_to_stop_ms": _ms(sent - detected),
            "robot_stopped_s": None if stopped is None else round(stopped, 3),
            "final_q_deg": frame.value("jt_cur_pos") if frame is not None else None,
        }

    def _finish_start(self, job: _Job, outcome: str, reason: str, stop: Optional[dict], started_at: str) -> RunRecord:
        if stop is not None and job.run_dir is not None:
            job.run_dir.mkdir(parents=True, exist_ok=True)
            (job.run_dir / STOP_JSON).write_text(json.dumps(stop, ensure_ascii=False, indent=2), encoding="utf-8")
        return RunRecord("start", outcome, reason, job.run_dir, stop, started_at=started_at)

    def _run_trajectory(self, job: _Job) -> Optional[RunRecord]:
        """ServoJ with the continue condition before every point; the stop ramp when it fails."""
        if not self._wait_for_press(job):
            return None
        arm, reader = self._arm, self._reader
        q_deg = job.trajectory.q_deg
        started_at = _wall()
        record_start = self._begin_live()
        send_times: List[float] = []
        stalls: List[Tuple[int, float]] = []
        origin: list = []
        stopped: Dict[str, object] = {}
        k: Optional[int] = None
        ramp: Optional[StopRamp] = None
        ramp_first = None
        outcome, reason = "completed", "轨迹执行完成"
        servo_started = force_stop = False
        ramp_error: Optional[str] = None
        end: Dict[str, object] = {}

        def should_continue(index: int) -> bool:
            cause, released_at = self._stop_reason()
            if cause is None:
                return True
            stopped.update(reason=cause, released_at=released_at, detected=_now(), wall=_wall())
            return False

        with self._rpc:
            try:
                frame = robot_arm.latest_frame(reader)
                reasons = robot_arm.blocking_reasons(frame)
                if reasons:
                    raise MotionError("实机预检失败（轨迹开始前）：" + "；".join(reasons))
                robot_arm.check_start_pose(frame, q_deg[0])
                job.moved = servo_started = True  # set first: a start call that raises may still open the session
                self._set_motion("running", True)
                robot_arm.start_servo(arm)
                k = robot_arm.send_servo_trajectory(arm, q_deg, send_times, before_first=lambda: origin.append(
                    reader.latest()), stalls=stalls, should_continue=should_continue)
                if k is not None:
                    self._set_motion("stopping", True)
                    outcome, reason = "interrupted", str(stopped["reason"])
                    ramp, ramp_first = job.ramps[k], len(send_times)
                    robot_arm.send_servo_trajectory(arm, ramp.q_deg, send_times, first_id=k)
            except Exception as exc:
                error = str(exc) if isinstance(exc, RuntimeError) else f"{type(exc).__name__}: {exc}"
                force_stop = True  # a refused ServoJ or a failed ramp leaves the stop to the controller
                if ramp is None:
                    outcome, reason = "failed", error
                else:
                    ramp_error = error
                log.warning("轨迹运行出错：%s", error)
            finally:
                if servo_started:
                    self._set_motion("stopping", True)
                    end = self._end_servo(arm, force_stop)
        if outcome == "completed":
            time.sleep(RECORD_TAIL_S)
        frames = reader.frames(record_start)
        stop = None
        if outcome != "completed":
            stop = self._trajectory_stop(job, outcome, reason, k, len(send_times), ramp, ramp_first, send_times,
                                         stopped, end)
            stop["ramp_error"] = ramp_error
        record = RunRecord("trajectory", outcome, reason, job.run_dir, stop, frames,
                           origin[0] if origin else None, send_times, started_at, stalls)
        try:
            self._write_run_files(job, record)
        except OSError as exc:
            log.exception("保存运行数据失败")
            record.reason += f"（保存运行数据失败：{exc}）"
        return record

    def _end_servo(self, arm, force_stop: bool) -> Dict[str, object]:
        """ServoMoveEnd (retried once, like the CLI); StopMotion if it fails or the arm does not stop in time."""
        result: Dict[str, object] = {"stop_motion_used": False}
        ended_at = _now()
        code = self._attempt("ServoMoveEnd", lambda: robot_arm.end_servo(arm))
        if code != 0:
            # An interrupted XMLRPC request leaves the connection unusable for exactly one more call.
            code = self._attempt("ServoMoveEnd 重试", lambda: robot_arm.end_servo(arm))
        result["servo_move_end"] = code
        stopped = None
        if code == 0 and not force_stop:
            stopped = self._wait_stopped(STOPPED_WITHIN_S)
        if stopped is None:
            result["stop_motion_used"] = True
            result["stop_motion_result"] = self._attempt("StopMotion", lambda: robot_arm.stop_motion(arm))
            stopped_after = self._wait_stopped(STOPPED_WITHIN_S)
            stopped = None if stopped_after is None else _now() - ended_at
        result["robot_stopped_s"] = None if stopped is None else round(stopped, 3)
        return result

    def _trajectory_stop(self, job: _Job, outcome: str, reason: str, k: Optional[int], sent: int,
                         ramp: Optional[StopRamp], ramp_first: Optional[int], send_times: List[float],
                         stopped: Dict[str, object], end: Dict[str, object]) -> dict:
        ramp_sent_at = send_times[ramp_first] if ramp is not None and ramp_first < len(send_times) else None
        released_at, detected = stopped.get("released_at"), stopped.get("detected")
        frame = self._reader.latest()
        stop = {
            "reason": reason,
            "phase": "trajectory",
            "outcome": outcome,
            "k": k,
            "t_s": None if k is None else round(k * job.trajectory.sample_period, 3),
            "time": stopped.get("wall", _wall()),
            "trajectory_points": len(job.trajectory.q_deg),
            "points_sent": sent,
            "ramp_points": len(ramp.q_deg) if ramp is not None else 0,
            "ramp_duration_s": round(ramp.duration_s, 3) if ramp is not None else None,
            "peak_decel_deg_s2": round(ramp.peak_decel_deg_s2, 1) if ramp is not None else None,
            "stop_deg": [round(value, 4) for value in ramp.q_deg[-1] - ramp.q_deg[0]] if ramp is not None else None,
            "release_to_ramp_ms": _ms(ramp_sent_at - released_at)
            if ramp_sent_at is not None and released_at is not None else None,
            "detect_to_ramp_ms": _ms(ramp_sent_at - detected) if ramp_sent_at is not None and detected else None,
            "final_q_deg": frame.value("jt_cur_pos") if frame is not None else None,
        }
        stop.update(end)
        log.info("轨迹运行停止：%s（k=%s）", reason, k)
        return stop

    def _write_run_files(self, job: _Job, record: RunRecord) -> None:
        run_dir = job.run_dir
        run_dir.mkdir(parents=True, exist_ok=True)
        if record.frames:
            write_state_csv(run_dir / STATE_CSV, record.frames, record.origin or record.frames[0])
        save_angles(run_dir / TRAJECTORY_TXT, job.trajectory.q_deg)
        if record.stop is not None:
            (run_dir / STOP_JSON).write_text(json.dumps(record.stop, ensure_ascii=False, indent=2), encoding="utf-8")
        (run_dir / METADATA_TXT).write_text("\n".join(self._metadata_lines(job, record)) + "\n", encoding="utf-8")

    def _metadata_lines(self, job: _Job, record: RunRecord) -> List[str]:
        settings = self.settings
        lines = [
            "实机运行元数据（fr5desk）",
            "",
            f"结果: {record.outcome}",
            f"原因: {record.reason}",
            f"开始时间: {record.started_at}",
            f"控制器: {settings.robot_ip}",
            f"轨迹点数: {len(job.trajectory.q_deg)}，采样周期 {job.trajectory.sample_period} s",
            f"已发送 ServoJ: {len(record.send_times)}（含停止斜坡）",
            f"全局速度: {settings.global_speed}%",
            f"停止减速度设定: {settings.stop_accel_deg_s2} °/s²，最短斜坡 {settings.stop_ramp_min_s} s",
            f"20004 帧数: {len(record.frames)}",
        ]
        if record.origin is not None and record.frames:
            first, last = int(record.origin.pkg.servoJCmdNum), int(record.frames[-1].pkg.servoJCmdNum)
            lines.append(f"控制器 ServoJ 编号: {first} → {last}（计入 {last - first} 个）")
        if record.servo_stalls:
            lines.append(f"调用卡顿超过一个周期: {len(record.servo_stalls)} 次")
        return lines
