"""fr5desk.motion against the virtual controller: the stop ramps, hold-to-run and every stop cause.

The ramp tests check conditions A and B at every point k. The motion tests run short cycloids
(J1 +3° in 0.4 s) on tests/_virtual_controller.py; nothing here talks to a real arm.
"""

import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from _support import REPO_ROOT
from _virtual_controller import RobotStatePkg, VirtualArm, VirtualController

from fr5lab.robot import config as robot_config
from fr5lab.trajectory import (
    SAMPLE_PERIOD_S,
    JointTrajectory,
    cycloidal_trajectory,
    load_angles,
    plan_stop_ramp,
    plan_stop_ramps,
    validate_angles,
    validate_servo_steps,
)

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

if RobotStatePkg is not None:
    from fr5desk import motion as desk_motion
    from fr5desk.motion import Motion, MotionError, MotionSettings
    from fr5lab.robot.state import StateReader

START = [6.545, -59.43, 35.74, -67.68, -85.87, -136.24]
MAX_RATE = robot_config.MAX_SERVO_RATE_DEG_S
MAX_ACCEL = robot_config.MAX_SERVO_ACCEL_DEG_S2
STOP_ACCEL = 500.0
RAMP_MIN_S = 0.1


def wait_until(condition, timeout_s=3.0):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.005)
    return False


class StopRampTest(unittest.TestCase):
    CONDITIONS = {"A": ([15.0, 0, 0, 0, 0, 0], 2.0), "B": ([0, -15.0, 15.0, 0, 0, 0], 2.0)}

    def test_every_ramp_of_conditions_a_and_b(self):
        dt = SAMPLE_PERIOD_S
        for name, (delta, duration) in self.CONDITIONS.items():
            with self.subTest(condition=name):
                trajectory = cycloidal_trajectory(START, delta, duration)
                ramps = plan_stop_ramps(trajectory, STOP_ACCEL, RAMP_MIN_S, MAX_RATE, MAX_ACCEL)
                self.assertEqual([ramp.k for ramp in ramps], list(range(len(trajectory.q_deg))))
                for k, ramp in enumerate(ramps):
                    q_k, qd_k = trajectory.q_deg[k], trajectory.qd_deg_s[k]
                    validate_servo_steps(np.concatenate([trajectory.q_deg[:k], ramp.q_deg]), MAX_RATE, MAX_ACCEL)
                    validate_angles(ramp.q_deg)
                    self.assertGreaterEqual(ramp.duration_s, RAMP_MIN_S)
                    self.assertLessEqual(ramp.peak_decel_deg_s2, STOP_ACCEL)
                    rates = np.diff(ramp.q_deg, axis=0) / dt
                    decel = np.diff(ramp.q_deg, n=2, axis=0) / dt**2
                    self.assertLessEqual(np.abs(decel).max(), STOP_ACCEL + 1e-6)
                    # Continuous velocity: the ramp starts at q_k moving at q̇_k and ends at rest q̇_k·T/2 further.
                    np.testing.assert_allclose(ramp.q_deg[0], q_k)
                    np.testing.assert_allclose(rates[0], qd_k, atol=STOP_ACCEL * dt)
                    if k > 0:
                        last_step = (q_k - trajectory.q_deg[k - 1]) / dt
                        np.testing.assert_allclose(rates[0], last_step, atol=MAX_ACCEL * dt)
                    self.assertLessEqual(np.abs(rates[-1]).max(), 0.01 * np.abs(qd_k).max() + 1e-12)
                    np.testing.assert_allclose(ramp.q_deg[-1] - q_k, qd_k * ramp.duration_s / 2, atol=1e-9)

    def test_ramp_near_a_soft_limit_is_shortened(self):
        start = [0.0, -60.0, 150.0, 0.0, 20.0, 0.0]
        trajectory = cycloidal_trajectory(start, [0, 0, 9.9, 0, 0, 0], 0.4)
        ramps = plan_stop_ramps(trajectory, STOP_ACCEL, RAMP_MIN_S, MAX_RATE, MAX_ACCEL)
        shortened = [ramp for ramp in ramps if ramp.duration_s < RAMP_MIN_S - 1e-9]
        self.assertTrue(shortened)
        for ramp in ramps:
            self.assertLessEqual(ramp.q_deg[:, 2].max(), 160.0)
            self.assertLessEqual(ramp.peak_decel_deg_s2, MAX_ACCEL)

    def test_ramp_that_cannot_stop_inside_the_limits_is_refused(self):
        q = np.tile(START, (3, 1))
        q[:, 2] = 160.0
        qd = np.zeros((3, 6))
        qd[:, 2] = 10.0
        trajectory = JointTrajectory(q, qd, np.zeros((3, 6)))
        with self.assertRaisesRegex(ValueError, "第 2 个轨迹点处的停止斜坡"):
            plan_stop_ramp(trajectory, 1, STOP_ACCEL, RAMP_MIN_S, MAX_RATE, MAX_ACCEL)


class _Beat:
    """Calls ``beat`` every ``period_s`` until stopped; ``pause()`` holds it back."""

    def __init__(self, beat, period_s):
        self.beat, self.period_s = beat, period_s
        self.running, self.done = threading.Event(), threading.Event()
        self.running.set()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        while not self.done.is_set():
            if self.running.is_set():
                self.beat()
            time.sleep(self.period_s)

    def pause(self):
        self.running.clear()

    def stop(self):
        self.done.set()
        self.thread.join()


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class MotionTest(unittest.TestCase):
    DELTA = [3.0, 0, 0, 0, 0, 0]
    DURATION_S = 0.4

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name) / "run"
        self.trajectory = cycloidal_trajectory(START, self.DELTA, self.DURATION_S)
        self.records, self.finished = [], threading.Event()

    def on_finished(self, record):
        self.records.append(record)
        self.finished.set()

    def start_motion(self, q=None, shell_attached=False, keep_frames=None, **arm_options):
        controller = VirtualController(q=START if q is None else q)
        self.addCleanup(controller.close)
        arm = VirtualArm(controller, **arm_options)
        settings = MotionSettings(robot_ip="127.0.0.1", robot_enabled=True, shell_attached=shell_attached)
        self.readers = []

        def reader_factory(ip):
            self.readers.append(StateReader(ip, controller.port, timeout_s=1.0, keep_frames=keep_frames))
            return self.readers[-1]

        motion = Motion(settings, reader_factory=reader_factory, connect=lambda ip: arm)
        self.addCleanup(motion.close)
        motion.start()
        self.assertTrue(wait_until(lambda: motion.status()["reader"]["ok"]), motion.status())
        if shell_attached:
            self.shell = self.beat(motion.shell_beat, 0.05)
        return controller, arm, motion

    def beat(self, call, period_s):
        beat = _Beat(call, period_s)
        self.addCleanup(beat.stop)
        return beat

    def press(self, motion):
        """Press the run button and keep the page heartbeat going, as the page does while held."""
        motion.hold(True)
        return self.beat(motion.page_beat, 0.03)

    def prepare_and_arm(self, motion, phase="trajectory"):
        ready = motion.prepare()
        self.assertEqual(ready, {"connected": True, "reasons": [], "needs_enable": False, "needs_auto": False})
        motion.arm(phase, self.trajectory, self.run_dir if phase == "trajectory" else None, self.on_finished)

    def record(self, timeout_s=5.0):
        self.assertTrue(self.finished.wait(timeout_s), "the run did not finish")
        return self.records[-1]

    def run_until_stopped(self, cause, after_points=15, **options):
        """Start a trajectory run, apply ``cause(controller, motion, page_beat)`` mid-run, return the record."""
        controller, arm, motion = self.start_motion(**options)
        self.prepare_and_arm(motion)
        page_beat = self.press(motion)
        self.assertTrue(wait_until(lambda: arm.names().count("ServoJ") >= after_points))
        cause(controller, motion, page_beat)
        return self.record(), arm, motion

    def assert_ramp_then_servo_end(self, record, arm, reason):
        self.assertEqual(record.outcome, "interrupted")
        self.assertIn(reason, record.reason)
        stop = record.stop
        k = stop["k"]
        self.assertGreater(k, 0)
        self.assertLess(k, len(self.trajectory.q_deg))
        ramp = plan_stop_ramp(self.trajectory, k, STOP_ACCEL, RAMP_MIN_S, MAX_RATE, MAX_ACCEL)
        servo = [call for call in arm.calls if call[0] == "ServoJ"]
        # The points before k, then the ramp from k on with continuing ids, then nothing more.
        self.assertEqual([call[1] for call in servo], list(range(k + len(ramp.q_deg))))
        np.testing.assert_allclose([call[2] for call in servo[:k]], self.trajectory.q_deg[:k])
        np.testing.assert_allclose([call[2] for call in servo[k:]], ramp.q_deg)
        names = arm.names()
        end = names.index("ServoMoveEnd")
        self.assertEqual(names[end - 1], "ServoJ")
        self.assertNotIn("ServoJ", names[end:])
        self.assertEqual(stop["ramp_points"], len(ramp.q_deg))
        self.assertAlmostEqual(stop["ramp_duration_s"], round(ramp.duration_s, 3))
        self.assertLessEqual(stop["peak_decel_deg_s2"], STOP_ACCEL)
        self.assertEqual(len(stop["final_q_deg"]), 6)
        saved = json.loads((self.run_dir / "stop.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["reason"], record.reason)
        self.assertEqual(saved["k"], k)
        for name in ("actual_state_20004.csv", "trajectory.txt", "metadata.txt"):
            self.assertTrue((self.run_dir / name).exists(), name)
        return stop

    # (b) arming and the run button

    def test_no_motion_before_arming_or_from_a_hold_that_was_down_at_arming(self):
        _, arm, motion = self.start_motion()
        motion_calls = {"MoveJ", "StopMotion", "ServoMoveStart", "ServoJ"}
        self.assertEqual(motion.prepare()["reasons"], [])
        beat = self.press(motion)  # not armed yet
        time.sleep(0.2)
        self.assertFalse(motion_calls & set(arm.names()))
        self.assertIsNone(motion.status()["armed"])
        # Still held while arming: this hold must not start the run.
        motion.arm("trajectory", self.trajectory, self.run_dir, self.on_finished)
        time.sleep(0.3)
        self.assertFalse(motion_calls & set(arm.names()))
        status = motion.status()
        self.assertEqual((status["armed"], status["moving"]), ("trajectory", False))
        motion.hold(False)
        beat.pause()
        time.sleep(0.05)
        self.press(motion)
        record = self.record()
        self.assertEqual(record.outcome, "completed")

    def test_arming_needs_prepare_and_the_start_pose(self):
        _, _, motion = self.start_motion(q=np.add(START, [0, 0, 2.0, 0, 0, 0]).tolist())
        with self.assertRaisesRegex(MotionError, "请先点「连接机械臂」"):
            motion.arm("trajectory", self.trajectory, self.run_dir, self.on_finished)
        motion.prepare()
        with self.assertRaisesRegex(MotionError, "轨迹起点.*J3"):
            motion.arm("trajectory", self.trajectory, self.run_dir, self.on_finished)
        self.assertIsNone(motion.status()["armed"])

    def test_a_disarm_or_reconnect_during_arming_cancels_it(self):
        """A step change or page reload while arm() still runs must not leave the job armed."""
        _, arm, motion = self.start_motion()
        self.assertEqual(motion.prepare()["reasons"], [])
        configure = motion._configure
        configuring = threading.Event()

        def slow_configure(connection):     # stands in for the XMLRPC round trips of a real arm()
            configuring.set()
            time.sleep(0.3)
            configure(connection)

        motion._configure = slow_configure
        for cancel in (motion.disarm, motion.control_closed, motion.disconnect):
            with self.subTest(cancel=cancel.__name__):
                configuring.clear()
                errors = []

                def arming():
                    try:
                        motion.arm("trajectory", self.trajectory, self.run_dir, self.on_finished)
                    except MotionError as error:
                        errors.append(str(error))

                worker = threading.Thread(target=arming)
                worker.start()
                self.assertTrue(configuring.wait(3.0))
                cancel()
                worker.join(5.0)
                self.assertEqual(len(errors), 1)
                self.assertIn("操作已取消", errors[0])
                self.assertIsNone(motion.status()["armed"])
                beat = self.press(motion)
                time.sleep(0.3)
                motion.hold(False)
                beat.pause()
                self.assertNotIn("ServoJ", arm.names())
                if cancel == motion.disconnect:     # disconnecting restored manual mode and disabled
                    self.assertEqual(motion.prepare()["reasons"], [])
                    motion.enable_auto()
        motion._configure = configure
        self.prepare_and_arm(motion)        # arming again afterwards works
        self.assertEqual(motion.status()["armed"], "trajectory")

    # (e) a complete run

    def test_complete_run_writes_the_run_files(self):
        _, arm, motion = self.start_motion()
        self.prepare_and_arm(motion)
        self.press(motion)
        self.assertTrue(wait_until(lambda: motion.status()["moving"]))
        record = self.record()
        points = len(self.trajectory.q_deg)
        self.assertEqual(record.outcome, "completed")
        self.assertIsNone(record.stop)
        self.assertEqual(len(record.send_times), points)
        self.assertIsNotNone(record.origin)
        self.assertEqual(int(record.frames[-1].pkg.servoJCmdNum) - int(record.origin.pkg.servoJCmdNum), points)
        names = arm.names()
        self.assertEqual(names.count("ServoJ"), points)
        self.assertEqual(names.count("ServoMoveEnd"), 1)
        self.assertNotIn("StopMotion", names)
        self.assertNotIn("ServoJ", names[names.index("ServoMoveEnd"):])
        self.assertFalse((self.run_dir / "stop.json").exists())
        self.assertTrue((self.run_dir / "actual_state_20004.csv").exists())
        np.testing.assert_allclose(load_angles(self.run_dir / "trajectory.txt"), self.trajectory.q_deg, atol=1e-6)
        self.assertIn("结果: completed", (self.run_dir / "metadata.txt").read_text(encoding="utf-8"))
        status = motion.status()
        self.assertEqual((status["armed"], status["moving"], status["phase"]), (None, False, "idle"))
        live = motion.take_live()
        self.assertGreater(len(live["t"]), points * 0.5)
        self.assertEqual(len(live["q_deg"][0]), 6)
        self.assertEqual(motion.take_live()["t"], [])

    def test_an_open_reader_keeps_a_bounded_history(self):
        """The reader stays open for the whole real-arm step, so old 20004 frames must be dropped."""
        default = Motion(MotionSettings(robot_ip="127.0.0.1", robot_enabled=True))._reader_factory("127.0.0.1")
        self.assertEqual(default.keep_frames, desk_motion.KEEP_FRAMES)
        keep = 200
        _, _, motion = self.start_motion(keep_frames=keep)
        self.prepare_and_arm(motion)
        self.press(motion)
        self.assertEqual(self.record().outcome, "completed")
        reader = self.readers[-1]
        end = reader.mark()
        self.assertTrue(wait_until(lambda: reader.mark() > end + keep * 1.25, timeout_s=10.0))
        self.assertLessEqual(len(reader.frames()), keep + keep // 10)
        # The run's live samples were never taken and are gone: the live view is empty, not an error.
        self.assertEqual(motion.take_live()["t"], [])
        self.assertTrue(motion.status()["reader"]["ok"])

    # (c) every stop cause: ramp, then ServoMoveEnd, then no ServoJ

    def test_release_stops_with_the_ramp(self):
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: motion.hold(False))
        stop = self.assert_ramp_then_servo_end(record, arm, "松开运行按钮")
        self.assertIsNotNone(stop["release_to_ramp_ms"])
        self.assertLess(stop["release_to_ramp_ms"], 100.0)
        self.assertFalse(stop["stop_motion_used"])
        self.assertEqual(stop["servo_move_end"], 0)

    def test_page_heartbeat_timeout_stops(self):
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: beat.pause())
        stop = self.assert_ramp_then_servo_end(record, arm, "软件界面没有响应")
        self.assertIsNone(stop["release_to_ramp_ms"])

    def test_shell_heartbeat_timeout_stops(self):
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: self.shell.pause(),
                                                shell_attached=True)
        self.assert_ramp_then_servo_end(record, arm, "软件窗口没有响应")

    def test_shell_eof_stops(self):
        record, arm, motion = self.run_until_stopped(lambda controller, motion, beat: motion.shell_event("eof"))
        self.assert_ramp_then_servo_end(record, arm, "软件窗口异常关闭")
        self.assertIsNone(motion.status()["armed"])

    def test_window_blur_stops(self):
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: motion.shell_event("blur"))
        self.assert_ramp_then_servo_end(record, arm, "窗口失去焦点")

    def test_control_connection_closed_stops(self):
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: motion.control_closed())
        self.assert_ramp_then_servo_end(record, arm, "控制连接断开")

    def test_20004_stall_stops_and_falls_back_to_stop_motion(self):
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: controller.pause_stream())
        stop = self.assert_ramp_then_servo_end(record, arm, "实时数据中断")
        # Without fresh frames the stop cannot be confirmed, so StopMotion follows ServoMoveEnd.
        self.assertTrue(stop["stop_motion_used"])
        names = arm.names()
        self.assertIn("StopMotion", names[names.index("ServoMoveEnd"):])

    def test_fault_code_stops(self):
        def fault(controller, motion, beat):
            controller.main_code, controller.sub_code = 1, 149

        record, arm, _ = self.run_until_stopped(fault)
        self.assert_ramp_then_servo_end(record, arm, "故障代码 1-149")

    def test_emergency_stop_stops(self):
        def estop(controller, motion, beat):
            controller.estop = 1

        record, arm, _ = self.run_until_stopped(estop)
        self.assert_ramp_then_servo_end(record, arm, "急停已按下")

    def test_disarm_while_moving_stops(self):
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: motion.disarm())
        self.assert_ramp_then_servo_end(record, arm, "已取消运行")

    # (d) ServoMoveEnd failing, or the arm not reporting stopped

    def test_servo_end_failure_calls_stop_motion(self):
        for options in ({"failing": ("ServoMoveEnd",)}, {"servo_end_code": 14}):
            with self.subTest(**options):
                self.finished.clear()
                record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: motion.hold(False),
                                                        **options)
                stop = self.assert_ramp_then_servo_end(record, arm, "松开运行按钮")
                self.assertTrue(stop["stop_motion_used"])
                names = arm.names()
                end = names.index("ServoMoveEnd")
                self.assertEqual(names[end:end + 3], ["ServoMoveEnd", "ServoMoveEnd", "StopMotion"])

    def test_arm_still_running_after_servo_end_gets_stop_motion(self):
        started = time.monotonic()
        record, arm, _ = self.run_until_stopped(lambda controller, motion, beat: motion.hold(False),
                                                servo_end_stops=False)
        stop = self.assert_ramp_then_servo_end(record, arm, "松开运行按钮")
        self.assertTrue(stop["stop_motion_used"])
        self.assertEqual(stop["servo_move_end"], 0)
        self.assertIsNotNone(stop["robot_stopped_s"])
        self.assertGreaterEqual(stop["robot_stopped_s"], 0.5)
        self.assertLess(time.monotonic() - started, 4.0)

    # (f) MoveJ to the start

    def test_start_phase_release_stops_and_a_new_press_resends_the_movej(self):
        off_start = np.add(START, [4.0, 0, 0, 0, 0, 0]).tolist()
        controller, arm, motion = self.start_motion(q=off_start, move_rate_deg_s=8.0)
        self.prepare_and_arm(motion, phase="start")
        beat = self.press(motion)
        self.assertTrue(wait_until(lambda: "MoveJ" in arm.names()))
        self.assertTrue(wait_until(lambda: motion.status()["phase"] == "moving_to_start"))
        time.sleep(0.15)
        motion.hold(False)
        beat.pause()
        self.assertTrue(wait_until(lambda: "StopMotion" in arm.names()))
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))
        time.sleep(0.1)
        self.assertGreater(abs(controller.q[0] - START[0]), 0.5)  # halted on the way
        self.assertEqual(motion.status()["armed"], "start")
        self.assertFalse(self.finished.is_set())
        self.press(motion)
        record = self.record()
        self.assertEqual((record.phase, record.outcome), ("start", "completed"))
        moves = [call for call in arm.calls if call[0] == "MoveJ"]
        self.assertEqual(len(moves), 2)
        for move in moves:
            np.testing.assert_allclose(move[1], START)
            self.assertEqual((move[2], move[3]), (motion.settings.move_speed, 0.0))
        self.assertNotIn("ServoJ", arm.names())
        self.assertEqual(motion.status()["phase"], "at_start")
        # Still held after arriving: the trajectory needs a new press.
        motion.arm("trajectory", self.trajectory, self.run_dir, self.on_finished)
        time.sleep(0.2)
        self.assertNotIn("ServoMoveStart", arm.names())

    def test_start_movej_waits_at_most_a_few_seconds_for_its_reply(self):
        """The vendor transport waits 600 s for Move* replies; the desk's non-blocking MoveJ gets 5 s."""
        from akai_fr_xmlrpc import connection

        _, arm, motion = self.start_motion(q=np.add(START, [1.0, 0, 0, 0, 0, 0]).tolist())
        timeouts, move = [], arm.MoveJ

        def recording_move(*args, **kwargs):
            timeouts.append(connection.XMLRPC_BLOCKING_TIMEOUT_S)
            return move(*args, **kwargs)

        arm.MoveJ = recording_move
        self.prepare_and_arm(motion, phase="start")
        self.press(motion)
        self.assertEqual(self.record().outcome, "completed")
        self.assertEqual(timeouts, [5.0])
        self.assertEqual(connection.XMLRPC_BLOCKING_TIMEOUT_S, 600.0)

    def test_a_start_movej_without_reply_is_followed_by_stop_motion(self):
        """The controller may have accepted a MoveJ whose reply timed out: stop it."""
        _, arm, motion = self.start_motion(q=np.add(START, [1.0, 0, 0, 0, 0, 0]).tolist())

        def lost_reply(*args, **kwargs):
            raise TimeoutError("timed out")

        arm.MoveJ = lost_reply
        self.prepare_and_arm(motion, phase="start")
        self.press(motion)
        record = self.record()
        self.assertEqual(record.outcome, "failed")
        self.assertIn("TimeoutError", record.reason)
        self.assertIn("StopMotion", arm.names())

    def test_start_phase_ends_when_the_control_connection_closes(self):
        controller, arm, motion = self.start_motion(q=np.add(START, [4.0, 0, 0, 0, 0, 0]).tolist(),
                                                    move_rate_deg_s=8.0)
        self.prepare_and_arm(motion, phase="start")
        self.press(motion)
        self.assertTrue(wait_until(lambda: motion.status()["moving"]))
        motion.control_closed()
        record = self.record()
        self.assertEqual((record.phase, record.outcome, record.reason), ("start", "interrupted", "控制连接断开"))
        self.assertTrue(record.stop["stop_motion_used"])
        self.assertIn("StopMotion", arm.names())
        self.assertIsNone(motion.status()["armed"])

    def test_emergency_stop_says_whether_the_controller_took_it(self):
        """The shell tells people to press the red button unless StopMotion was accepted."""
        arm = SimpleNamespace(ServoMoveEnd=lambda cmdType: 0, StopMotion=lambda: 0, CloseRPC=lambda: None)
        with mock.patch.object(desk_motion.robot_arm, "connect", return_value=arm):
            self.assertEqual(desk_motion.emergency_stop("127.0.0.1"), (True, "ServoMoveEnd 返回 0；StopMotion 返回 0"))
            arm.StopMotion = lambda: 14
            self.assertFalse(desk_motion.emergency_stop("127.0.0.1")[0])
        with mock.patch.object(desk_motion.robot_arm, "connect", side_effect=ConnectionRefusedError(111, "refused")):
            self.assertFalse(desk_motion.emergency_stop("127.0.0.1")[0])

    # Enable, auto mode and exit

    def test_enable_auto_and_restore_manual_on_close(self):
        controller, arm, motion = self.start_motion()
        controller.enable_state, controller.robot_mode = 0, 1
        time.sleep(0.05)
        self.assertEqual(motion.prepare(), {"connected": True, "reasons": [], "needs_enable": True,
                                            "needs_auto": True})
        self.assertEqual(motion.enable_auto()["reasons"], [])
        self.assertEqual(arm.names()[:2], ["RobotEnable", "Mode"])
        status = motion.status()
        self.assertEqual((status["enabled"], status["mode"], status["connected"]), (True, 0, True))
        motion.close()
        self.assertEqual(arm.names()[-4:], ["ServoMoveEnd", "Mode", "RobotEnable", "CloseRPC"])
        self.assertEqual((controller.robot_mode, controller.enable_state), (1, 0))


if __name__ == "__main__":
    unittest.main()
