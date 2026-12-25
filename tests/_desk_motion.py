"""Shared by the tests of fr5desk.motion: a Motion on the virtual controller and the held run button."""

import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from _support import REPO_ROOT
from _virtual_controller import RobotStatePkg, VirtualArm, VirtualController

from fr5lab.trajectory import cycloidal_trajectory

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

if RobotStatePkg is not None:
    from fr5desk.motion import Motion, MotionSettings
    from fr5lab.robot.state import StateReader

START = [6.545, -59.43, 35.74, -67.68, -85.87, -136.24]


def wait_until(condition, timeout_s=3.0):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.005)
    return False


class Beat:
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


class MotionCase(unittest.TestCase):
    """A 0.4 s cycloid of J1 (+3°) on the virtual controller; skipped without the vendor SDK."""

    DELTA = [3.0, 0, 0, 0, 0, 0]
    DURATION_S = 0.4

    def setUp(self):
        if RobotStatePkg is None:
            self.skipTest("akai_fr_xmlrpc not installed")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run_dir = Path(tmp.name) / "run"
        self.trajectory = cycloidal_trajectory(START, self.DELTA, self.DURATION_S)
        self.records, self.finished = [], threading.Event()

    def on_finished(self, record):
        self.records.append(record)
        self.finished.set()

    def start_motion(self, q=None, shell_attached=False, keep_frames=None, connect=None, **arm_options):
        """A connected-to-20004 Motion on a virtual arm; ``connect(arm)`` may stand between the two."""
        controller = VirtualController(q=START if q is None else q)
        self.addCleanup(controller.close)
        arm = VirtualArm(controller, **arm_options)
        self.states = []
        settings = MotionSettings(robot_ip="127.0.0.1", robot_enabled=True, shell_attached=shell_attached)
        self.readers = []

        def reader_factory(ip):
            self.readers.append(StateReader(ip, controller.port, timeout_s=1.0, keep_frames=keep_frames))
            return self.readers[-1]

        motion = Motion(settings, reader_factory=reader_factory, on_state=self.states.append,
                        connect=(lambda ip: arm) if connect is None else (lambda ip: connect(arm)))
        self.addCleanup(motion.close)
        motion.start()
        self.assertTrue(wait_until(lambda: motion.status()["reader"]["ok"]), motion.status())
        if shell_attached:
            self.shell = self.beat(motion.shell_beat, 0.05)
        return controller, arm, motion

    def beat(self, call, period_s):
        beat = Beat(call, period_s)
        self.addCleanup(beat.stop)
        return beat

    def press(self, motion):
        """Press the run button and keep the page heartbeat going, as the page does while held."""
        motion.hold(True)
        return self.beat(motion.page_beat, 0.03)

    def prepare_and_arm(self, motion, phase="trajectory"):
        ready = motion.prepare()
        self.assertEqual(ready, {"connected": True, "reasons": [], "needs_enable": False, "needs_auto": False})
        motion.arm(phase, self.trajectory, self.run_dir, self.on_finished)

    def record(self, timeout_s=5.0):
        self.assertTrue(self.finished.wait(timeout_s), "the run did not finish")
        return self.records[-1]
