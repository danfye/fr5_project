"""A virtual FR5 controller for the tests: the 20004 stream on a local port and the XMLRPC calls.

``VirtualController`` serves 20004 frames every 8 ms to one client; ``VirtualArm`` answers the
XMLRPC calls the CLI runner (fr5lab.experiments.kinematics.run) and the desk motion layer
(fr5desk.motion) make, and moves the virtual joints.
"""

import http.client
import math
import socket
import threading
import time
from datetime import datetime, timedelta

try:
    from akai_fr_xmlrpc.state import RobotStatePkg
except ImportError:  # pragma: no cover - the SDK is part of every environment file
    RobotStatePkg = None

if RobotStatePkg is not None:
    from fr5lab.robot.state import PAYLOAD_BYTES, frame_checksum

T0 = datetime(2026, 12, 17, 18, 30, 0, 0)
Q_START = [0.0, -60.0, 90.0, 0.0, 20.0, 0.0]
FRAME_PERIOD_S = 0.008


def make_frame(count, stamp, q=Q_START, qd=(0.0,) * 6, servoj=0, data_len=None, robot_state=1, **fields):
    """One checked 20004 frame; ``fields`` set further RobotStatePkg fields (robot_mode, main_code, ...)."""
    pkg = RobotStatePkg()
    pkg.frame_head = 0x5A5A
    pkg.frame_cnt = count % 256
    pkg.data_len = PAYLOAD_BYTES if data_len is None else data_len
    pkg.year, pkg.mouth, pkg.day = stamp.year, stamp.month, stamp.day
    pkg.hour, pkg.minute, pkg.second = stamp.hour, stamp.minute, stamp.second
    pkg.millisecond = stamp.microsecond // 1000
    pkg.jt_cur_pos[:] = list(q)
    pkg.actual_qd[:] = list(qd)
    pkg.servoJCmdNum = servoj
    pkg.robot_state = robot_state
    pkg.program_state = 1
    pkg.rbtEnableState = 1
    for name, value in fields.items():
        setattr(pkg, name, value)
    raw = bytearray(bytes(pkg))
    raw[-2:] = frame_checksum(raw[:-2]).to_bytes(2, "little")
    return bytes(raw)


class VirtualController:
    """Streams 20004 frames every 8 ms; the joints follow the last ServoJ or a non-blocking MoveJ.

    ``servoJCmdNum`` counts every ServoJ received since power-up (-1 before the first) and is
    not reset between servo sessions, like the real controller; ``start_id`` is its value
    when the run starts. With ``silent_after_id`` the stream stops (connection left open) once
    the ServoJ with that index in this run arrives.

    ``robot_state``, ``robot_mode``, ``enable_state``, ``main_code``, ``sub_code`` and ``estop`` go
    into every frame and may be set by a test. ``pause_stream()`` stops the frames with the
    connection left open (a 20004 stall) until ``resume_stream()``. ``move_to`` moves the joints
    toward a target at a joint rate, with robot_state 2 until they arrive or ``halt()`` is called.
    """

    def __init__(self, silent_after_id=None, start_id=-1, q=None):
        self.q, self.silent_after_id = list(Q_START if q is None else q), silent_after_id
        self.qd = [0.0] * 6     # reported as actual_qd: the commanded rate while ServoJ or MoveJ moves the joints
        self.start_id = self.last_id = start_id
        self.robot_state, self.robot_mode, self.enable_state = 1, 0, 1
        self.main_code = self.sub_code = self.estop = 0
        self.lock = threading.Lock()
        self._target, self._rate_deg_s = None, 0.0
        self.streaming = threading.Event()
        self.streaming.set()
        self.closed = threading.Event()
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        conn, _ = self.listener.accept()
        start, count = time.monotonic(), 0
        try:
            with conn:
                while not self.closed.is_set():
                    if self.silent_after_id is not None and self.last_id - self.start_id - 1 >= self.silent_after_id:
                        self.closed.wait()
                        break
                    self._step_move(FRAME_PERIOD_S)
                    if self.streaming.is_set():
                        stamp = T0 + timedelta(milliseconds=int((time.monotonic() - start) * 1000))
                        conn.sendall(self._frame(count, stamp))
                        count += 1
                    time.sleep(FRAME_PERIOD_S)
        except OSError:
            pass

    def _frame(self, count, stamp):
        with self.lock:
            return make_frame(count, stamp, self.q, qd=self.qd, servoj=self.last_id, robot_state=self.robot_state,
                              robot_mode=self.robot_mode, rbtEnableState=self.enable_state,
                              main_code=self.main_code, sub_code=self.sub_code, EmergencyStop=self.estop)

    def _step_move(self, dt):
        with self.lock:
            if self._target is None:
                return
            step, arrived = self._rate_deg_s * dt, True
            for index, (now, target) in enumerate(zip(self.q, self._target)):
                if abs(target - now) > step:
                    self.q[index] = now + math.copysign(step, target - now)
                    self.qd[index] = math.copysign(self._rate_deg_s, target - now)
                    arrived = False
                else:
                    self.q[index], self.qd[index] = target, 0.0
            if arrived:
                self._target, self.robot_state = None, 1

    def move_to(self, target, rate_deg_s):
        with self.lock:
            self._target, self._rate_deg_s, self.robot_state = list(target), rate_deg_s, 2

    def halt(self):
        with self.lock:
            self._target, self.robot_state, self.qd = None, 1, [0.0] * 6

    def servo_to(self, joints, period_s):
        with self.lock:
            self.qd = [(new - old) / period_s for new, old in zip(joints, self.q)]
            self.q = list(joints)
            self.last_id += 1

    def pause_stream(self):
        self.streaming.clear()

    def resume_stream(self):
        self.streaming.set()

    def close(self):
        self.closed.set()
        self.listener.close()


class VirtualArm:
    """The XMLRPC calls of the runner and the desk motion layer, answered like the controller does.

    ``failing`` calls always raise, ``fail_once`` calls raise the first time; both raise what
    the SDK lets through after an interrupted request. ``terminate_at`` makes that ServoJ raise
    the runner's SIGTERM exception, as if Stop was pressed during the call. Every call is
    appended to ``calls`` as a tuple starting with its name, so a test can check their order.
    ServoMoveStart sets robot_state 2; ServoMoveEnd returns ``servo_end_code`` and, when that is 0
    and ``servo_end_stops`` is true, sets robot_state 1. A MoveJ with ``blendT >= 0`` does not block:
    the joints move at ``move_rate_deg_s`` until they arrive or StopMotion halts them.
    """

    def __init__(self, controller, failing=(), fail_once=(), terminate_at=None, servo_end_code=0,
                 servo_end_stops=True, move_rate_deg_s=40.0):
        self.controller, self.failing, self.fail_once = controller, set(failing), set(fail_once)
        self.terminate_at, self.closed, self.servo_started, self.servo_end_calls = terminate_at, False, False, 0
        self.servo_end_code, self.servo_end_stops, self.move_rate_deg_s = servo_end_code, servo_end_stops, move_rate_deg_s
        self.calls = []

    def names(self):
        return [call[0] for call in self.calls]

    def _maybe_fail(self, name):
        if name in self.failing or name in self.fail_once:
            self.fail_once.discard(name)
            raise http.client.CannotSendRequest("Request-sent")

    def SetToolCoord(self, *args):
        self.calls.append(("SetToolCoord",))
        return 0

    def SetSpeed(self, speed):
        self.calls.append(("SetSpeed", speed))
        return 0

    def Mode(self, state):
        self.calls.append(("Mode", state))
        self.controller.robot_mode = state
        return 0

    def RobotEnable(self, state):
        self.calls.append(("RobotEnable", state))
        self.controller.enable_state = state
        return 0

    def MoveJ(self, joints, tool, user, desc_pos=None, vel=20.0, acc=0.0, ovl=100.0, exaxis_pos=None,
              blendT=-1.0, offset_flag=0, offset_pos=None):
        self.calls.append(("MoveJ", list(joints), vel, blendT))
        if blendT < 0:
            self.controller.q = list(joints)
        else:
            self.controller.move_to(joints, self.move_rate_deg_s)
        return 0

    def StopMotion(self):
        self.calls.append(("StopMotion",))
        self.controller.halt()
        return 0

    def ServoMoveStart(self, cmdType):
        self.calls.append(("ServoMoveStart",))
        self.servo_started = True
        self.controller.robot_state = 2
        return 0

    def ServoJ(self, joints, axis_pos, cmdT, id, cmdType):
        if id == self.terminate_at:
            from fr5lab.experiments.kinematics import run as kinematics_run

            raise kinematics_run.Terminated("收到 SIGTERM，实验被停止")
        self.calls.append(("ServoJ", id, list(joints)))
        self.controller.servo_to(list(joints), cmdT)
        return 0

    def ServoMoveEnd(self, cmdType):
        self.calls.append(("ServoMoveEnd",))
        self.servo_end_calls += 1
        self._maybe_fail("ServoMoveEnd")
        if self.servo_end_code == 0 and self.servo_end_stops:
            self.controller.robot_state = 1
            self.controller.qd = [0.0] * 6
        return self.servo_end_code

    def GetActualJointPosDegree(self):
        self._maybe_fail("GetActualJointPosDegree")
        return 0, list(self.controller.q)

    def CloseRPC(self):
        self.calls.append(("CloseRPC",))
        self.closed = True
