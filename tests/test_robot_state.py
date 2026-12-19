"""fr5lab.robot without the arm: 20004 framing, the reader over a local socket,
measured kinematics on controller time, preflight checks, ServoJ pacing, and the
full-mode runner against a virtual controller."""

import contextlib
import http.client
import io
import os
import random
import signal
import socket
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np

try:
    from akai_fr_xmlrpc.state import RobotStatePkg
except ImportError:  # pragma: no cover - the SDK is part of every environment file
    RobotStatePkg = None

if RobotStatePkg is not None:
    from fr5lab.experiments.kinematics import run as kinematics_run
    from fr5lab.experiments.kinematics.measured import measured_table
    from fr5lab.model import forward_kinematics
    from fr5lab.rigid_body import point_motion
    from fr5lab.robot import arm as robot_arm
    from fr5lab.robot.state import (
        FRAME_BYTES,
        PAYLOAD_BYTES,
        STATE_HEADER,
        FrameParser,
        LayoutMismatch,
        StateReader,
        decode_frame,
        frame_checksum,
        stream_stats,
        write_state_csv,
    )

T0 = datetime(2026, 12, 17, 18, 30, 0, 0)
Q_START = [0.0, -60.0, 90.0, 0.0, 20.0, 0.0]


def make_frame(count, stamp, q=Q_START, qd=(0.0,) * 6, servoj=0, data_len=None, robot_state=1):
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
    raw = bytearray(bytes(pkg))
    raw[-2:] = frame_checksum(raw[:-2]).to_bytes(2, "little")
    return bytes(raw)


def ramp_frames(steps_ms, rate_deg_s=3.0, first_count=250):
    """J2 moving at a constant rate; ``steps_ms`` are the controller-time steps."""
    frames, elapsed, count = [], 0, first_count
    for index, step in enumerate([0] + list(steps_ms)):
        elapsed += step
        count += step // 6
        q = list(Q_START)
        q[1] += rate_deg_s * elapsed / 1000
        qd = [0.0, rate_deg_s, 0.0, 0.0, 0.0, 0.0]
        frames.append(make_frame(count, T0 + timedelta(milliseconds=elapsed), q, qd, servoj=index))
    return frames


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class FrameParserTest(unittest.TestCase):
    def test_frame_size_matches_controller_v394(self):
        self.assertEqual((FRAME_BYTES, PAYLOAD_BYTES), (1236, 1229))

    def test_split_stream_skips_garbage_and_bad_checksum(self):
        frames = ramp_frames([6, 12, 6])
        corrupted = bytearray(frames[1])
        corrupted[100] ^= 0xFF
        stream = b"\x00\x5a\x01" + frames[0] + bytes(corrupted) + b"\x5a" + frames[2] + frames[3]
        parser = FrameParser()
        rng = random.Random(4)
        received, position = [], 0
        while position < len(stream):
            size = rng.randint(1, 700)
            received += parser.feed(stream[position:position + size])
            position += size
        self.assertEqual(received, [frames[0], frames[2], frames[3]])
        self.assertEqual(parser.checksum_errors, 1)
        self.assertGreater(parser.discarded_bytes, len(corrupted))

    def test_other_layout_is_reported(self):
        parser = FrameParser()
        frame = make_frame(1, T0, data_len=2666)
        self.assertEqual(parser.feed(frame + b"\x00" * 1500), [])
        self.assertEqual(dict(parser.foreign_lengths), {2666: 1})

    def test_decode_reads_controller_time(self):
        frame = decode_frame(make_frame(7, T0 + timedelta(milliseconds=42)), pc_time_s=1.5)
        self.assertEqual(frame.controller_time, T0 + timedelta(milliseconds=42))
        self.assertEqual(frame.frame_count, 7)
        self.assertEqual(frame.value("jt_cur_pos"), Q_START)


class _FrameServer:
    """Serves ``payload`` once to the first client on a free local port."""

    def __init__(self, payload):
        self.payload = payload
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        conn, _ = self.listener.accept()
        with conn:
            for start in range(0, len(self.payload), 997):
                conn.sendall(self.payload[start:start + 997])
            threading.Event().wait(0.5)

    def close(self):
        self.listener.close()


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class StateReaderTest(unittest.TestCase):
    def test_reader_keeps_every_frame_and_counts_steps(self):
        steps = [6, 12, 6, 12, 6, 6, 12]
        server = _FrameServer(b"".join(ramp_frames(steps)))
        try:
            with StateReader("127.0.0.1", server.port, timeout_s=2.0) as reader:
                reader.wait_for_frame(len(steps))
                frames = reader.frames()
                stats = reader.stats()
        finally:
            server.close()
        self.assertEqual(len(frames), len(steps) + 1)
        self.assertEqual(stats["controller_step_ms"], {6: 4, 12: 3})
        self.assertEqual(stats["frame_count_step"], {1: 4, 2: 3})
        self.assertEqual(stats["checksum_errors"], 0)
        self.assertEqual([frame.pkg.servoJCmdNum for frame in frames], list(range(len(steps) + 1)))

    def test_reader_raises_on_other_layout(self):
        server = _FrameServer(make_frame(1, T0, data_len=2666) * 3)
        try:
            with StateReader("127.0.0.1", server.port, timeout_s=2.0) as reader:
                with self.assertRaises(LayoutMismatch):
                    reader.wait_for_frame(timeout_s=0.3)
        finally:
            server.close()


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class MeasuredTableTest(unittest.TestCase):
    def setUp(self):
        steps = [6, 12, 6, 6, 12, 6, 12, 6, 6, 6]
        self.frames = [decode_frame(raw, 0.01 * index) for index, raw in enumerate(ramp_frames(steps))]

    def test_time_starts_at_origin_and_uses_controller_clock(self):
        origin = self.frames[2]
        table = measured_table(self.frames, origin)
        self.assertEqual(len(table.time_s), len(self.frames) - 2)
        np.testing.assert_allclose(table.time_s[:3], [0.0, 0.006, 0.012])

    def test_velocity_is_central_difference_on_controller_time(self):
        table = measured_table(self.frames, self.frames[0])
        qd = np.array([0.0, 3.0, 0.0, 0.0, 0.0, 0.0])
        for k in range(1, len(table.time_s) - 1):
            expected = point_motion(forward_kinematics(table.q_deg[k]), qd, np.zeros(6), point="J4").velocity
            # A constant joint rate moves J4 on a circle; a 12-24 ms chord differs from the tangent by < 0.01 mm/s.
            np.testing.assert_allclose(table.velocities_mm_s[k, 3], expected, atol=0.01)
        np.testing.assert_allclose(table.qd_deg_s[:, 1], 3.0)

    def test_acceleration_is_central_difference_of_velocity(self):
        table = measured_table(self.frames, self.frames[0])
        qd = np.array([0.0, 3.0, 0.0, 0.0, 0.0, 0.0])
        self.assertTrue(table.has_acceleration)
        np.testing.assert_allclose(table.qdd_deg_s2[:, 1], 0.0, atol=1e-9)
        for k in range(2, len(table.time_s) - 2):
            expected = point_motion(forward_kinematics(table.q_deg[k]), qd, np.zeros(6), point="J4").acceleration
            # Only the normal term omega^2 d (about 1.4 mm/s^2 here); differencing twice keeps it within 0.01.
            np.testing.assert_allclose(table.accelerations_mm_s2[k, 3], expected, atol=0.01)

    def test_measured_outputs_include_the_fitted_table(self):
        from fr5lab.data import read_kinematics_csv
        from fr5lab.experiments.kinematics.compare import FILTERED_KINEMATICS_CSV
        from fr5lab.experiments.kinematics.measured import KINEMATICS_CSV, write_measured_outputs

        with tempfile.TemporaryDirectory() as tmp:
            # A stopped run keeps only the plain tables.
            write_measured_outputs(Path(tmp), self.frames, self.frames[0], smooth_window=3, plots=False)
            self.assertFalse((Path(tmp) / FILTERED_KINEMATICS_CSV).exists())
            raw_csv = write_measured_outputs(Path(tmp), self.frames, self.frames[0], smooth_window=3)
            self.assertEqual(raw_csv, Path(tmp) / KINEMATICS_CSV)
            raw = read_kinematics_csv(raw_csv)
            fitted = read_kinematics_csv(Path(tmp) / FILTERED_KINEMATICS_CSV)
        np.testing.assert_allclose(fitted.time_s, raw.time_s)
        qd = np.array([0.0, 3.0, 0.0, 0.0, 0.0, 0.0])
        np.testing.assert_allclose(fitted.qd_deg_s[:, 1], 3.0, atol=1e-4)
        for k in range(len(fitted.time_s)):
            expected = point_motion(forward_kinematics(fitted.q_deg[k]), qd, np.zeros(6), point="J4").acceleration
            np.testing.assert_allclose(fitted.accelerations_mm_s2[k, 3], expected, atol=0.02)

    def test_repeated_controller_time_is_dropped(self):
        frames = self.frames[:3] + [self.frames[2]] + self.frames[3:]
        self.assertEqual(len(measured_table(frames, frames[0]).time_s), len(self.frames))

    def test_state_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.csv"
            write_state_csv(path, self.frames, self.frames[1])
            lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0].split(","), STATE_HEADER)
        first = dict(zip(STATE_HEADER, lines[1].split(",")))
        self.assertEqual(first["time_s"], "-0.006")
        self.assertEqual(first["q2_deg"], "-60.000000")
        self.assertEqual(first["q2_deg_s"], "3.000000")
        self.assertEqual(first["controller_time"], "2026-12-17 18:30:00.000")

    def test_stream_stats_of_short_input(self):
        self.assertEqual(stream_stats(self.frames[:1]), {"frames": 1})


class _FakeArm:
    def __init__(self, clock, call_cost_s, fail_at=None, stall_at=None, stall_s=0.0):
        self.clock, self.call_cost_s, self.fail_at = clock, call_cost_s, fail_at
        self.stall_at, self.stall_s = stall_at, stall_s
        self.calls = []

    def ServoJ(self, joints, axis_pos, cmdT, id, cmdType):
        self.calls.append((id, joints, cmdT, cmdType))
        self.clock.now += self.stall_s if id == self.stall_at else self.call_cost_s
        return 3 if id == self.fail_at else 0


class _FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class _StubReader:
    """Returns the frames ``make()`` builds, one per call, as the reader's latest frame."""

    def __init__(self, make, stale_first=False):
        self.make, self.stale_first, self.error = make, stale_first, None
        self.waited = []

    def latest(self):
        frame = self.make()
        if self.stale_first:
            return decode_frame(bytes(frame.pkg), time.perf_counter() - 1.0)
        return frame

    def mark(self):
        return 42

    def wait_for_frame(self, after=0, timeout_s=None):
        self.waited.append((after, timeout_s))
        return self.make()


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class ServoPacingTest(unittest.TestCase):
    def test_calls_follow_fixed_deadlines(self):
        clock = _FakeClock()
        arm = _FakeArm(clock, call_cost_s=0.0003)
        trajectory = np.linspace(Q_START, np.add(Q_START, 1.0), 500)
        send_times, started = [], []
        robot_arm.send_servo_trajectory(arm, trajectory, send_times, before_first=lambda: started.append(clock()),
                                        clock=clock, sleep=clock.sleep)
        self.assertEqual(started, [100.0])
        self.assertEqual([call[0] for call in arm.calls], list(range(500)))
        np.testing.assert_allclose(np.diff(send_times), 0.008, atol=1e-9)
        self.assertAlmostEqual(send_times[-1] - send_times[0], 499 * 0.008, places=9)
        # It returns only after the last point's period, so ServoMoveEnd cannot cut it short.
        self.assertAlmostEqual(clock.now, send_times[-1] + 0.008, places=9)

    def test_stall_moves_later_deadlines_instead_of_bursting(self):
        clock = _FakeClock()
        arm = _FakeArm(clock, call_cost_s=0.0003, stall_at=5, stall_s=0.05)
        send_times, stalls = [], []
        robot_arm.send_servo_trajectory(arm, [Q_START] * 20, send_times, clock=clock, sleep=clock.sleep,
                                        stalls=stalls)
        steps = np.diff(send_times)
        self.assertEqual([index for index, _ in stalls], [6])
        self.assertAlmostEqual(stalls[0][1], 0.05 - 0.008, places=9)
        self.assertAlmostEqual(steps[5], 0.05, places=9)
        np.testing.assert_allclose(np.delete(steps, 5), 0.008, atol=1e-9)
        self.assertAlmostEqual(clock.now, send_times[-1] + 0.008, places=9)

    def test_late_by_less_than_a_period_catches_up(self):
        clock = _FakeClock()
        arm = _FakeArm(clock, call_cost_s=0.0003, stall_at=5, stall_s=0.012)
        send_times, stalls = [], []
        robot_arm.send_servo_trajectory(arm, [Q_START] * 20, send_times, clock=clock, sleep=clock.sleep,
                                        stalls=stalls)
        self.assertEqual(stalls, [])
        self.assertAlmostEqual(send_times[-1] - send_times[0], 19 * 0.008, places=9)

    def test_failed_call_keeps_what_was_sent(self):
        clock = _FakeClock()
        arm = _FakeArm(clock, call_cost_s=0.0, fail_at=3)
        send_times = []
        with self.assertRaisesRegex(RuntimeError, "第 4 个轨迹点"):
            robot_arm.send_servo_trajectory(arm, [Q_START] * 10, send_times, clock=clock, sleep=clock.sleep)
        self.assertEqual(len(send_times), 4)

    def test_blocking_reasons(self):
        ready = decode_frame(make_frame(1, T0), 0.0)
        self.assertEqual(robot_arm.blocking_reasons(ready), [])
        pkg = RobotStatePkg.from_buffer_copy(make_frame(1, T0))
        pkg.rbtEnableState, pkg.main_code, pkg.sub_code, pkg.robot_mode = 0, 1, 149, 1
        reasons = robot_arm.blocking_reasons(decode_frame(bytes(pkg), 0.0))
        self.assertEqual(len(reasons), 3)
        self.assertIn("控制器有主/子故障码(1,149)", reasons)

    def test_stale_latest_frame_waits_for_the_next(self):
        reader = _StubReader(lambda: decode_frame(make_frame(1, T0), time.perf_counter()), stale_first=True)
        frame = robot_arm.latest_frame(reader)
        self.assertEqual(reader.waited, [(42, 0.5)])
        self.assertLess(time.perf_counter() - frame.pc_time_s, 0.1)

    def test_ensure_ready_waits_for_a_finishing_move(self):
        states = iter([2, 2, 2] + [1] * 100)
        reader = _StubReader(lambda: decode_frame(make_frame(1, T0, robot_state=next(states)), time.perf_counter()))
        blocked = _StubReader(lambda: decode_frame(make_frame(1, T0, robot_state=3), time.perf_counter()))
        with contextlib.redirect_stdout(io.StringIO()):
            frame = robot_arm.ensure_ready(reader, "test")
            with self.assertRaisesRegex(RuntimeError, "实机预检失败（test）"):
                robot_arm.ensure_ready(blocked, "test", settle_s=0.05)
        self.assertEqual(frame.pkg.robot_state, 1)


class _VirtualController:
    """Streams 20004 frames every 8 ms; the joints follow the last ServoJ.

    ``servoJCmdNum`` counts every ServoJ received since power-up (-1 before the first) and is
    not reset between servo sessions, like the real controller; ``start_id`` is its value
    when the run starts. With ``silent_after_id`` the stream stops (connection left open) once
    the ServoJ with that index in this run arrives.
    """

    def __init__(self, silent_after_id=None, start_id=-1):
        self.q, self.silent_after_id = list(Q_START), silent_after_id
        self.start_id = self.last_id = start_id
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
                    stamp = T0 + timedelta(milliseconds=int((time.monotonic() - start) * 1000))
                    conn.sendall(make_frame(count, stamp, self.q, servoj=self.last_id))
                    count += 1
                    time.sleep(0.008)
        except OSError:
            pass

    def close(self):
        self.closed.set()
        self.listener.close()


class _VirtualArm:
    """The XMLRPC calls the runner makes, answered like the controller does.

    ``failing`` calls always raise, ``fail_once`` calls raise the first time; both raise what
    the SDK lets through after an interrupted request. ``terminate_at`` makes that ServoJ raise
    the runner's SIGTERM exception, as if Stop was pressed during the call.
    """

    def __init__(self, controller, failing=(), fail_once=(), terminate_at=None):
        self.controller, self.failing, self.fail_once = controller, set(failing), set(fail_once)
        self.terminate_at, self.closed, self.servo_started, self.servo_end_calls = terminate_at, False, False, 0

    def _maybe_fail(self, name):
        if name in self.failing or name in self.fail_once:
            self.fail_once.discard(name)
            raise http.client.CannotSendRequest("Request-sent")

    def SetToolCoord(self, *args):
        return 0

    def SetSpeed(self, speed):
        return 0

    def MoveJ(self, joints, tool, user, vel):
        self.controller.q = list(joints)
        return 0

    def ServoMoveStart(self, cmdType):
        self.servo_started = True
        return 0

    def ServoJ(self, joints, axis_pos, cmdT, id, cmdType):
        if id == self.terminate_at:
            raise kinematics_run.Terminated("收到 SIGTERM，实验被停止")
        self.controller.q = list(joints)
        self.controller.last_id += 1
        return 0

    def ServoMoveEnd(self, cmdType):
        self.servo_end_calls += 1
        self._maybe_fail("ServoMoveEnd")
        return 0

    def GetActualJointPosDegree(self):
        self._maybe_fail("GetActualJointPosDegree")
        return 0, list(self.controller.q)

    def CloseRPC(self):
        self.closed = True


def _reader_on_port(port):
    """StateReader on a test port with a short no-data timeout."""
    return lambda ip: StateReader(ip, port, timeout_s=0.2)


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class MotionRunTest(unittest.TestCase):
    POINTS = 60

    def run_motion(self, silent_after_id=None, skip_start_move=False, start_offset_deg=0.0, start_id=-1,
                   **arm_options):
        controller = _VirtualController(silent_after_id, start_id)
        controller.q[2] += start_offset_deg
        arm = _VirtualArm(controller, **arm_options)
        trajectory = np.linspace(Q_START, np.add(Q_START, [0, 1, 0, 0, 0, 0]), self.POINTS)
        reader_class = _reader_on_port(controller.port)
        with tempfile.TemporaryDirectory() as tmp:
            config = kinematics_run.ExperimentConfig(
                experiment_name="virtual", output_root=Path(tmp), output_dir=Path(tmp), mode="full",
                trajectory_source="generate", robot_ip="127.0.0.1", skip_start_move=skip_start_move,
            )
            with mock.patch("fr5lab.robot.state.StateReader", reader_class), \
                    mock.patch("fr5lab.robot.arm.connect", lambda ip: arm), \
                    contextlib.redirect_stdout(io.StringIO()):
                result = kinematics_run.execute_motion_and_collect(config, trajectory)
        controller.close()
        return result, arm

    def test_full_run_records_every_servoj(self):
        result, arm = self.run_motion()
        self.assertIsNone(result.error_message)
        self.assertEqual(result.cleanup_errors, [])
        self.assertTrue(arm.closed)
        self.assertEqual(len(result.send_times), self.POINTS)
        self.assertEqual(result.last_servoj_id(), self.POINTS - 1)
        self.assertEqual(result.servoj_received(), self.POINTS)
        self.assertIsNone(result.servoj_mismatch())
        self.assertIsNotNone(result.origin)
        np.testing.assert_allclose(result.endpoint_errors, 0.0, atol=1e-9)
        self.assertEqual(result.stream_stats["checksum_errors"], 0)

    def test_full_cycloidal_run_compares_raw_and_fitted_measurements(self):
        controller = _VirtualController()
        arm = _VirtualArm(controller)
        end = list(Q_START)
        end[1] += 1.0
        with tempfile.TemporaryDirectory() as tmp:
            arguments = ["--mode", "full", "--trajectory-source", "generate", "--profile", "cycloidal",
                         "--start", ",".join(map(str, Q_START)), "--end", ",".join(map(str, end)),
                         "--total-time", "0.5", "--output-root", tmp, "--experiment-name", "virtual",
                         "--yes-run", "--robot-ip", "127.0.0.1"]
            with mock.patch("fr5lab.robot.state.StateReader", _reader_on_port(controller.port)), \
                    mock.patch("fr5lab.robot.arm.connect", lambda ip: arm), \
                    contextlib.redirect_stdout(io.StringIO()):
                code = kinematics_run.run(arguments)
            output = next(Path(tmp).iterdir())
            error = output / "error.txt"
            self.assertEqual(code, 0, error.read_text(encoding="utf-8") if error.exists() else "")
            metadata = (output / "metadata.txt").read_text(encoding="utf-8")
            self.assertIn("状态: done", metadata)
            self.assertIn("轨迹类型: cycloidal", metadata)
            self.assertTrue((output / "actual_joint_centers_filtered.csv").exists())
            self.assertTrue((output / "comparison" / "acceleration_compare.png").exists())
            errors = (output / "comparison" / "errors.csv").read_text(encoding="utf-8")
            self.assertIn("actual_fit,", errors)
            self.assertIn("actual,", errors)
        controller.close()

    def test_failing_cleanup_steps_do_not_lose_the_data(self):
        result, arm = self.run_motion(failing=("ServoMoveEnd", "GetActualJointPosDegree"))
        self.assertIsNone(result.error_message)
        self.assertEqual(len(result.cleanup_errors), 3)
        self.assertEqual(arm.servo_end_calls, 2)
        self.assertTrue(arm.closed)
        self.assertGreater(len(result.frames), self.POINTS * 0.008 / 0.010)
        self.assertIsNone(result.final_joint_angles)

    def test_servo_end_is_retried_after_an_interrupted_request(self):
        result, arm = self.run_motion(fail_once=("ServoMoveEnd",))
        self.assertEqual(arm.servo_end_calls, 2)
        self.assertEqual(len(result.cleanup_errors), 1)
        self.assertIn("ServoMoveEnd 调用失败", result.cleanup_errors[0])

    def test_start_pose_far_from_the_trajectory_stops_before_servo(self):
        result, arm = self.run_motion(skip_start_move=True, start_offset_deg=2.0)
        self.assertIn("实机预检失败（轨迹起点）: J3", result.error_message)
        self.assertFalse(arm.servo_started)
        self.assertEqual(result.send_times, [])

    def test_stop_during_the_trajectory_still_ends_the_servo_session(self):
        started = time.monotonic()
        result, arm = self.run_motion(terminate_at=20)
        self.assertTrue(result.terminated)
        self.assertIn("Terminated", result.error_message)
        self.assertEqual(arm.servo_end_calls, 1)
        self.assertEqual(result.cleanup_errors, [])
        self.assertTrue(arm.closed)
        self.assertEqual(len(result.send_times), 21)
        self.assertLess(time.monotonic() - started, 2.0)  # the 0.5 s recording tail is skipped

    def test_servoj_count_continues_from_an_earlier_session(self):
        # The controller does not reset servoJCmdNum between runs (750 -> 1001 on the real arm).
        result, _ = self.run_motion(start_id=750)
        self.assertIsNone(result.error_message)
        self.assertEqual(result.last_servoj_id(), 750 + self.POINTS)
        self.assertEqual(result.servoj_received(), self.POINTS)
        self.assertIsNone(result.servoj_mismatch())
        self.assertIn(f"750 → {750 + self.POINTS}", result.servo_timing())

    def test_reader_dying_mid_run_fails_the_run(self):
        result, _ = self.run_motion(silent_after_id=10)
        self.assertIn("20004 采集中断", result.error_message)
        self.assertEqual(len(result.send_times), self.POINTS)
        self.assertIsNotNone(result.servoj_mismatch())


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class SigtermTest(unittest.TestCase):
    def test_sigterm_raises_once_then_is_ignored(self):
        previous = signal.getsignal(signal.SIGTERM)
        try:
            kinematics_run.install_sigterm_handler()
            with self.assertRaises(kinematics_run.Terminated):
                os.kill(os.getpid(), signal.SIGTERM)
                time.sleep(1.0)
            self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_IGN)
        finally:
            signal.signal(signal.SIGTERM, previous)

    def test_signals_during_cleanup_are_held_and_reported(self):
        previous = signal.getsignal(signal.SIGTERM)
        try:
            kinematics_run.install_sigterm_handler()
            with kinematics_run.deferred_signals() as received:
                os.kill(os.getpid(), signal.SIGTERM)
                os.kill(os.getpid(), signal.SIGINT)
                time.sleep(0.1)
            self.assertEqual(sorted(received), sorted([signal.SIGTERM, signal.SIGINT]))
            self.assertEqual(signal.getsignal(signal.SIGTERM), signal.SIG_IGN)
            self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)
        finally:
            signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    unittest.main()
