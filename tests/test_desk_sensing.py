"""fr5desk.sensing: a reading waits until arm and weights are at rest (规程 section 5.1).

The stream is made up on demand from a function of time, so the tests need neither controller nor SDK.
"""

import math
import sys
import threading
import time
import unittest
from unittest import mock

from _support import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

from fr5desk.sensing import WAITING, Cancelled, Sensor  # noqa: E402
from fr5lab import ft  # noqa: E402

RATE_HZ = 125.0
RAW = (0.5, -0.4, 12.3, 0.02, -0.03, 0.01)
Q = (6.54, -59.40, 35.76, -66.36, -90.00, -136.23)


class Frame:
    def __init__(self, at, **values):
        self.pc_time_s = at
        self._values = {"ft_sensor_active": 1, "ft_sensor_raw_data": RAW, "actual_qd": (0.0,) * 6, "jt_cur_pos": Q,
                        "flange_cur_pos": (0.0,) * 6, **values}

    def value(self, name):
        return self._values[name]


def stream(at=lambda since: {}):
    """frames(seconds) of a stream that has always run; ``at(since)`` is what differs from rest, since now."""
    began = time.perf_counter()

    def frames(seconds):
        last = int(time.perf_counter() * RATE_HZ)
        return [Frame(index / RATE_HZ, **at(index / RATE_HZ - began)) for index in range(last - int(seconds * RATE_HZ), last + 1)]
    return frames


def here(q_deg):
    return q_deg == Q


class SensingTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.multiple(ft, QUIET_FOR_S=0.3, READ_FOR_S=0.3, HINT_AFTER_S=0.4)
        patch.start()
        self.addCleanup(patch.stop)

    def blocked_by(self, at, at_pose=here):
        """The state of a reading that cannot begin, after 0.6 s; then it is cancelled."""
        sensor, ended = Sensor(stream(at)), []

        def read():
            try:
                sensor.read("zero", at_pose)
            except Cancelled:
                ended.append("cancelled")

        thread = threading.Thread(target=read)
        thread.start()
        time.sleep(0.6)
        state = sensor.state
        sensor.cancel()
        thread.join(2)
        self.assertEqual(ended, ["cancelled"])
        self.assertIsNone(sensor.state)
        return state

    def test_at_rest_it_gives_the_mean(self):
        reading = Sensor(stream()).read("zero", here)
        for value, wanted in zip((*reading.raw, *reading.q_deg), (*RAW, *Q)):
            self.assertAlmostEqual(value, wanted, places=9)
        self.assertGreaterEqual(reading.samples, 0.3 * RATE_HZ - 2)
        self.assertLess(reading.waited_s, 0.3)

    def test_it_waits_for_the_weights_to_stop_swinging(self):
        def swinging(since):
            swing = 0.6 * math.sin(2 * math.pi * 3 * since) if since < 0.5 else 0.0
            return {"ft_sensor_raw_data": (*RAW[:2], RAW[2] + swing, *RAW[3:])}

        reading = Sensor(stream(swinging)).read("check_1", here)
        self.assertGreaterEqual(reading.waited_s, 0.45)
        self.assertAlmostEqual(reading.raw[2], RAW[2], delta=0.01)

    def test_what_it_waits_for_is_said(self):
        cases = {
            "moving": {"actual_qd": (0.0, 0.0, 0.5, 0.0, 0.0, 0.0)},
            "inactive": {"ft_sensor_active": 0},
        }
        for reason, values in cases.items():
            state = self.blocked_by(lambda since: values)
            self.assertEqual((state["reason"], state["text"], state["fraction"]), (reason, WAITING[reason], 0.0))
            self.assertTrue(state["slow"])
        self.assertEqual(self.blocked_by(lambda since: {}, at_pose=lambda q: False)["reason"], "away")

    def test_a_stream_that_stopped(self):
        frames = stream()(2.0)
        sensor = Sensor(lambda seconds: [frame for frame in frames if time.perf_counter() - frame.pc_time_s <= seconds])
        time.sleep(0.35)
        thread = threading.Thread(target=lambda: self.assertRaises(Cancelled, sensor.read, "zero", here))
        thread.start()
        time.sleep(0.2)
        self.assertEqual(sensor.state["reason"], "stream")
        sensor.cancel()
        thread.join(2)
        self.assertFalse(thread.is_alive())

    def test_one_reading_at_a_time(self):
        sensor = Sensor(stream())
        thread = threading.Thread(target=sensor.read, args=("zero", here))
        thread.start()
        time.sleep(0.1)
        with self.assertRaisesRegex(ValueError, "正在读数"):
            sensor.read("zero", here)
        thread.join(3)
        self.assertIsNotNone(sensor.read("zero", here))

    def test_live_value(self):
        self.assertAlmostEqual(Sensor(stream()).live()["raw"][2], RAW[2])
        self.assertIsNone(Sensor(stream(lambda since: {"ft_sensor_active": 0})).live())
        self.assertIsNone(Sensor(lambda seconds: []).live())


if __name__ == "__main__":
    unittest.main()
