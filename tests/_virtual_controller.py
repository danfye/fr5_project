"""A virtual FR5 controller for the tests: the 20004 stream on a local port and the XMLRPC calls.

``VirtualController`` serves 20004 frames every 8 ms to one client; ``VirtualArm`` answers the
XMLRPC calls the CLI runner (fr5lab.experiments.kinematics.run) and the desk motion layer
(fr5desk.motion) make, and moves the virtual joints. ``CommandServer`` puts a virtual arm behind
a real XMLRPC port on 127.0.0.1, for tests of the vendor SDK's transport.
"""

import http.client
import math
import socket
import threading
import time
import xmlrpc.client
from collections import defaultdict, deque
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

try:
    from akai_fr_xmlrpc.state import RobotStatePkg
except ImportError:  # pragma: no cover - the SDK is part of every environment file
    RobotStatePkg = None

if RobotStatePkg is not None:
    from fr5lab.robot.state import PAYLOAD_BYTES, frame_checksum

# Station settings and a freshness limit for tests of whole experiments. On a busy machine this process, the
# virtual controller or a page drawn in software pauses for longer than the arm's own limits (200 ms without
# the page, 100 ms without a frame), and the run then stops, as it should. Those limits have tests of their
# own (test_desk_motion.py).
PATIENT_STATION = """
[motion]
beat_timeout_ms = 1000
"""
PATIENT_FRAME_S = 1.0

# A ServoJ point is reached this long after it came, and the next ones follow at their own period: points that
# come unevenly, as they do on a busy machine, still make a smooth motion. The real arm lags by about 70 ms.
SERVO_LAG_S = 0.05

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
        if isinstance(value, (list, tuple)):
            getattr(pkg, name)[:] = value
        else:
            setattr(pkg, name, value)
    raw = bytearray(bytes(pkg))
    raw[-2:] = frame_checksum(raw[:-2]).to_bytes(2, "little")
    return bytes(raw)


def patient_frames():
    """A patch (start, stop) that lets the newest 20004 frame be PATIENT_FRAME_S old."""
    from fr5lab.robot import arm

    return mock.patch.object(arm, "FRESH_FRAME_S", PATIENT_FRAME_S)


class VirtualController:
    """Streams 20004 frames every 8 ms; the joints follow the ServoJ points, SERVO_LAG_S late, or a non-blocking MoveJ.

    ``servoJCmdNum`` counts every ServoJ received since power-up (-1 before the first) and is
    not reset between servo sessions, like the real controller; ``start_id`` is its value
    when the run starts. With ``silent_after_id`` the stream stops (connection left open) once
    the ServoJ with that index in this run arrives.

    ``robot_state``, ``robot_mode``, ``enable_state``, ``main_code``, ``sub_code`` and ``estop`` go
    into every frame and may be set by a test. ``pause_stream()`` stops the frames with the
    connection left open (a 20004 stall) until ``resume_stream()``. ``move_to`` moves the joints
    toward a target at a joint rate, with robot_state 2 until they arrive or ``halt()`` is called;
    with ``state_word`` set the frames carry that robot_state whatever the joints do. A client that
    went away is followed by the next one, like the real controller. ``sensor`` is the force sensor
    (tests/_virtual_sensor.py) or None. ``address`` is where it listens, by default a free port on 127.0.0.1.
    """

    def __init__(self, silent_after_id=None, start_id=-1, q=None, address=("127.0.0.1", 0)):
        self.q, self.silent_after_id = list(Q_START if q is None else q), silent_after_id
        self.qd = [0.0] * 6     # reported as actual_qd: the commanded rate while ServoJ or MoveJ moves the joints
        self.start_id = self.last_id = start_id
        self.robot_state, self.robot_mode, self.enable_state = 1, 0, 1
        self.main_code = self.sub_code = self.estop = 0
        self.state_word = None
        self.sensor = None
        self.lock = threading.Lock()
        self._target, self._rate_deg_s = None, 0.0
        self._points = deque()  # (time, joints) still ahead of the arm, the first one just left behind
        self.streaming = threading.Event()
        self.streaming.set()
        self.closed = threading.Event()
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(address)
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        start = time.monotonic()
        while not self.closed.is_set():
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            self._conn = conn
            self._stream(conn, start)

    def _stream(self, conn, start):
        count = 0
        try:
            with conn:
                while not self.closed.is_set():
                    if self.silent_after_id is not None and self.last_id - self.start_id - 1 >= self.silent_after_id:
                        self.closed.wait()
                        break
                    self._step_move(FRAME_PERIOD_S)
                    now = time.monotonic()
                    self._follow(now)
                    if self.streaming.is_set():
                        stamp = T0 + timedelta(milliseconds=int((now - start) * 1000))
                        conn.sendall(self._frame(count, stamp))
                        count += 1
                    time.sleep(FRAME_PERIOD_S)
        except OSError:
            pass

    def _frame(self, count, stamp):
        with self.lock:
            felt = {} if self.sensor is None else self.sensor.fields(self.q)
            return make_frame(count, stamp, self.q, qd=self.qd, **felt, servoj=self.last_id,
                              robot_state=self.robot_state if self.state_word is None else self.state_word,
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

    def _follow(self, now):
        """The joints between the two ServoJ points around ``now``."""
        with self.lock:
            if not self._points:
                return
            while len(self._points) > 1 and self._points[1][0] <= now:
                self._points.popleft()
            left, joints = self._points[0]
            if len(self._points) == 1:      # the last point: the arm stands there
                self.q, self.qd = list(joints), [0.0] * 6
                self._points.clear()
            elif now > left:
                then, ahead = self._points[1]
                self.qd = [(new - old) / (then - left) for new, old in zip(ahead, joints)]
                self.q = [old + rate * (now - left) for old, rate in zip(joints, self.qd)]

    def move_to(self, target, rate_deg_s):
        with self.lock:
            self._points.clear()
            self._target, self._rate_deg_s, self.robot_state = list(target), rate_deg_s, 2

    def halt(self):
        with self.lock:
            self._points.clear()
            self._target, self.robot_state, self.qd = None, 1, [0.0] * 6

    def keep_turning(self, qd):
        """Report these rates, whatever the last points say, until halt()."""
        with self.lock:
            self._points.clear()
            self.qd = list(qd)

    def servo_to(self, joints, period_s):
        with self.lock:
            now = time.monotonic()
            if not self._points:
                self._points.append((now + SERVO_LAG_S - period_s, list(self.q)))
            self._points.append((max(now, self._points[-1][0] + period_s), list(joints)))
            self.last_id += 1

    def pause_stream(self):
        self.streaming.clear()

    def resume_stream(self):
        self.streaming.set()

    def drop_client(self):
        """Close the 20004 connection; the next client is served."""
        self._conn.shutdown(socket.SHUT_RDWR)

    def close(self):
        self.closed.set()
        try:
            self.listener.shutdown(socket.SHUT_RDWR)    # wakes accept()
        except OSError:
            pass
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

    ``stops`` says what the next StopMotion calls do, one entry each, and ``stop_default`` what all
    later ones do: ``"ok"`` halts the arm, an int is returned as the error code without halting,
    ``"ignored"`` returns 0 without halting, ``"lost"`` waits for the SDK's timeout and raises.
    ``move_reply_lost`` makes MoveJ raise after the SDK's timeout, ``move_reply_s`` holds its reply back;
    the arm starts ``move_delay_s`` after the call, or never when that is None.
    """

    def __init__(self, controller, failing=(), fail_once=(), terminate_at=None, servo_end_code=0,
                 servo_end_stops=True, move_rate_deg_s=40.0):
        self.controller, self.failing, self.fail_once = controller, set(failing), set(fail_once)
        self.terminate_at, self.closed, self.servo_started, self.servo_end_calls = terminate_at, False, False, 0
        self.servo_end_code, self.servo_end_stops, self.move_rate_deg_s = servo_end_code, servo_end_stops, move_rate_deg_s
        self.calls = []
        self.stops, self.stop_default = deque(), "ok"
        self.move_reply_lost, self.move_reply_s, self.move_delay_s = False, 0.0, 0.0
        self.is_connect = True

    def names(self):
        return [call[0] for call in self.calls]

    def _maybe_fail(self, name):
        if name in self.failing or name in self.fail_once:
            self.fail_once.discard(name)
            raise http.client.CannotSendRequest("Request-sent")

    @staticmethod
    def _lose_reply(name):
        """What the SDK does when the controller never answers: wait for its timeout, then raise."""
        from akai_fr_xmlrpc import RobotError, connection

        limit = connection.XMLRPC_BLOCKING_TIMEOUT_S if name == "MoveJ" else connection.XMLRPC_TIMEOUT_S
        time.sleep(limit)
        raise RobotError(f"XML-RPC {name} 在 {limit} s 内没有应答: timed out")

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
        elif self.move_delay_s:
            timer = threading.Timer(self.move_delay_s, self.controller.move_to, (joints, self.move_rate_deg_s))
            timer.daemon = True
            timer.start()
        elif self.move_delay_s is not None:
            self.controller.move_to(joints, self.move_rate_deg_s)
        if self.move_reply_lost:
            self._lose_reply("MoveJ")
        time.sleep(self.move_reply_s)
        return 0

    def GetForwardKin(self, joints):
        self.calls.append(("GetForwardKin",))
        return 0, [100.0, 0.0, 400.0, 180.0, 0.0, 0.0]

    def FT_GetConfig(self):
        self.calls.append(("FT_GetConfig",))
        return 0, list(self.controller.sensor.config)

    def StopMotion(self):
        self.calls.append(("StopMotion",))
        what = self.stops.popleft() if self.stops else self.stop_default
        if what == "lost":
            self._lose_reply("StopMotion")
        if what == "ok":
            self.controller.halt()
        return what if isinstance(what, int) else 0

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
            self.controller.robot_state = 1         # the joints still go on to the last points
        return self.servo_end_code

    def GetActualJointPosDegree(self):
        self._maybe_fail("GetActualJointPosDegree")
        return 0, list(self.controller.q)

    def CloseRPC(self):
        self.calls.append(("CloseRPC",))
        self.closed = True


class CommandServer:
    """XMLRPC on 127.0.0.1 the way the controller speaks it, answered by a VirtualArm.

    ``script[method]`` holds what the next requests of that method meet, one entry each: ``"ok"``,
    an int (that error code, nothing done), ``"drop"`` (done, then the connection closes without a
    reply) or ``"hang"`` (nothing done, no reply until ``hang_s`` later). ``received`` counts every
    request that reached the server; ``delay_s[method]`` holds an answer back. ``stop()`` closes the
    port and every open connection, so further calls are refused; ``start()`` opens it again.
    ``address`` is where it listens, by default a free port on 127.0.0.1.
    """

    def __init__(self, arm, hang_s=3.0, address=("127.0.0.1", 0)):
        self.arm, self.hang_s = arm, hang_s
        self.script, self.delay_s, self.received = defaultdict(deque), {}, []
        (self.host, self.port), self._server, self._open = address, None, set()
        self.start()

    def start(self):
        owner = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"       # keep-alive, as the controller does

            def setup(self):
                super().setup()
                owner._open.add(self.connection)

            def do_POST(self):
                args, method = xmlrpc.client.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.received.append(method)
                time.sleep(owner.delay_s.get(method, 0.0))
                script = owner.script[method]
                what = script.popleft() if script else "ok"
                if what == "hang":
                    time.sleep(owner.hang_s)
                    self.close_connection = True
                    return
                result = what if isinstance(what, int) else owner._answer(method, args)
                if what == "drop":
                    self.close_connection = True
                    return
                body = xmlrpc.client.dumps((result,), methodresponse=True).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/xml")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

            def handle_error(self, request, client_address):
                pass        # a client that gave up waiting

        self._server = Server((self.host, self.port), Handler)
        self.port = self._server.server_address[1]
        threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def _answer(self, method, args):
        arm = self.arm
        if method == "GetControllerIP":
            return [0, self.host]
        if method == "GetForwardKin":
            return [0, *arm.GetForwardKin(args[0])[1]]
        if method == "FT_GetConfig":
            return [0, *arm.FT_GetConfig()[1]]
        if method == "MoveJ":
            joints, pose, tool, user, vel, acc, ovl, exaxis, blend, flag, offset = args
            return arm.MoveJ(joints, tool, user, pose, vel, acc, ovl, exaxis, blend, flag, offset)
        return getattr(arm, method)(*args)

    def stop(self):
        self._server.shutdown()
        self._server.server_close()
        for connection in list(self._open):
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._open.clear()
