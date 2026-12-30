"""Real-arm motion of the desktop software: hold-to-run, watchdogs and the controlled stop.

:class:`Motion` owns the only 20004 reader (read-only, opened by :meth:`Motion.start`) and the
XMLRPC connection (opened by :meth:`Motion.prepare`). After :meth:`Motion.arm` a motion thread
waits for a press of the run button that comes after the arming, then

- phase ``start``: sends a non-blocking MoveJ to the trajectory's first point at
  ``move_speed``; a release or any stop condition sends StopMotion and the next press sends
  the same MoveJ again. The phase completes when the arm stands at the point. The arm is only
  moved while every joint is inside the range the allowed conditions use.
- phase ``trajectory``: streams ServoJ every 8 ms. Before each point it checks the continue
  condition (button held, page and shell heartbeats, fresh 20004 frame, no fault, no stop
  request). When the condition fails at point k it sends the stop ramp planned for k, then
  ServoMoveEnd, and StopMotion if that fails or the arm does not come to rest within 0.5 s.

A stop is over only when the 20004 stream proves it: the frames received after the stop command
show the arm stopped and every joint slower than ``STILL_DEG_S`` for ``STILL_FOR_S``. The state
word alone is not enough, it reads "stopped" while the joints still turn at up to 8 °/s. Until
then StopMotion is sent again every ``STOP_RESEND_S``, the arm stays connected and enabled, and
nothing else may move it. After ``STOP_ALERT_S`` ``status()["stop"]`` asks the page to call for the
emergency stop; that time runs from the release and is kept by ``status()``, so a call that hangs
on the motion thread does not delay it. The first cause of a stop holds until the arm stands,
whoever noticed it: pressing the button again or a heartbeat that comes back does not cancel it.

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
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from fr5desk import config
from fr5lab.experiments.kinematics import presets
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
    SDK_ERROR = robot_arm.sdk_problem()

log = logging.getLogger(__name__)

STATE_CSV = "actual_state_20004.csv"  # fr5lab.experiments.kinematics.measured.STATE_CSV
TRAJECTORY_TXT = "trajectory.txt"
METADATA_TXT = "metadata.txt"
STOP_JSON = "stop.json"

# Frames recorded after the last ServoJ of a completed run; the arm follows it for about 0.2 s.
RECORD_TAIL_S = 0.3
# Frames recorded after the arm came to rest when a motion was stopped.
STOP_TAIL_S = 1.0
# After ServoMoveEnd the arm must be at rest within this time, or StopMotion follows. In the stored
# real runs it stands 0.02 s after the last ServoJ.
STOPPED_WITHIN_S = 0.5
# At rest: stopped and every joint slower than STILL_DEG_S (the noise at rest stays below 0.35 °/s)
# in all frames of STILL_FOR_S, with no two frames further apart than FRAME_GAP_S.
STILL_DEG_S = 0.5
STILL_FOR_S = 0.1
FRAME_GAP_S = 0.05
STOP_RESEND_S = 0.3
STOP_CALL_TIMEOUT_S = 0.5
# A MoveJ whose reply was lost, or that has not turned a joint yet, may start late: watch at least this long
# after the controller accepted a StopMotion. When none is accepted, any other stop is watched this long.
LATE_START_S = 2.0
# A teacher may confirm the stop of an arm that the data show standing after this long.
CONFIRM_AFTER_S = 3.0
# A stop that takes longer than this ends the job and calls for the emergency stop.
STOP_ALERT_S = 1.0
# Closing the software waits this long for the arm to come to rest; the shell waits 8 s for the backend.
CLOSE_WITHIN_S = 5.0
# Restoring manual mode and disabling take milliseconds; with a controller that does not answer they are given up.
LEAVE_WITHIN_S = 2.0
ENABLE_TIMEOUT_S = 3.0
POLL_S = 0.01
RATE_WINDOW_S = 1.0
MAX_FRAME_RATE_HZ = 200       # more than the controller sends (125)
# The reader stays open while the student is on the real-arm step; keep about 10 min of 20004
# at 100 Hz (90 MB) rather than every frame (0.54 GB per hour). A run records seconds.
KEEP_FRAMES = 60_000
# The desk's MoveJ (blendT=0) returns once the controller accepts it; the vendor transport would
# wait 600 s for any Move* reply, during which a release could not reach StopMotion.
MOVEJ_REPLY_TIMEOUT_S = 1.0
# The calls of a ServoJ stream and of leaving the arm, sent once each: a point sent late is worse than a stop.
STREAM_TIMEOUT_S = 1.0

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

FAR_FROM_START = "机械臂离起点太远，请老师先用示教器把它移到起点附近"
OUTSIDE_RANGE = "这组参数超出了允许的角度范围，请回到「选工况」修改"
SLOW_STOP = "机械臂没有及时停下"
SLOW_PROOF = "没能及时确认机械臂已经停住"
NOT_AT_REST = "还没有确认机械臂已经停住，请先按下急停按钮，并告诉老师"
STILL_MOVING = "实时数据显示机械臂还在动，请立即按下急停按钮"
STILL_CHECKING = "软件还在确认机械臂是否停住，请过几秒再点"
ESTOP_FIRST = "没能发出停止指令，请先按下急停按钮"
NO_COMMAND_PORT = "连接机械臂失败：控制器的命令端口没有应答"

# What on_state reports: whether the arm may still be moving, for the shell.
DISCONNECTED, STOPPED, MOVING, UNCONFIRMED = "disconnected", "stopped", "moving", "unconfirmed"


@contextlib.contextmanager
def _call_limits(timeout_s: float, attempts: int = 1):
    """Bound every XMLRPC call in the block, Move* included.

    The vendor transport reads its limits from module globals on each call, so callers hold the
    RPC lock and the previous values come back afterwards.
    """
    try:
        from akai_fr_xmlrpc import connection
    except ImportError:     # the tests' virtual arm
        yield
        return
    names = ("XMLRPC_TIMEOUT_S", "XMLRPC_BLOCKING_TIMEOUT_S", "XMLRPC_ATTEMPTS")
    saved = [getattr(connection, name) for name in names]
    for name, value in zip(names, (timeout_s, timeout_s, attempts)):
        setattr(connection, name, value)
    try:
        yield
    finally:
        for name, value in zip(names, saved):
            setattr(connection, name, value)


def emergency_stop(robot_ip: str) -> Tuple[bool, str]:
    """ServoMoveEnd then StopMotion over a new XMLRPC connection: whether the controller took StopMotion, and the log text.

    The shell calls this when the backend process dies, possibly in the middle of a ServoJ stream.
    It tries even when the connection check fails, and takes about 3 s if nothing answers.
    """
    if robot_arm is None:
        return False, SDK_ERROR or "未安装厂商 SDK"
    with _call_limits(STREAM_TIMEOUT_S):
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
    # The joint angles between which the arm may be moved to a start pose and run, low and high per joint.
    travel_range_deg: Tuple[Tuple[float, float], ...] = field(default_factory=presets.travel_range_deg)


@dataclass
class RunRecord:
    phase: str                    # "start" | "trajectory"
    outcome: str                  # "completed" | "interrupted" | "failed"
    reason: str                   # 中文
    # trajectory runs: actual_state_20004.csv, trajectory.txt, metadata.txt, stop.json; start: the first and last of these
    run_dir: Optional[Path] = None
    stop: Optional[dict] = None      # what stop.json holds
    frames: list = field(default_factory=list)       # StateFrame list (trajectory runs)
    origin: Optional[object] = None                   # StateFrame at the first ServoJ
    send_times: List[float] = field(default_factory=list)
    started_at: str = ""
    servo_stalls: List[Tuple[int, float]] = field(default_factory=list)
    moved: bool = False                               # a motion command went out, or may have


@dataclass
class _Job:
    phase: str
    trajectory: JointTrajectory
    run_dir: Optional[Path]
    on_finished: Callable[[RunRecord], None]
    ramps: List[StopRamp]
    presses_seen: int
    travel_range_deg: Tuple[Tuple[float, float], ...]       # the joint angles this job may use
    arrive_within_deg: float                                # of the target, in every joint: the arm is there
    may_move: Optional[Callable[[Sequence[float]], Optional[str]]] = None
    watch: Optional[Callable[[object], Optional[str]]] = None       # looks at every frame of the trajectory phase
    start_pose: Optional[List[float]] = None     # MoveJ target in Cartesian space, asked for while arming
    moved: bool = False
    thread: Optional[threading.Thread] = None
    # The start phase, for its files: every MoveJ, every stop, when the one was sent and the other proven,
    # and (reader, first frame, last time) of each move.
    moves: List[dict] = field(default_factory=list)
    stops: List[dict] = field(default_factory=list)
    sent_at: List[float] = field(default_factory=list)
    confirmed_at: List[Optional[float]] = field(default_factory=list)
    segments: List[Tuple[object, int, Optional[float]]] = field(default_factory=list)


@dataclass
class _Stop:
    """One stop from its cause to the proof that the arm stands."""

    reason: str
    since: float                            # the release, or when another cause was noticed
    wall: str
    lost_reply: bool = False                # a MoveJ may be under way although its reply never came
    unstarted: bool = False                 # the controller accepted a MoveJ, but no joint has turned yet
    first_command: Optional[float] = None   # frames received after this one count
    commands: List[dict] = field(default_factory=list)
    accepted_at: Optional[float] = None     # the first StopMotion that returned 0
    stop_motions: int = 0
    rest_at: Optional[float] = None         # when the joints came to rest, by the data that proved the stop
    confirmed_at: Optional[float] = None
    confirmed_by: Optional[str] = None      # "still" | "estop" | "teacher"

    @property
    def may_start_late(self) -> bool:
        return self.lost_reply or self.unstarted

    @property
    def estop_first(self) -> bool:
        """A MoveJ may still start and no StopMotion got through: only the emergency stop can prevent it."""
        return self.may_start_late and self.stop_motions > 0 and self.accepted_at is None

    @property
    def in_time(self) -> bool:
        """The arm stood, and was proven to, before anyone had to be told to press the emergency stop.

        Watching an arm that stands for a late start takes longer and is no fault of the stop.
        """
        allowed = STOP_ALERT_S + (LATE_START_S if self.unstarted else 0.0)
        return (self.confirmed_by in ("still", "estop") and self.rest_at - self.since <= STOP_ALERT_S
                and self.confirmed_at - self.since <= allowed)

    @property
    def lateness(self) -> str:
        """What to say about a stop that was not ``in_time``: the arm was slow, or only the proof was."""
        return SLOW_PROOF if self.rest_at is not None and self.rest_at - self.since <= STOP_ALERT_S else SLOW_STOP

    def watched(self, now: float) -> bool:
        """After the first command: whether a motion the controller may still have taken had its time to start."""
        if self.may_start_late:     # without an accepted StopMotion it may start at any time
            return self.accepted_at is not None and now - self.accepted_at >= LATE_START_S
        return self.accepted_at is not None or not self.stop_motions or now - self.first_command >= LATE_START_S

    def teacher_may_confirm(self, now: float, moving: Optional[bool]) -> bool:
        """``moving`` as from Motion._seen_moving; a standing arm is left to the data for a while."""
        if moving or self.first_command is None:
            return False
        if self.estop_first and moving is not None:     # the data show the emergency stop once it is pressed
            return False
        watched_from = self.first_command if self.accepted_at is None else self.accepted_at
        if self.may_start_late and now - watched_from < LATE_START_S:
            return False
        return moving is None or now - self.since >= CONFIRM_AFTER_S

    def results(self, command: str) -> List[object]:
        return [item["result"] for item in self.commands if item["command"] == command]

    def record(self) -> dict:
        """The part of stop.json that says what was sent and when the arm stood; times in ms after ``since``."""
        stop_motions, servo_ends = self.results("StopMotion"), self.results("ServoMoveEnd")
        since_command = None if self.rest_at is None or self.first_command is None else self.rest_at - self.first_command
        return {
            "stop_motion_used": bool(stop_motions),
            "stop_motion_result": stop_motions[-1] if stop_motions else None,
            "servo_move_end": servo_ends[-1] if servo_ends else None,
            "commands": self.commands,
            "robot_stopped_s": None if since_command is None else round(max(since_command, 0.0), 3),
            "confirmed_ms": _ms(self.confirmed_at - self.since) if self.confirmed_at is not None else None,
            "confirmed_by": self.confirmed_by,
            "watched_for_late_start": self.may_start_late,
        }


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


def _outside(joints: Sequence[float], travel_range_deg: Sequence[Tuple[float, float]]) -> bool:
    return not all(low <= value <= high for value, (low, high) in zip(joints, travel_range_deg))


def _still(frame) -> bool:
    return all(abs(rate) < STILL_DEG_S for rate in frame.pkg.actual_qd)


def _standstill(frames: Sequence[object], now: float, after: Optional[float]) -> Optional[Tuple[float, str]]:
    """(when it began, "still" or "estop") if the newest frames prove the arm at rest, else None.

    Only frames received later than ``after`` count. With the emergency stop pressed the state word
    need not read "stopped"; standing still is then enough.
    """
    if not frames or now - frames[-1].pc_time_s > robot_arm.FRESH_FRAME_S:
        return None
    last = later = frames[-1].pc_time_s
    proof = "still"
    for frame in reversed(frames):
        at = frame.pc_time_s
        if (after is not None and at <= after) or later - at > FRAME_GAP_S or not _still(frame):
            return None
        if frame.pkg.EmergencyStop:
            proof = "estop"
        elif frame.pkg.robot_state != 1:
            return None
        if last - at >= STILL_FOR_S:
            return at, proof
        later = at
    return None


def _rest_began(frames: Sequence[object], after: float) -> float:
    """Since when the newest frames, looked at back to the stop command ``after``, show no joint turning."""
    began = frames[-1].pc_time_s
    for frame in reversed(frames):
        if frame.pc_time_s <= after or began - frame.pc_time_s > FRAME_GAP_S or not _still(frame):
            break
        began = frame.pc_time_s
    return began


class Motion:
    """The real arm for one desk backend; see the module docstring.

    ``on_state`` is called with DISCONNECTED, STOPPED, MOVING or UNCONFIRMED whenever that changes.
    """

    def __init__(self, settings: MotionSettings, *, reader_factory: Optional[Callable[[str], object]] = None,
                 connect: Optional[Callable[[str], object]] = None,
                 on_state: Optional[Callable[[str], None]] = None):
        self.settings = settings
        self._on_state = on_state
        self._state_sent: Optional[str] = None
        self._state_lock = threading.Lock()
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
        self._close_by = math.inf           # when closing, the stop loop gives up at this time
        # From just before MoveJ or ServoMoveStart until the arm is proven at rest.
        self._commanded = False
        self._cause: Optional[Tuple[str, Optional[float]]] = None      # why that motion must stop; the first one holds
        self._cause_at: Optional[float] = None      # when the stop in progress was first due
        self._stop: Optional[_Stop] = None          # the stop in progress
        self._teacher_confirmed = False
        self._reopening = False
        self._last_thread: Optional[threading.Thread] = None
        self._live_next: Optional[int] = None
        self._live_end: Optional[int] = None
        self._live_t0 = None

    # Connection ---------------------------------------------------------------------

    def start(self) -> None:
        """Open the read-only 20004 stream in the background; problems show in status()."""
        self._report_state()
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
            if current is not None:     # 20004 takes one client: let go of the dead connection first
                current.stop()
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
                    self._live_next = self._live_end = None     # they counted the old reader's frames
            if closed:      # close() ran while the reader opened: 20004 takes one client only
                reader.stop()
                return "软件正在退出"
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
            if not getattr(arm, "is_connect", True):    # 20004 may stream while the command port is closed
                self._attempt("关闭 XMLRPC 连接", arm.CloseRPC)
                return self._readiness_failed(NO_COMMAND_PORT)
            with self._lock:
                self._arm, self._configured = arm, False
            self._report_state()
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
        """Stop any job, end servo, restore manual mode and disable if configured, close XMLRPC.

        Raises MotionError, and keeps the connection and the stop commands going, while the arm is not
        proven at rest: switching to manual or disabling a moving arm would let its brakes take the load.
        The same when the live data show it moving although nothing was commanded; then one StopMotion is
        sent and nothing waited for.
        """
        with self._lock:
            self._arm_epoch += 1     # an arming in flight must not outlive the connection
        self._abort_and_join(reason)
        with self._lock:
            idle = None if self._commanded else self._arm
        if idle is not None and self._seen_moving():
            log.error("没有发出运动指令，机械臂却在动")
            with self._rpc, _call_limits(STREAM_TIMEOUT_S):
                self._attempt("StopMotion", idle.StopMotion)
            raise MotionError(NOT_AT_REST)
        with self._lock:
            if self._commanded:
                raise MotionError(NOT_AT_REST)
            arm, self._arm, self._configured = self._arm, None, False
        if arm is None:
            return
        steps = [("ServoMoveEnd", lambda: robot_arm.end_servo(arm))]
        if self.settings.restore_manual_on_exit:
            steps += [("Mode(1) 切手动模式", lambda: arm.Mode(1)), ("RobotEnable(0) 去使能", lambda: arm.RobotEnable(0))]
        give_up = _now() + LEAVE_WITHIN_S
        with self._rpc, _call_limits(STREAM_TIMEOUT_S):
            for label, call in steps:
                if _now() < give_up:
                    self._attempt(label, call)
            self._attempt("关闭 XMLRPC 连接", arm.CloseRPC)
        self._report_state()

    def close(self) -> bool:
        """Controlled stop if moving, then disconnect and stop the 20004 reader.

        Returns whether the arm is known to stand; after CLOSE_WITHIN_S without proof it gives up,
        leaves mode and enable alone and returns False.
        """
        with self._lock:
            if not self._closed:
                self._closed, self._close_by = True, _now() + CLOSE_WITHIN_S
            last = self._last_thread
        try:
            self.disconnect(CLOSING)        # also cancels an arming in flight
            confirmed = True
        except MotionError as error:
            log.error("退出时没有确认机械臂停住：%s", error)
            confirmed = False
            self._report_state(UNCONFIRMED)
        if last is not None and last is not threading.current_thread():
            last.join(2.0)      # it may still be writing the files of the last motion
        with self._lock:
            reader, self._reader = self._reader, None
        if reader is not None:
            reader.stop()
        return confirmed

    def _report_state(self, state: Optional[str] = None) -> None:
        """Tell the shell when the answer to "may the arm be moving?" changes."""
        if self._on_state is None:
            return
        with self._state_lock:
            if state is None:
                with self._lock:
                    connected, commanded, cause = self._arm is not None, self._commanded, self._cause_at
                if commanded:
                    state = UNCONFIRMED if cause is not None and _now() - cause > STOP_ALERT_S else MOVING
                else:
                    state = STOPPED if connected else DISCONNECTED
            if state == self._state_sent:
                return
            self._state_sent = state
            try:
                self._on_state(state)
            except Exception:
                log.exception("on_state 回调失败")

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
            "stop": self._stop_overdue(),
        })
        return result

    def _stop_overdue(self) -> Optional[dict]:
        """None unless a stop has been due for STOP_ALERT_S without proof that the arm stands.

        ``alert``: the arm still moves or the stream is down, so someone must press the emergency stop.
        ``can_confirm``: a teacher may say the arm stands: no live data show it moving, and a MoveJ that
        may start late had its time to.
        ``estop_first``: the arm stands, but no StopMotion got through to a MoveJ that may still start.
        """
        with self._lock:
            if self._commanded and self._cause_at is None:      # the motion thread may be stuck in a call
                self._stop_reason()
            overdue = self._commanded and self._cause_at is not None and _now() - self._cause_at >= STOP_ALERT_S
            stop = self._stop
        if not overdue:
            return None
        self._report_state()
        moving = self._seen_moving()
        return {"alert": moving is not False,
                "can_confirm": stop is not None and stop.teacher_may_confirm(_now(), moving),
                "estop_first": stop is not None and stop.estop_first and moving is False}

    def _seen_moving(self) -> Optional[bool]:
        """Whether the frames of the last STILL_FOR_S show a joint turning; None without live data."""
        with self._lock:
            reader = self._reader
        now = _now()
        frames = [] if reader is None else [frame for frame in reader.recent(60) if now - frame.pc_time_s <= STILL_FOR_S]
        return not all(_still(frame) for frame in frames) if frames else None

    def confirm_stopped(self) -> None:
        """A teacher at the arm says it stands; refused while live data show it moving."""
        with self._lock:
            if not self._commanded or self._cause_at is None:
                return
            stop = self._stop
        moving = self._seen_moving()
        if moving:
            raise MotionError(STILL_MOVING)
        if stop is None or not stop.teacher_may_confirm(_now(), moving):
            raise MotionError(ESTOP_FIRST if stop is not None and stop.estop_first else STILL_CHECKING)
        log.warning("老师确认机械臂已停止")
        with self._lock:
            self._teacher_confirmed = True
            self._lock.notify_all()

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

    def recent_frames(self, seconds: float) -> list:
        """20004 frames received in the last ``seconds``, oldest first; empty without live data."""
        with self._lock:
            reader = self._reader
        if reader is None or reader.error is not None:
            return []
        oldest = _now() - seconds
        return [frame for frame in reader.recent(int(MAX_FRAME_RATE_HZ * seconds) + 1) if frame.pc_time_s >= oldest]

    def sensor_config(self) -> List[int]:
        """Vendor, device, software version and bus of the force sensor, as the controller has them set."""
        self._require_no_job("读取传感器的设置")
        arm, _ = self._require_connection()
        with self._rpc, _call_limits(STREAM_TIMEOUT_S):
            try:
                values = robot_arm.check(arm.FT_GetConfig(), "FT_GetConfig")
            except Exception as exc:
                raise MotionError(f"读取传感器的设置失败：{exc}") from exc
        return [int(value) for value in values or []]

    def take_live(self) -> dict:
        """20004 samples of the current or last motion not taken yet: t (s, controller clock), q, q̇, raw force channel."""
        empty = {"t": [], "q_deg": [], "qd_deg_s": [], "ft_raw": []}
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
            "ft_raw": [frame.value("ft_sensor_raw_data") for frame in frames],
        }

    # Arming and the run button ------------------------------------------------------

    def arm(self, phase: str, trajectory: JointTrajectory, run_dir: Optional[Path],
            on_finished: Callable[[RunRecord], None], epoch: Optional[int] = None,
            travel_range_deg: Optional[Tuple[Tuple[float, float], ...]] = None,
            arrive_within_deg: float = robot_config.START_POSE_TOLERANCE_DEG,
            may_move: Optional[Callable[[Sequence[float]], Optional[str]]] = None,
            watch: Optional[Callable[[object], Optional[str]]] = None) -> None:
        """Check everything, plan the stop ramps and wait (on the motion thread) for a new press.

        ``on_finished(RunRecord)`` is called on the motion thread once the job has moved the arm
        (or found it at the start already); a job disarmed before that ends without it.
        ``epoch`` is :attr:`arm_epoch` read when the request arrived: a disarm, disconnect or
        reconnect after that cancels this arming. ``travel_range_deg`` takes the place of the one in
        the settings, for poses outside every condition of experiment 2.

        For the start phase: the arm is at the target once every joint is ``arrive_within_deg`` close.
        ``may_move(joint angles)`` runs on the motion thread after each press, before the arm moves; the
        reason it returns ends the job. ``watch(frame)`` is asked before every point of a trajectory, with the
        newest frame; the reason it returns stops the arm like a release.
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
        travel = travel_range_deg or self.settings.travel_range_deg
        if _outside(trajectory.q_deg.min(axis=0), travel) or _outside(trajectory.q_deg.max(axis=0), travel):
            raise MotionError(OUTSIDE_RANGE)
        ramps: List[StopRamp] = []
        try:
            validate_pose("轨迹起点", trajectory.q_deg[0])
            if phase == "start" and _outside(frame.value("jt_cur_pos"), travel):
                raise MotionError(FAR_FROM_START)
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
        except MotionError:
            raise
        except RuntimeError as exc:  # check_start_pose
            raise MotionError(str(exc)) from exc
        self._configure(arm)
        # MoveJ needs the Cartesian pose too, and the SDK would ask for it between the press and the move.
        start_pose = self._start_pose(arm, trajectory.q_deg[0]) if phase == "start" else None
        with self._lock:
            if self._closed:
                raise MotionError("软件正在退出")
            if self._arm_epoch != epoch:
                raise MotionError(f"操作已取消（{self._abort_reason or DISARMED}），请重新选择")
            if self._job is not None:
                raise MotionError("已经选择了要执行的动作")
            if self._commanded:
                raise MotionError(NOT_AT_REST)
            job = _Job(phase, trajectory, Path(run_dir) if run_dir is not None else None, on_finished, ramps,
                       presses_seen=self._presses, travel_range_deg=travel, arrive_within_deg=arrive_within_deg,
                       may_move=may_move, watch=watch, start_pose=start_pose)
            job.thread = threading.Thread(target=self._run_job, args=(job,), name=f"fr5desk-motion-{phase}",
                                          daemon=True)
            self._job, self._abort_reason, self._last_thread = job, None, job.thread
            job.thread.start()      # under the lock: whoever finds the job may join its thread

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
            else:
                self._let_go(RELEASED, now)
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
            self._let_go(reason, now)
            if name in ENDING_SHELL_EVENTS:
                self._arm_epoch += 1
                self._abort_reason = self._abort_reason or reason
            self._lock.notify_all()

    def control_closed(self) -> None:
        """The control WebSocket closed: stop, and require arming again after a reconnect."""
        now = _now()
        with self._lock:
            self._let_go(CONTROL_CLOSED, now)
            self._arm_epoch += 1
            self._abort_reason = self._abort_reason or CONTROL_CLOSED
            self._lock.notify_all()

    def _let_go(self, reason: str, now: float) -> None:
        """The button is up (lock held). Noted at once: it may be down again before anyone looks."""
        if self._held:
            self._held, self._released_at, self._release_reason = False, now, reason
            self._must_stop(reason, now)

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
            except Exception as exc:    # the SDK's RobotError (no reply) is not a RuntimeError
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

    def _start_pose(self, arm, joints: Sequence[float]) -> List[float]:
        """The Cartesian pose of ``joints`` with the tool now set, as MoveJ wants it."""
        with self._rpc:
            try:
                pose = robot_arm.check(arm.GetForwardKin([float(value) for value in joints]), "GetForwardKin 正解")
            except Exception as exc:
                raise MotionError(str(exc)) from exc
        return [float(value) for value in pose]

    # Coming to rest -----------------------------------------------------------------

    def _begin_stop(self, reason: str, lost_reply: bool = False, unstarted: bool = False) -> _Stop:
        self._stop_reason()     # the button may have been released during a call that hung: count from then
        with self._lock:
            if self._cause_at is None:
                self._cause_at = _now()
            self._stop = _Stop(reason, self._cause_at, _wall(), lost_reply, unstarted)
            return self._stop

    def _send(self, stop: _Stop, command: str, call: Callable[[], object]) -> object:
        """One stop command with a short timeout; its return value, or the error text. Never raises."""
        with self._rpc, _call_limits(STOP_CALL_TIMEOUT_S):
            sent = _now()
            result = self._attempt(command, call)
        stop.commands.append({"command": command, "sent_ms": _ms(sent - stop.since), "result": result,
                              "reply_ms": _ms(_now() - sent)})
        if command == "StopMotion":
            stop.stop_motions += 1
            if stop.accepted_at is None and result == 0:
                stop.accepted_at = sent
        if stop.first_command is None and (command == "StopMotion" or result == 0):
            stop.first_command = sent       # a ServoMoveEnd that did not get through stops nothing
        return result

    def _bring_to_rest(self, stop: _Stop, first_stop_motion: Optional[float] = None) -> bool:
        """Send StopMotion until the stream proves the arm at rest, a teacher says so, or closing runs out of time.

        The first one goes out before anything counts as proof, or at ``first_stop_motion`` when
        ServoMoveEnd was accepted and the arm should stop by itself. Returns False only when closing gave up.
        """
        arm = self._arm

        def stop_motion() -> float:
            sent = _now()
            self._send(stop, "StopMotion", lambda: robot_arm.stop_motion(arm))
            return sent + STOP_RESEND_S

        next_send = stop_motion() if first_stop_motion is None else first_stop_motion
        while True:
            now = _now()
            with self._lock:
                teacher, reader, close_by = self._teacher_confirmed, self._reader, self._close_by
            proof = self._proof(stop, reader, now)
            if proof is not None:
                stop.rest_at, stop.confirmed_by = proof
            elif teacher:
                if self._seen_moving():     # it has started since the teacher looked
                    with self._lock:
                        self._teacher_confirmed = False
                else:
                    stop.confirmed_by = "teacher"
            if stop.confirmed_by is not None:
                stop.confirmed_at = now
                self._at_rest()
                log.info("机械臂已停住（%s），用时 %.3f s：%s", stop.confirmed_by, now - stop.since, stop.reason)
                return True
            if now >= close_by:
                self._report_state(UNCONFIRMED)
                return False
            if now >= next_send:
                next_send = stop_motion()
            if reader is None or reader.error:
                self._reopen_reader()
            self._report_state()
            time.sleep(POLL_S)

    @staticmethod
    def _proof(stop: _Stop, reader, now: float) -> Optional[Tuple[float, str]]:
        """(when the joints came to rest, "still" or "estop") once the stream proves the stop. Never raises."""
        if reader is None:
            return None
        try:
            frames = reader.recent(60)
            if stop.unstarted and any(frame.pc_time_s > stop.first_command and not _still(frame) for frame in frames):
                stop.unstarted = False      # it has started; from here on it is a motion like any other
            found = _standstill(frames, now, stop.first_command)
            if found is None or not (found[1] == "estop" or stop.watched(now)):
                return None
            # At most 125 frames/s; the standstill may have begun long before it could be accepted.
            return _rest_began(reader.recent(60 + int(200 * (now - stop.first_command))), stop.first_command), found[1]
        except Exception:       # whatever is wrong with a frame, StopMotion goes on
            log.exception("判断机械臂是否停住时出错")
            return None

    def _begin_motion(self) -> None:
        """Called right before the first command that can move the arm."""
        with self._lock:
            self._commanded, self._teacher_confirmed = True, False
            self._cause = self._cause_at = self._stop = None
        self._report_state()

    def _at_rest(self) -> None:
        with self._lock:
            self._commanded = self._teacher_confirmed = False
            self._cause = self._cause_at = self._stop = None
        self._report_state()

    def _reopen_reader(self) -> None:
        """Try for a new 20004 connection on its own thread: opening one may block for seconds."""
        with self._lock:
            if self._reopening or self._closed:
                return
            self._reopening = True

        def reopen() -> None:
            try:
                if self._ensure_reader() is not None:
                    time.sleep(STOP_RESEND_S)
            finally:
                with self._lock:
                    self._reopening = False

        threading.Thread(target=reopen, name="fr5desk-20004-reopen", daemon=True).start()

    def _frames_between(self, reader, start: int, until: Optional[float] = None) -> list:
        """The frames from ``start`` on, continued with those of a reader that replaced this one during the stop."""
        try:
            frames = reader.frames(start)
        except IndexError:      # older than the reader keeps
            frames = reader.frames()
        with self._lock:
            current = self._reader
        if current is not None and current is not reader:
            frames = frames + [frame for frame in current.frames() if not frames or frame.pc_time_s > frames[-1].pc_time_s]
        return frames if until is None else [frame for frame in frames if frame.pc_time_s <= until]

    def _record_tail(self) -> None:
        """Let the stream run on for STOP_TAIL_S after a stop, for the record; not while closing."""
        with self._lock:
            self._lock.wait_for(lambda: self._closed, STOP_TAIL_S)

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

    def _abort_and_join(self, reason: str, timeout_s: float = CLOSE_WITHIN_S + 1.0) -> None:
        with self._lock:
            job = self._job
            if job is None:
                return
            self._abort_reason = self._abort_reason or reason
            self._lock.notify_all()
        if job.thread is not None and job.thread is not threading.current_thread():
            job.thread.join(timeout_s)

    def _stop_reason(self) -> Tuple[Optional[str], Optional[float]]:
        """Why the motion must stop (None to continue), and the release time if a release caused it.

        During a motion the first cause holds until the arm stands, whichever thread sees it.
        """
        with self._lock:
            if self._cause is not None:
                return self._cause
        reason, released_at = self._cause_now()
        if reason is not None:
            with self._lock:
                if self._commanded:
                    self._must_stop(reason, released_at)
                    return self._cause
        return reason, released_at

    def _must_stop(self, reason: str, released_at: Optional[float]) -> None:
        """Why the motion under way must stop, unless that is settled (lock held)."""
        if self._commanded and self._cause is None:
            self._cause = reason, released_at
            if self._cause_at is None:
                self._cause_at = _now() if released_at is None else released_at

    def _cause_now(self) -> Tuple[Optional[str], Optional[float]]:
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
        return self._watched(frame), None

    def _watched(self, frame) -> Optional[str]:
        """What the trajectory under way was told to look out for; not being able to look is a reason too."""
        with self._lock:
            watch = self._job.watch if self._job is not None and self._phase == "running" else None
        if watch is None:
            return None
        try:
            return watch(frame)
        except Exception:
            log.exception("检查运行条件时出错")
            return "不能检查运行条件"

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
            reason, stopped = f"运动线程异常：{type(exc).__name__}: {exc}", None
            if job.moved:
                with self._lock:
                    commanded, stop = self._commanded, self._stop
                stop = stop or self._begin_stop("运动线程异常", lost_reply=job.phase == "start")    # who knows
                while commanded:
                    try:
                        self._bring_to_rest(stop)
                        break
                    except Exception:
                        log.exception("停止机械臂时出错")
                        time.sleep(STOP_RESEND_S)
                stopped = {"reason": "运动线程异常", "phase": job.phase, "k": None, **stop.record()}
            record = RunRecord(job.phase, "failed", reason, job.run_dir, stopped, moved=job.moved)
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
        if job.segments and job.run_dir is not None:
            try:
                self._write_start_files(job)
            except Exception:
                log.exception("保存移到起点的数据失败")

    def _run_start(self, job: _Job) -> Optional[RunRecord]:
        """MoveJ to the first point while held; StopMotion on release, the same MoveJ on the next press."""
        target = [float(value) for value in job.trajectory.q_deg[0]]
        started_at = _wall()

        def finish(outcome: str, reason: str) -> RunRecord:
            return RunRecord("start", outcome, reason, job.run_dir, job.stops[-1] if job.stops and outcome != "completed"
                             else None, started_at=started_at)

        while True:
            if not self._wait_for_press(job):
                if not job.moved:
                    return None
                with self._lock:
                    return finish("interrupted", self._abort_reason)
            reason, _ = self._stop_reason()
            if reason is not None:
                log.warning("按下运行按钮但不能运动：%s", reason)
                continue
            if self._arrived(target, None, job.arrive_within_deg):
                self._set_motion("at_start", False)
                return finish("completed", "机械臂已在轨迹起点")
            here = self._reader.latest().value("jt_cur_pos")
            if _outside(here, job.travel_range_deg):    # moved by hand since the arming
                return finish("failed", FAR_FROM_START)
            problem = job.may_move(here) if job.may_move is not None else None
            if problem:
                return finish("failed", problem)
            if job.run_dir is not None:     # now, so that the next move to the start gets another folder
                self._attempt("建立数据文件夹", lambda: job.run_dir.mkdir(parents=True, exist_ok=True))
            sent = self._send_movej(job, target)
            if sent is None:            # released while waiting for the lock
                continue
            released_at = None
            if sent["result"] == 0:
                reason, released_at = self._watch_move(target, sent["at"], job.arrive_within_deg)
                if reason is None:
                    self._at_rest()
                    self._set_motion("at_start", False)
                    return finish("completed", "已到达轨迹起点")
            elif isinstance(sent["result"], str):   # no reply: the controller may have accepted the move
                reason = sent["result"]
            else:
                reason = f"MoveJ 到轨迹起点失败，错误码 {sent['result']}"
            stop = self._begin_stop(reason, lost_reply=isinstance(sent["result"], str),
                                    unstarted=sent["result"] == 0 and not self._turned_since(sent["at"]))
            self._stop_move(job, stop, released_at)
            if sent["result"] != 0:
                return finish("failed", reason)
            if not stop.in_time:        # pressing the button again must not carry on after a stop like this
                return finish("failed", f"{reason}；{stop.lateness}")
            self._set_motion("idle", False)

    def _send_movej(self, job: _Job, target: List[float]) -> Optional[dict]:
        """Send MoveJ once if the button is still held; {at, result, reply_ms}, None when it was not sent."""
        with self._rpc:
            reason, _ = self._stop_reason()
            if reason is not None:
                return None
            first = self._reader.mark()
            if not job.moved:
                self._begin_live()      # one live stream per job, across releases and presses
            # Before the call: the controller may move the arm although the reply never comes.
            job.moved = True
            job.segments.append((self._reader, first, None))
            self._set_motion("moving_to_start", True)
            self._begin_motion()
            wall, at = _wall(), _now()
            with _call_limits(MOVEJ_REPLY_TIMEOUT_S):
                result = self._attempt("MoveJ 到轨迹起点", lambda: self._arm.MoveJ(
                    target, robot_config.TOOL_ID, robot_config.USER_ID, desc_pos=job.start_pose,
                    vel=self.settings.move_speed, blendT=0.0))
        move = {"time": wall, "result": result, "reply_ms": _ms(_now() - at)}
        job.moves.append(move)
        job.sent_at.append(at)
        return {"at": at, **move}

    def _turned_since(self, at: float) -> bool:
        """Whether the stream has shown a joint turning since ``at``."""
        with self._lock:
            reader = self._reader
        frames = [] if reader is None else reader.recent(60 + int(200 * (_now() - at)))     # at most 125 frames/s
        return any(frame.pc_time_s > at and not _still(frame) for frame in frames)

    def _watch_move(self, target: List[float], sent_at: float, within_deg: float) -> Tuple[Optional[str], Optional[float]]:
        """Until the arm stands at the target (None) or must stop (the reason, and the release time)."""
        while True:
            reason, released_at = self._stop_reason()
            if reason is not None:
                return reason, released_at
            if self._arrived(target, sent_at, within_deg):
                return None, None
            time.sleep(POLL_S)

    def _arrived(self, target: List[float], sent_at: Optional[float], within_deg: float) -> bool:
        """At the target, at rest and ready, by fresh frames newer than ``sent_at``."""
        frames = self._reader.recent(60)
        if _standstill(frames, _now(), sent_at) is None or robot_arm.blocking_reasons(frames[-1]):
            return False
        try:
            robot_arm.check_start_pose(frames[-1], target, within_deg)
        except RuntimeError:
            return False
        return True

    def _stop_move(self, job: _Job, stop: _Stop, released_at: Optional[float]) -> None:
        """StopMotion until the arm stands; the record goes to the job."""
        detected = _now()
        log.info("MoveJ 阶段停止：%s", stop.reason)
        self._bring_to_rest(stop)
        reader, first, _ = job.segments[-1]
        job.segments[-1] = (reader, first, (stop.confirmed_at or _now()) + STOP_TAIL_S)
        frame = self._reader.latest() if self._reader is not None else None
        sent = stop.first_command
        job.confirmed_at.append(stop.confirmed_at)
        job.stops.append({
            "reason": stop.reason,
            "phase": "start",
            "k": None,
            "time": stop.wall,
            "release_to_stop_ms": _ms(sent - released_at) if released_at is not None and sent is not None else None,
            "detect_to_stop_ms": _ms(sent - detected) if sent is not None else None,
            "final_q_deg": frame.value("jt_cur_pos") if frame is not None else None,
            **stop.record(),
        })

    def _write_start_files(self, job: _Job) -> None:
        """The 20004 frames of every move to the start, up to STOP_TAIL_S after each stop, and what was sent.

        Written after ``on_finished``, so neither the page nor the next press waits for it.
        """
        until = job.segments[-1][2]
        if until is not None and until > _now():
            self._record_tail()
        frames: list = []
        for reader, first, until in job.segments:
            frames += [frame for frame in self._frames_between(reader, first, until)
                       if not frames or frame.pc_time_s > frames[-1].pc_time_s]
        job.run_dir.mkdir(parents=True, exist_ok=True)
        if frames:
            write_state_csv(job.run_dir / STATE_CSV, frames, frames[0])

        def on_csv_clock(items: List[dict], name: str, times: List[Optional[float]]) -> List[dict]:
            """``name``: the time as in the column pc_time_s."""
            return [{**item, name: round(at - frames[0].pc_time_s, 3) if frames and at is not None else None}
                    for item, at in zip(items, times)]

        saved = {"phase": "start", "moves": on_csv_clock(job.moves, "sent_pc_time_s", job.sent_at),
                 "stops": on_csv_clock(job.stops, "confirmed_pc_time_s", job.confirmed_at)}
        (job.run_dir / STOP_JSON).write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")

    def _run_trajectory(self, job: _Job) -> Optional[RunRecord]:
        """ServoJ with the continue condition before every point; the stop ramp when it fails."""
        if not self._wait_for_press(job):
            return None
        arm, reader = self._arm, self._reader
        if job.may_move is not None:
            try:
                problem = job.may_move(robot_arm.latest_frame(reader).value("jt_cur_pos"))
            except Exception as error:      # the arm has not moved, and does not
                log.exception("检查能否运动时出错")
                problem = str(error)
            if problem:
                return RunRecord("trajectory", "failed", problem)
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
        stop: Optional[_Stop] = None

        def should_continue(index: int) -> bool:
            cause, released_at = self._stop_reason()
            if cause is None:
                return True
            stopped.update(reason=cause, released_at=released_at, detected=_now(), wall=_wall())
            return False

        with self._rpc, _call_limits(STREAM_TIMEOUT_S):
            try:
                frame = robot_arm.latest_frame(reader)
                reasons = robot_arm.blocking_reasons(frame)
                if reasons:
                    raise MotionError("实机预检失败（轨迹开始前）：" + "；".join(reasons))
                robot_arm.check_start_pose(frame, q_deg[0])
                job.moved = servo_started = True  # set first: a start call that raises may still open the session
                self._set_motion("running", True)
                self._begin_motion()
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
        if servo_started:
            self._set_motion("stopping", True)
            stop = self._begin_stop(reason)
            self._end_servo(arm, stop, force_stop)
            if not stop.in_time:
                outcome, reason = "failed", stop.lateness if outcome == "completed" else f"{reason}；{stop.lateness}"
        if outcome == "completed":
            time.sleep(RECORD_TAIL_S)
        elif servo_started:
            self._record_tail()
        frames = self._frames_between(reader, record_start)
        stop_record = None
        if outcome != "completed":
            stop_record = self._trajectory_stop(job, outcome, reason, k, len(send_times), ramp, ramp_first, send_times,
                                                stopped, stop)
            stop_record["ramp_error"] = ramp_error
        record = RunRecord("trajectory", outcome, reason, job.run_dir, stop_record, frames,
                           origin[0] if origin else None, send_times, started_at, stalls, job.moved)
        try:
            self._write_run_files(job, record)
        except OSError as exc:
            log.exception("保存运行数据失败")
            record.reason += f"（保存运行数据失败：{exc}）"
        return record

    def _end_servo(self, arm, stop: _Stop, force_stop: bool) -> None:
        """ServoMoveEnd (retried once, like the CLI); StopMotion if it fails or the arm does not come to rest in time."""
        ended = self._send(stop, "ServoMoveEnd", lambda: robot_arm.end_servo(arm))
        if ended != 0:
            # An interrupted XMLRPC request leaves the connection unusable for exactly one more call.
            ended = self._send(stop, "ServoMoveEnd", lambda: robot_arm.end_servo(arm))
        stops_itself = ended == 0 and not force_stop
        self._bring_to_rest(stop, _now() + STOPPED_WITHIN_S if stops_itself else None)

    def _trajectory_stop(self, job: _Job, outcome: str, reason: str, k: Optional[int], sent: int,
                         ramp: Optional[StopRamp], ramp_first: Optional[int], send_times: List[float],
                         stopped: Dict[str, object], end: Optional[_Stop]) -> dict:
        ramp_sent_at = send_times[ramp_first] if ramp is not None and ramp_first < len(send_times) else None
        released_at, detected = stopped.get("released_at"), stopped.get("detected")
        frame = self._reader.latest() if self._reader is not None else None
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
        if end is not None:
            stop.update(end.record())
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
