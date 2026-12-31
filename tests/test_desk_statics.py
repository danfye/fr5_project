"""fr5desk.statics: what the students of experiment 1 may do in which order, and what a new reading undoes.

A session on disk and readings of the virtual sensor (tests/_virtual_sensor.py); no controller, no server.
tests/test_desk_statics_flow.py takes the same steps over HTTP.
"""

import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np

from _virtual_sensor import PLATE_KG, SCALE, VirtualSensor, taught

from fr5desk import calibration, config, gating, results, statics, statics_results, station as station_module
from fr5desk.records import Session
from fr5lab.experiments.statics import calibration as sensor
from fr5lab.experiments.statics import handcalc, presets


class Bench:
    """One group at the arm: ``take`` hangs what the step asks for, unless told otherwise, and reads."""

    def __init__(self, root, hook_g=0.0):
        self.root = Path(root)
        path = self.root / "station.toml"
        path.write_text(f'[station]\nid = "1"\n[statics]\nhook_mass_g = {hook_g}\n', encoding="utf-8")
        self.station = station_module.load(path)
        assert not self.station.problems, self.station.problems
        self.sensor = VirtualSensor(hook_g=hook_g)
        self.calibration = taught(self.station, self.sensor).store(self.root / "calibration")
        self.session = Session.create(self.root / "sessions", station_id="1", station_sha256=None, seed="1", experiment="e1", commit="test")

    def plan(self, **changed):
        form = {**statics.form(self.station)["default"], **changed}
        return statics.set_condition(self.session, form, self.station, self.calibration.frame.psi0_deg)

    def payload(self, part):
        return statics.calibration_payload(self.session, self.station, self.calibration) if part == "calibration" \
            else statics.measure_payload(self.session, self.station)

    def step(self, part, key):
        return next(item for item in self.payload(part)["steps"] if item["key"] == key)

    def take(self, part, key, loads=None):
        if loads is None:
            loads = [(1000 * load["mass_kg"] - self.sensor.hook_g, load["hole"]) for load in self.step(part, key)["loads"]]
        reading = self.sensor.still_reading(presets.MEASURE_POSE_DEG, *loads)
        if part == "calibration":
            statics.add_calibration(self.session, self.station, key, reading, self.calibration)
        else:
            statics.add_measurement(self.session, self.station, key, reading, self.calibration)

    def take_all(self, part, until=None):
        while (key := self.payload(part)["next"]) not in (None, until):
            self.take(part, key)

    def answers(self, **changed):
        values = sensor.results(statics._calibration_wrenches(self.session), *statics._constants(self.session, self.station))
        statics.submit_calibration(self.session, self.station, {**values, **changed})


class BenchTest(unittest.TestCase):
    hook_g = 0.0

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bench = Bench(tmp.name, self.hook_g)
        self.session, self.station = self.bench.session, self.bench.station

    def taken(self, part="calibration"):
        return [item["key"] for item in self.bench.payload(part)["steps"] if item["done"]]


class CalibrationTest(BenchTest):
    def test_each_group_needs_the_one_before(self):
        bench = self.bench
        for key, reason in (("check_1", "请先清零"), ("force_0", "请先完成自检"), ("moment_1", "请先完成自检"), ("x", "没有标定读数")):
            with self.assertRaisesRegex(ValueError, reason):
                bench.take("calibration", key, [])
        bench.take_all("calibration", until="check_5")
        self.assertFalse(statics.sensor_checked(self.session, self.station, bench.calibration))
        bench.take("calibration", "check_5")
        self.assertTrue(statics.sensor_checked(self.session, self.station, bench.calibration))
        with self.assertRaisesRegex(ValueError, "请先取下全部砝码读一次数"):
            bench.take("calibration", "force_1")
        bench.take("calibration", "force_0")
        with self.assertRaisesRegex(ValueError, "请先完成力的标定"):
            bench.take("calibration", "moment_1")

    def test_the_whole_of_it(self):
        bench = self.bench
        bench.take_all("calibration")
        with self.assertRaisesRegex(ValueError, "3 次|没有计算项"):
            statics.submit_calibration(self.session, self.station, {"nothing": 1.0})
        payload = bench.payload("calibration")
        self.assertTrue(payload["measured"])
        self.assertEqual((payload["done"], payload["remaining"], payload["findings"]), (False, 5, None))
        self.assertIsNone(payload["force"]["line"])             # not before the students have computed it
        self.assertEqual({row["passed"] for row in payload["drift"].values()}, {True})
        self.assertEqual([item["hint"] for item in payload["steps"] if item["hint"]], [])

        bench.answers(force_scale=1.05)
        self.assertEqual(bench.payload("calibration")["remaining"], 1)
        for _ in range(sensor.MAX_TRIES - 1):
            statics.submit_calibration(self.session, self.station, {"force_scale": 1.05})
        payload = bench.payload("calibration")
        self.assertTrue(payload["done"] and statics.calibration_done(self.session))
        shown = {item["key"]: item for item in payload["questions"]}
        self.assertFalse(shown["force_scale"]["passed"])
        self.assertAlmostEqual(shown["force_scale"]["answer"], SCALE[2], delta=0.003)
        self.assertAlmostEqual(payload["force"]["line"]["slope"], SCALE[2], delta=0.003)
        self.assertAlmostEqual(shown["mx_scale"]["answer"], SCALE[3], delta=0.004)
        self.assertEqual([row["label"] for row in payload["findings"] if not row["passed"]], [])
        with self.assertRaisesRegex(ValueError, "已合格或次数已用完"):
            bench.answers()

    def test_answers_need_every_reading(self):
        self.bench.take_all("calibration", until="moment_12")
        with self.assertRaisesRegex(ValueError, "读数还没有测完"):
            statics.submit_calibration(self.session, self.station, {"force_scale": 1.0})

    def test_a_new_unloaded_reading_undoes_what_rests_on_it(self):
        bench = self.bench
        bench.take_all("calibration")
        bench.answers()
        every = self.taken()
        bench.take("calibration", "force_0")
        self.assertEqual(self.taken(), every[:every.index("force_0") + 1])
        self.assertEqual(bench.payload("calibration")["remaining"], 5)       # the answers belong to the old readings

        bench.take_all("calibration")
        bench.take("calibration", "force_9")
        self.assertEqual(self.taken(), every[:every.index("force_9") + 1])
        bench.take("calibration", "force_5")                                 # any other reading stands alone
        self.assertEqual(self.taken(), every[:every.index("force_9") + 1])
        bench.take("calibration", "zero")
        self.assertEqual([key for key in self.taken() if key.startswith("check")], [])
        self.assertIn("force_9", self.taken())

    def test_clearing_a_group(self):
        bench = self.bench
        bench.take_all("calibration")
        statics.clear_calibration(self.session, "moment")
        self.assertEqual(self.taken()[-1], "force_9")
        bench.take_all("calibration")
        statics.clear_calibration(self.session, "force")
        self.assertEqual(self.taken()[-1], "check_5")
        bench.take_all("calibration")
        statics.clear_calibration(self.session, "check")
        self.assertEqual(self.taken()[0], "force_0")            # the zero goes with it
        self.assertEqual((self.taken()[-1], bench.payload("calibration")["next"]), ("moment_12", "zero"))
        bench.take_all("calibration", until="force_0")
        self.assertEqual((bench.payload("calibration")["next"], list(bench.payload("calibration")["drift"])), (None, ["force"]))
        with self.assertRaisesRegex(ValueError, "没有标定项目"):
            statics.clear_calibration(self.session, "zero")

    def test_a_forgotten_weight(self):
        bench = self.bench
        bench.take_all("calibration", until="force_0")
        with self.assertRaisesRegex(ValueError, "请检查砝码是否已全部取下"):
            bench.take("calibration", "force_0", [(100, (0, 0))])
        self.assertNotIn("force_0", self.taken())

    def test_the_wrong_weight_or_hole_gets_a_hint(self):
        bench = self.bench
        bench.take("calibration", "zero")
        bench.take("calibration", "check_1", [(1000, (40, 20))])
        self.assertIn("力与应挂的砝码不符", bench.step("calibration", "check_1")["hint"])
        bench.take("calibration", "check_2", [(500, (20, 40))])
        self.assertIn("作用点与应挂的孔不符", bench.step("calibration", "check_2")["hint"])
        bench.take_all("calibration", until="force_0")
        self.assertFalse(statics.sensor_checked(self.session, self.station, bench.calibration))
        self.assertEqual(bench.payload("calibration")["closed"]["force"], "请先完成自检")

    def test_a_changed_plate_shows_at_the_zero(self):
        self.bench.sensor.zero = self.bench.sensor.zero + [0.0, 0.0, 1.5, 0.0, 0.0, 0.0]
        self.bench.take("calibration", "zero")
        payload = self.bench.payload("calibration")
        self.assertFalse(payload["zero"]["passed"])
        self.assertEqual([row["name"] for row in payload["zero"]["rows"] if not row["passed"]], ["Fz"])
        self.assertEqual(payload["closed"]["check"], "请先清零")

    def test_what_to_hang(self):
        steps = {item["key"]: item["hang"] for item in self.bench.payload("calibration")["steps"]}
        self.assertEqual(steps["zero"], "取下全部砝码")
        self.assertEqual(steps["check_1"], "孔 (40, 20) 挂 500 g")
        self.assertEqual(steps["force_5"], "孔 (0, 0) 挂 1000 + 500 g")
        self.assertEqual(steps["moment_1"], "孔 (−60, 0) 挂 1000 g")


class HookTest(BenchTest):
    hook_g = 12.0

    def test_the_hook_counts_as_load(self):
        self.bench.take_all("calibration")
        payload = self.bench.payload("calibration")
        self.assertAlmostEqual(payload["force"]["load"][1], 0.112 * 9.8, places=3)
        self.bench.answers()
        self.assertTrue(statics.calibration_done(self.session))
        self.assertEqual([row["label"] for row in self.bench.payload("calibration")["findings"] if not row["passed"]], [])


class MeasurementTest(BenchTest):
    def setUp(self):
        super().setUp()
        self.bench.plan()
        self.bench.take_all("calibration", until="force_0")

    def test_the_cases_against_the_theory(self):
        bench = self.bench
        with self.assertRaisesRegex(ValueError, "请先清零"):
            bench.take("measure", "s1_1")
        bench.take_all("measure", until="zero_3")
        self.assertIsNone(statics.compare_payload(self.session))
        with self.assertRaisesRegex(ValueError, "请先完成三方对照"):
            statics_results.parts(self.session, bench.station)
        bench.take("measure", "zero_3")
        self.assertTrue(bench.payload("measure")["complete"])
        self.assertEqual([row["passed"] for row in bench.payload("measure")["drift"]], [True, True])

        statics.run_theory(self.session)
        payload = statics.compare_payload(self.session)
        self.assertTrue(payload["passed"], payload["cases"])
        self.assertFalse(payload["corrected"])
        several = statics.theory_payload(self.session)["cases"][-1]
        self.assertAlmostEqual(several["wrench"][2], 1.5 * 9.8)
        self.assertEqual([round(value, 2) for value in several["point"]], [6.67, 26.67])
        self.assertLess(np.hypot(*np.subtract(payload["cases"][-1]["point"]["measured"], several["point"])), 2.0)

    def test_an_export_belongs_to_its_readings(self):
        bench = self.bench
        bench.take_all("measure")
        statics.run_theory(self.session)
        self.session.update_progress(report={"base_name": "x"})
        bench.take("measure", "s2")
        self.assertIsNone(self.session.progress()["report"])

    def test_an_export_belongs_to_the_calibration_of_the_students(self):
        bench = self.bench
        bench.take_all("measure")

        def dropped():
            gone = self.session.progress()["report"] is None
            self.session.update_progress(report={"base_name": "x"})
            return gone

        dropped()
        statics.clear_calibration(self.session, "force")
        self.assertTrue(dropped())
        bench.take_all("calibration")
        self.assertTrue(dropped())
        bench.answers()
        self.assertTrue(dropped())

    def test_the_results_have_every_number_of_the_comparison(self):
        bench = self.bench
        bench.take_all("measure")
        statics.run_theory(self.session)
        condition, compared = statics_results.parts(self.session, bench.station)     # the calibration was not finished
        self.assertEqual([part.title for part in (condition, compared)], ["实验条件", "三种结果的比较"])
        payload = statics.compare_payload(self.session)
        for case, table in zip(payload["cases"], compared.tables):
            self.assertEqual(table.title, case["title"])
            for row, cells in zip(case["rows"], table.rows):
                self.assertEqual([cell.value for cell in cells[2:7]],
                                 [row[key] for key in ("theory", "simulation", "measured", "error", "threshold")])
        self.assertEqual(len(compared.tables[len(payload["cases"])].rows), len(payload["cases"]))       # the points
        self.assertTrue(compared.figures[0].path.is_file())
        page = results.render(self.session, bench.station, [condition, compared])
        self.assertEqual(page.count("<img "), 1)
        self.assertIn("F<sub>z</sub>", page)

    def test_a_new_zero_undoes_its_cases(self):
        bench = self.bench
        bench.take_all("measure")
        bench.take("measure", "zero_2")
        self.assertEqual(self.taken("measure"), ["zero_1", "s1_1", "s1_2", "s1_3", "s1_4", "zero_2"])
        with self.assertRaisesRegex(ValueError, "请检查砝码是否已全部取下"):
            bench.take("measure", "zero_2", [(100, (0, 0))])
        bench.take_all("measure")
        bench.take("measure", "zero_1")
        self.assertEqual(self.taken("measure"), ["zero_1", "s2", "zero_3"])

    def test_a_case_again_closes_its_series_again(self):
        """The unloaded reading after a series is the one that shows a drift during it."""
        bench = self.bench
        bench.take_all("measure")
        before = statics.measured_load(self.session, "s2")
        bench.take("measure", "s1_2")
        payload = bench.payload("measure")
        self.assertEqual((payload["complete"], payload["next"], [row["series"] for row in payload["drift"]]), (False, "zero_2", ["S2"]))
        bench.sensor.zero = bench.sensor.zero + [0.0, 0.0, 0.3, 0.0, 0.0, 0.0]
        bench.take("measure", "zero_2")
        payload = bench.payload("measure")
        self.assertTrue(payload["complete"])
        self.assertEqual([(row["series"], row["passed"]) for row in payload["drift"]], [("S1", False), ("S2", True)])
        self.assertEqual(statics.measured_load(self.session, "s2").tolist(), before.tolist())      # against its own zero still

        bench.take("measure", "s2")
        self.assertEqual(bench.payload("measure")["next"], "zero_3")

    def test_nothing_was_hung(self):
        bench = self.bench
        with self.assertRaisesRegex(ValueError, "请检查砝码有没有挂上"):
            bench.take_all("calibration", until="force_1")
            bench.take("calibration", "force_1", [])
        bench.take("measure", "zero_1")
        with self.assertRaisesRegex(ValueError, "请检查砝码有没有挂上"):
            bench.take("measure", "s1_1", [])
        self.assertEqual((self.taken()[-1], self.taken("measure")), ("force_0", ["zero_1"]))

    def test_other_load_cases_start_empty(self):
        bench = self.bench
        bench.take_all("measure")
        first = self.session.fingerprint
        self.assertTrue(bench.plan(single_g=500))
        self.assertEqual(self.taken("measure"), [])
        self.assertTrue(statics.measured(self.session, first))
        bench.plan()
        self.assertEqual(self.session.fingerprint, first)
        self.assertTrue(bench.payload("measure")["complete"])

    def test_accepted_scale_factors_correct_the_load(self):
        bench = self.bench
        bench.calibration = calibration.with_scale(bench.root / "calibration", bench.calibration,
                                                   {"force": SCALE[2], "mx": SCALE[3], "my": SCALE[4]}, {"session": "x"})
        bench.take_all("measure")
        plan = statics.planned(self.session)
        statics.run_theory(self.session)
        self.assertTrue(statics.compare_payload(self.session)["corrected"])
        load = statics.measured_load(self.session, "s2")
        self.assertAlmostEqual(load[2], plan.case("s2").loads[0].mass_kg * 9.8 + plan.case("s2").loads[1].mass_kg * 9.8, delta=0.06)

    def test_the_hand_calculation(self):
        plan = statics.planned(self.session)
        right = {key: [float(number) for number in value] for key, value in handcalc.answers(plan).items()}
        first = next(iter(right))
        statics.submit_handcalc(self.session, {first: [number + 100 for number in right[first]]})
        self.assertIsNone(statics.handcalc_payload(self.session)["items"][0]["answer"])
        statics.submit_handcalc(self.session, right)
        payload = statics.handcalc_payload(self.session)
        self.assertTrue(payload["unlocked"])
        self.assertEqual([(item["passed"], item["tries"]) for item in payload["items"]][:2], [(True, 2), (True, 1)])

    def test_load_cases_that_cannot_be_used(self):
        self.bench.plan(single_holes=[[0, 0], [20, 0]])
        payload = statics.condition_payload(self.session)
        self.assertEqual((payload["ok"], payload["cases"]), (False, []))
        self.assertIn("S1 要选 3～5 个孔，现在选了 2 个", payload["problems"])
        self.assertIsNone(statics.planned(self.session))
        with self.assertRaisesRegex(ValueError, "请先确定工况"):
            statics.run_theory(self.session)

    def test_the_teacher_changed_the_hook(self):
        path = self.bench.root / "station.toml"
        path.write_text('[station]\nid = "1"\n[statics]\nhook_mass_g = 12\n', encoding="utf-8")
        statics.recheck_condition(self.session, station_module.load(path), self.bench.calibration)
        self.assertIn("请重新确定工况", statics.condition_payload(self.session)["problems"][0])


class CalibratedAgainTest(BenchTest):
    """The teacher calibrates the sensor while a session is open or put aside."""

    def setUp(self):
        super().setUp()
        self.bench.plan()

    def calibrate_again(self, turned_deg=0.0):
        bench = self.bench
        stored = taught(self.station, bench.sensor).store(bench.root / "calibration")
        bench.calibration = replace(stored, frame=replace(stored.frame, psi0_deg=stored.frame.psi0_deg + turned_deg))
        return bench.calibration

    def test_what_was_begun_is_dropped(self):
        bench = self.bench
        bench.take_all("calibration", until="force_4")
        bench.take_all("measure", until="s1_3")
        self.assertFalse(statics.renew(self.session, bench.calibration))
        statics.renew(self.session, self.calibrate_again())
        self.assertEqual((self.taken(), self.taken("measure")), ([], []))
        self.assertFalse(bench.payload("calibration")["renewed"])
        self.assertEqual(self.session.data["events"][-1]["type"], "readings_dropped")
        bench.take_all("calibration")
        bench.take_all("measure")
        self.assertTrue(statics.measured(self.session))

    def test_what_is_finished_stays_and_does_not_mix(self):
        bench = self.bench
        bench.take_all("calibration")
        bench.answers()
        bench.take_all("measure")
        before = statics.compare_payload(self.session)["cases"]
        self.assertFalse(statics.renew(self.session, self.calibrate_again()))
        self.assertTrue(statics.measured(self.session) and statics.calibration_done(self.session))
        self.assertEqual(statics.compare_payload(self.session)["cases"], before)
        self.assertTrue(bench.payload("calibration")["renewed"])
        for part, key in (("calibration", "check_1"), ("calibration", "force_3"), ("measure", "zero_1"), ("measure", "s2")):
            with self.assertRaisesRegex(ValueError, "老师重新标定了传感器"):
                bench.take(part, key)
        self.assertIsNone(statics.last_zero(self.session, bench.calibration.origin))

        # A new zero begins the calibration anew; the first new reading of the measurement does the same there.
        bench.take("calibration", "zero")
        self.assertEqual(self.taken(), ["zero"])
        with self.assertRaisesRegex(ValueError, "清零和自检"):
            bench.take("measure", "zero_1")
        bench.take_all("calibration", until="force_0")
        self.assertTrue(statics.measured(self.session))
        with self.assertRaisesRegex(ValueError, "请先清零"):
            bench.take("measure", "s2")
        bench.take("measure", "zero_1")
        self.assertEqual(self.taken("measure"), ["zero_1"])

    def test_the_scale_factors_of_students_change_nothing(self):
        bench = self.bench
        bench.take_all("calibration", until="force_4")
        accepted = calibration.with_scale(bench.root / "calibration", bench.calibration, {"force": 1.0, "mx": 1.0, "my": 1.0},
                                          {"session": "x"})
        self.assertFalse(statics.renew(self.session, accepted))
        self.assertTrue(statics.sensor_checked(self.session, self.station, accepted))

    def test_the_plate_was_turned(self):
        statics.recheck_condition(self.session, self.station, self.calibrate_again(turned_deg=0.4))
        self.assertTrue(statics.condition_payload(self.session)["ok"])
        turned = self.calibrate_again(turned_deg=90.0)
        statics.recheck_condition(self.session, self.station, turned)
        self.assertIn("请重新确定工况", statics.condition_payload(self.session)["problems"][0])
        statics.set_condition(self.session, statics.form(self.station)["default"], self.station, turned.frame.psi0_deg)
        self.assertTrue(statics.condition_payload(self.session)["ok"])


class LoadNowTest(BenchTest):
    TILTED = (6.54, -59.40, 35.76, -66.36, -45.00, -45.0)

    def test_weights_on_the_plate_are_seen_in_any_pose(self):
        bench = self.bench

        def now(q, *loads):
            raw = bench.sensor.still_reading(q, *loads).raw
            return statics.load_now(self.session, bench.calibration, {"raw": np.array(raw), "q_deg": np.array(q)}, 9.8)

        self.assertIsNone(now(presets.MEASURE_POSE_DEG))        # nothing to compare with yet
        bench.take("calibration", "zero")
        for q in (presets.MEASURE_POSE_DEG, self.TILTED):
            self.assertLess(np.linalg.norm(now(q)[:3]), calibration.STILL_LOADED_N / 2)
            self.assertGreater(np.linalg.norm(now(q, (100, (0, 0)))[:3]), calibration.STILL_LOADED_N)
        self.assertGreater(PLATE_KG * 9.8, 6 * calibration.STILL_LOADED_N)      # the plate itself would hide it


class TeacherListTest(BenchTest):
    def test_finished_calibrations_are_listed(self):
        bench, root = self.bench, self.bench.root / "sessions"
        self.session.data["students"] = ["1"]
        self.assertEqual(statics.student_results(root, self.station), [])
        bench.take_all("calibration")
        self.assertEqual(statics.student_results(root, self.station), [])       # measured, but nothing computed
        bench.answers()
        with mock.patch.dict(os.environ, {config.DEMO_ENV: "1"}):
            self.assertEqual(statics.student_results(root, self.station), [])   # a demo does not take real results
        broken = root / "20260101" / "000000_1_1_e1"
        broken.mkdir(parents=True)
        (broken / "session.json").write_text("{", encoding="utf-8")
        found, = statics.student_results(root, self.station)
        self.assertEqual((found["session"], found["students"], found["teacher"]),
                         (self.session.id, ["1"], bench.calibration.name))
        self.assertTrue(calibration.acceptable(found["findings"]))
        self.assertAlmostEqual(found["scale"]["my"], SCALE[4], delta=0.004)


class StaticsGateTest(unittest.TestCase):
    """The rules of fr5desk.gating that only experiment 1 has."""

    BEFORE = dict(experiment="e1", quiz_done=True, condition_ok=True, handcalc_remaining=0, theory_done=True,
                  simulation_done=True)

    def states(self, current=None, **changed):
        return {item["key"]: (item["state"], item["reason"])
                for item in gating.evaluate(gating.Inputs(**{**self.BEFORE, **changed}), current)}

    def test_nine_steps(self):
        self.assertEqual(tuple(self.states()), config.STEP_KEYS["e1"])
        self.assertEqual(len(config.STEP_KEYS["e1"]), 9)

    def test_zero_and_check_open_the_measurement(self):
        found = self.states()
        self.assertEqual(found["calibration"], ("available", ""))
        self.assertEqual(found["real"], ("locked", "请先完成传感器的清零和自检"))
        self.assertEqual(self.states(sensor_checked=True)["real"], ("available", ""))      # the rest may come later

    def test_without_a_calibration_of_the_teacher(self):
        found = self.states(sensor_problem=calibration.HOLES.missing, sensor_checked=True)
        self.assertEqual((found["calibration"], found["real"]), (("locked", calibration.HOLES.missing),) * 2)

    def test_after_the_simulation_only(self):
        self.assertEqual(self.states(simulation_done=False)["calibration"], ("locked", "请先完成仿真"))

    def test_comparison_and_results(self):
        self.assertEqual(self.states(sensor_checked=True)["compare"], ("locked", "请先测完全部工况"))
        done = dict(sensor_checked=True, completed_runs=1)
        self.assertEqual(self.states(**done)["compare"], ("available", ""))
        self.assertEqual(self.states(**done)["report"], ("locked", "请先完成：三方对照"))
        self.assertEqual(self.states(**done, compared=True)["report"], ("available", ""))


if __name__ == "__main__":
    unittest.main()
