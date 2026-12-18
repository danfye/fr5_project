"""fr5lab.robot without the arm: 20004 framing, the reader over a local socket,
measured kinematics on controller time, preflight reasons and ServoJ pacing."""

import random
import socket
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

try:
    from akai_fr_xmlrpc.state import RobotStatePkg
except ImportError:  # pragma: no cover - the SDK is part of every environment file
    RobotStatePkg = None

if RobotStatePkg is not None:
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


def make_frame(count, stamp, q=Q_START, qd=(0.0,) * 6, servoj=0, data_len=None):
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
    pkg.robot_state = 1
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
    def __init__(self, clock, call_cost_s, fail_at=None):
        self.clock, self.call_cost_s, self.fail_at = clock, call_cost_s, fail_at
        self.calls = []

    def ServoJ(self, joints, axis_pos, cmdT, id, cmdType):
        self.calls.append((id, joints, cmdT, cmdType))
        self.clock.now += self.call_cost_s
        return 3 if id == self.fail_at else 0


class _FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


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
        self.assertIn("控制器有故障码(1,149)", reasons)


if __name__ == "__main__":
    unittest.main()
