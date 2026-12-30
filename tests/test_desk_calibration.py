"""fr5desk.calibration: the teacher's procedure and the calibration in use (规程 section 3).

The readings come from the virtual sensor (tests/_virtual_sensor.py), whose frame, plate and zero the
procedure has to find; no controller, no server.
"""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np

from _virtual_sensor import CENTROID_MM, FRAME, PLATE_KG, VirtualSensor, taught

from fr5desk import calibration, config, station as station_module
from fr5lab.experiments.statics.presets import MEASURE_POSE_DEG


class ProcedureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "calibration"
        self.station = station_module.load(Path(tmp.name) / "none.toml")

    def failed(self, procedure):
        """The labels of the checks that did not pass."""
        self.assertIsNotNone(procedure.result, procedure.error)
        with self.assertRaisesRegex(ValueError, "不能采用"):
            procedure.store(self.root)
        self.assertFalse(self.root.exists())
        return [row["label"] for row in procedure.result["rows"] if not row["passed"]]

    def test_it_finds_frame_and_plate(self):
        procedure = taught(self.station, VirtualSensor())
        self.assertIsNone(procedure.next_key)
        self.assertTrue(procedure.result["passed"], [row for row in procedure.result["rows"] if not row["passed"]])
        frame, fit = procedure.result["frame"], procedure.result["fit"]
        self.assertEqual((frame.flipped, frame.sign), (FRAME.flipped, FRAME.sign))
        self.assertAlmostEqual(frame.psi0_deg, FRAME.psi0_deg, delta=1.0)
        self.assertAlmostEqual(fit.mass_kg, PLATE_KG, delta=0.005)
        for found, wanted in zip(fit.centroid_mm, CENTROID_MM):
            self.assertAlmostEqual(found, wanted, delta=2.0)

        stored = procedure.store(self.root)
        used = calibration.current(self.root)
        self.assertEqual((used.name, used.scale, used.origin, used.corrected), (stored.name, (1.0, 1.0, 1.0), stored.name, False))
        self.assertAlmostEqual(used.fit.mass_kg, fit.mass_kg)
        self.assertIsNone(calibration.problem(used, 180))

    def test_readings_in_order_and_again(self):
        sensor, station = VirtualSensor(), self.station
        procedure = calibration.Procedure(station, "test", sensor.config)
        self.assertEqual(procedure.next_key, "P1")
        for key in ("P1", "P2"):
            procedure.add(key, sensor.still_reading(procedure.pose_of(key).q_deg))
        procedure.drop_last()
        self.assertEqual(procedure.next_key, "P2")
        with self.assertRaisesRegex(ValueError, "读数还没有测完"):
            procedure.store(self.root)

        procedure = taught(station, sensor)
        procedure.drop_last()
        self.assertEqual((procedure.next_key, procedure.result), ("weight", None))
        # The weight was compared with P10, so a new P10 asks for it again.
        procedure = taught(station, sensor)
        procedure.add("P10", sensor.still_reading(MEASURE_POSE_DEG))
        self.assertEqual(procedure.next_key, "weight")

    def test_a_weight_left_on_the_plate(self):
        sensor = VirtualSensor()
        procedure = calibration.Procedure(self.station, "test", sensor.config)

        def live(q_deg, *loads):
            return {"raw": np.array(sensor.still_reading(q_deg, *loads).raw), "q_deg": np.array(q_deg)}

        level, tilted = calibration.POSE["P1"].q_deg, calibration.POSE["P2"].q_deg
        self.assertIsNone(procedure.still_loaded(live(level, (100, (0, 0)))))       # nothing to compare with yet
        procedure.add("P1", sensor.still_reading(level))
        self.assertIsNone(procedure.still_loaded(live(level)))
        self.assertEqual(procedure.still_loaded(live(level, (100, (0, 0)))), calibration.LOADED)
        self.assertIsNone(procedure.still_loaded(live(tilted)))                     # another pose, not read yet
        self.assertEqual(procedure.still_loaded(None), calibration.NO_SENSOR_DATA)

    def test_the_first_reading_is_compared_with_the_calibration_before(self):
        sensor = VirtualSensor()
        before = taught(self.station, sensor).store(self.root)
        for grams, hint in ((0, ""), (500, "相差 4.9 N")):
            procedure = calibration.Procedure(self.station, "test", sensor.config, before)
            self.assertEqual(procedure.payload()["doubt"], "")
            procedure.add("P1", sensor.still_reading(MEASURE_POSE_DEG, (grams, (0, 0))))
            self.assertIn(hint, procedure.payload()["doubt"])
            self.assertEqual(bool(procedure.payload()["doubt"]), bool(hint))

    def test_faults_are_found(self):
        self.assertEqual(self.failed(self.with_sensor(config=[22, 0, 0, 0])), ["控制器中的传感器型号"])

        self.assertIn("中心孔挂 1 kg 时的 Fz", self.failed(self.with_reading("weight")))       # nothing was hung

        # A sensor that slipped between the first and the last pose.
        found = self.failed(self.with_reading("P10", zero=[0.0, 0.0, 0.4, 0.0, 0.0, 0.0], then_weight=True))
        self.assertIn("两次板面水平时读数之差（力）", found)

        # Two upright poses mixed up: the plane of the plate does not turn with J6.
        procedure = taught(self.station, VirtualSensor())
        first, second = procedure.readings["P7"], procedure.readings["P8"]
        procedure.readings["P7"] = replace(first, raw=second.raw)
        procedure.add("P8", replace(second, raw=first.raw))
        self.assertIn("J6 每转 90°，水平力转过的角度与 90° 之差", self.failed(procedure))

    def with_sensor(self, **changed):
        sensor = VirtualSensor()
        for name, value in changed.items():
            setattr(sensor, name, value)
        return taught(self.station, sensor)

    def with_reading(self, key, zero=(0.0,) * 6, then_weight=False):
        """A whole procedure in which ``key`` was read again with no weight and the zero moved."""
        sensor = VirtualSensor()
        procedure = taught(self.station, sensor)
        sensor.zero = sensor.zero + zero
        procedure.add(key, sensor.still_reading(procedure.pose_of(key).q_deg))
        if then_weight:
            procedure.add("weight", sensor.still_reading(MEASURE_POSE_DEG, (calibration.SIGN_G, (0, 0))))
        return procedure


class InUseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "calibration"
        self.station = station_module.load(Path(tmp.name) / "none.toml")

    def test_none_broken_and_old(self):
        self.assertIsNone(calibration.current(self.root))
        self.assertEqual(calibration.problem(None, 180), calibration.HOLES.missing)
        stored = taught(self.station, VirtualSensor()).store(self.root)
        self.assertIsNone(calibration.problem(replace(stored, created_at=(datetime.now() - timedelta(days=180)).isoformat()), 180))
        self.assertIn("过期", calibration.problem(replace(stored, created_at=(datetime.now() - timedelta(days=181)).isoformat()), 180))
        (self.root / stored.name / "calibration.json").write_text('{"schema": "x"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "读不出来"):
            calibration.current(self.root)

    def test_the_sensor_is_set_as_it_was(self):
        stored = taught(self.station, VirtualSensor()).store(self.root)
        self.assertIsNone(calibration.problem(stored, 180, [24, 0, 0, 0]))
        self.assertIn("与标定时不同", calibration.problem(stored, 180, [17, 0, 0, 0]))
        self.assertIn("读不出", calibration.problem(stored, 180, []))

    def test_a_demo_and_the_real_thing_do_not_mix(self):
        demo = mock.patch.dict(os.environ, {config.DEMO_ENV: "1"})
        taught(self.station, VirtualSensor()).store(self.root)
        with demo, self.assertRaisesRegex(ValueError, "演示不能使用真实的标定"):
            calibration.current(self.root)
        with demo:
            taught(self.station, VirtualSensor()).store(self.root)
            self.assertIsNotNone(calibration.current(self.root))
        with self.assertRaisesRegex(ValueError, "演示用的标定"):
            calibration.current(self.root)

    def test_the_students_scale_factors(self):
        base = taught(self.station, VirtualSensor()).store(self.root)
        source = {"session": "20261229/x", "students": ["1"], "date": "2026-12-29 10:00"}
        used = calibration.with_scale(self.root, base, {"force": 1.004, "mx": 1.008, "my": 0.996}, source)
        self.assertEqual(calibration.current(self.root).scale, (1.004, 1.008, 0.996))
        self.assertEqual((used.origin, used.corrected, used.created_at), (base.name, True, base.created_at))
        # A second group measured against the same teacher's calibration: its factors replace the first ones.
        again = calibration.with_scale(self.root, used, {"force": 1.0, "mx": 1.001, "my": 1.002}, source)
        self.assertEqual((again.scale, again.origin), ((1.0, 1.001, 1.002), base.name))
        self.assertEqual(len(list(self.root.glob("*/calibration.json"))), 3)
        for bad in (1.06, float("nan")):
            with self.assertRaisesRegex(ValueError, "相差太大"):
                calibration.with_scale(self.root, base, {"force": bad, "mx": 1.0, "my": 1.0}, source)
        self.assertEqual(calibration.current(self.root).name, again.name)
        self.assertEqual(json.loads((self.root / "current.json").read_text(encoding="utf-8"))["name"], again.name)

    def test_what_can_be_accepted(self):
        def rows(scale=1.004, passed=True):
            return [*({"key": f"{name}_scale", "value": scale, "passed": abs(scale - 1) <= 0.01} for name in ("force", "mx", "my")),
                    {"key": "hysteresis", "value": 0.02, "passed": passed}]

        self.assertTrue(calibration.acceptable(rows()))
        self.assertTrue(calibration.acceptable(rows(scale=1.03)))       # that is what the correction is for
        self.assertFalse(calibration.acceptable(rows(scale=1.06)))
        self.assertFalse(calibration.acceptable(rows(passed=False)))
        self.assertFalse(calibration.acceptable([]))


class PathTest(unittest.TestCase):
    def test_from_pose_to_pose(self):
        """With the plate mounted at any angle, and where its angle is known."""
        poses = [pose.q_deg for pose in calibration.POSES]
        for before, after in zip(poses, poses[1:]):
            for psi0_deg in (None, FRAME.psi0_deg):
                self.assertIsNone(calibration.path_problem(before, after, psi0_deg), (before, after, psi0_deg))

    def test_too_far_or_through_something(self):
        far = [value + 40.0 for value in MEASURE_POSE_DEG]
        self.assertEqual(calibration.path_problem(far, MEASURE_POSE_DEG), calibration.TOO_FAR)
        folded = [6.5, -59.0, 150.0, -66.0, -90.0, -136.0]
        with mock.patch.object(calibration, "travel_range_deg", return_value=((-180.0, 180.0),) * 6):
            self.assertEqual(calibration.path_problem(folded, MEASURE_POSE_DEG), calibration.BLOCKED)

    def test_the_poses_are_well_conditioned(self):
        from fr5lab import ft

        force, moment = ft.pose_conditions([pose.q_deg for pose in calibration.POSES[:-1]])
        self.assertLess(max(force, moment), calibration.CONDITION)


if __name__ == "__main__":
    unittest.main()
