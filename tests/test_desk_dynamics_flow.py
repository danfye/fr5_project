"""Experiment 3 over HTTP on the virtual arm, force sensor and sand (tests/_dynamics_harness.py): the whole way
for the students, a push that is interrupted, what is refused at the arm, and what the teacher sets up.

The rules behind readings and pushes are in tests/test_desk_dynamics.py. Skipped without aiohttp or the vendor SDK.
"""

import importlib.util
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from _virtual_controller import RobotStatePkg

if RobotStatePkg is None or importlib.util.find_spec("aiohttp") is None:
    raise unittest.SkipTest("needs aiohttp and the vendor SDK (fr5-local)")

from _desk_harness import STATION_TOML
from _dynamics_harness import PAIR, DynamicsHarness
from _statics_harness import show, wait
from _virtual_sensor import FRAME, PUSH_KG
from fr5desk import pushing
from fr5desk.calibration import PUSH
from fr5lab.experiments.dynamics.presets import CASES


class DynamicsFlowCase(unittest.TestCase):
    calibrated, settings = True, ""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fr5desk_dynamics_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.harness = self.open()

    def open(self):
        harness = DynamicsHarness(self.root, STATION_TOML + self.settings, calibrated=self.calibrated)
        self.addCleanup(harness.close)
        return harness

    def step(self, state, key):
        item = next(item for item in state["steps"] if item["key"] == key)
        return item["state"], item["reason"]

    def refused(self, path, body=None, expect=(400, 409)):
        return self.harness.post(path, body, expect=expect)["error"]

    def runs(self, state, name=PAIR[0]):
        return state["measure"]["cases"][name]["runs"]


class StudentsTest(DynamicsFlowCase):
    def test_from_the_first_step_to_the_results(self):
        harness = self.harness
        state = harness.walk("real")
        self.assertEqual((state["experiment"], [case["key"] for case in state["condition"]["cases"]]), ("e3", PAIR))
        self.assertEqual(self.step(state, "compare"), ("locked", "请先测完两个工况"))
        self.assertEqual(self.step(state, "real")[0], "active")
        state = harness.checked()
        self.assertEqual(harness.stage(state), "zero")
        self.assertTrue(state["status"]["sensor"]["at_start"])
        self.assertIn("现在应该清零", self.refused("/api/e3/real/arm", {"phase": "push"}))
        harness.take()

        # One push the way the page goes through it.
        state = harness.push()
        run, = self.runs(state)
        self.assertEqual((run["state"], harness.stage(state)), ("waiting", "after"), show(state, "messages"))
        self.assertAlmostEqual(run["result"]["H"] / state["theory"]["cases"][PAIR[0]]["H"], 1.25, delta=0.1)
        # The virtual arm runs on the wall clock, so a busy machine makes it a few per cent slower.
        self.assertAlmostEqual(run["result"]["speed_mm_s"], 30.0, delta=3.0)
        self.assertFalse(state["status"]["low"])
        state = harness.take()
        self.assertEqual((self.runs(state)[0]["state"], harness.stage(state)), ("valid", "level"))
        curve, = harness.get("/api/e3/series/measure")["cases"][PAIR[0]]
        self.assertEqual((curve["stroke_mm"][0], curve["valid"]), (0.0, True))

        state = harness.fill()
        self.assertEqual(self.step(state, "real"), ("done", "") if self.step(state, "real")[0] == "done" else ("active", ""))
        state = harness.walk_on("compare")
        self.assertTrue(state["compare"]["passed"], show(state, "compare"))
        self.assertEqual(self.step(state, "report"), ("available", ""))
        state = harness.walk_on("end")
        self.assertTrue(state["report"]["files"]["zip"], show(state, "report"))
        directory = harness.desk.session.directory
        html = next((directory / "report").glob("实验三_*.html")).read_text(encoding="utf-8")
        for text in ("实验三（动力学）实验结果汇总", "三种结果的比较", "2026101、2026102", "测量组数"):
            self.assertTrue(text in html, text)
        self.assertEqual(len(list(directory.rglob(pushing.FORCES_CSV))), 6)
        self.look_at_the_parts(state["compare"], harness.get("/api/e3/series/compare"), html)

    def look_at_the_parts(self, compared, series, html):
        """Every figure; the curves millimetre by millimetre are in the workbook only."""
        desk = self.harness.desk
        parts = {part.title: part for part in desk.experiment.parts(desk.session, desk.station)}
        self.assertEqual(list(parts), ["实验条件", "各次测量", "三种结果的比较", "曲线图", "曲线数据（工况 1）", "曲线数据（工况 2）"])
        self.assertEqual((html.count("<img "), "曲线数据" in html), (6, False))
        row = parts["三种结果的比较"].tables[0].rows[0]
        self.assertEqual([cell.value for cell in row[2:5]], [compared["cases"][0]["rows"][0][key] for key in ("theory", "simulation", "measured")])
        table, theory = parts["曲线数据（工况 1）"].tables[0], series["cases"][PAIR[0]]["theory"]
        self.assertEqual((len(table.rows), {len(row) for row in table.rows}), (101, {len(table.columns)}))
        self.assertAlmostEqual(table.rows[40][1].value, np.interp(40.0, theory["stroke_mm"], theory["H"]), places=6)

    def test_what_the_page_draws(self):
        harness = self.harness
        state = harness.walk("simulation")
        theory = harness.get("/api/e3/series/theory")
        self.assertEqual(len(theory["cases"][PAIR[0]]["H"]), len(theory["stroke_mm"]))
        state = harness.walk_on("real")
        self.assertTrue(state["simulation"]["collision"]["ok"], show(state, "simulation"))
        simulated = harness.get("/api/e3/series/simulation")["cases"][PAIR[1]]
        sand = simulated["sand"]
        if sand is not None:                # the large files are not in the repository
            with urllib.request.urlopen(harness.base + sand["url"]) as answer:
                self.assertEqual(int(answer.headers["Content-Length"]), 8 * sand["count"] * len(sand["strokes_mm"]))
        for name in ("unknown", "..%2Findex.json"):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(f"{harness.base}/api/e3/sand/{name}")
        scene = harness.get("/api/scene")
        self.assertEqual((scene["plate"]["kind"], len(scene["shape"]["matrix"])), ("push", 16))
        self.assertEqual(scene["shape"]["box"]["sand_depth"], CASES[PAIR[0]].box.sand_depth)


class InterruptedTest(DynamicsFlowCase):
    def test_released_in_the_sand(self):
        harness = self.harness
        harness.walk("real")
        harness.checked()
        harness.take()
        state = harness.push(until=harness.deep)
        self.assertTrue(state["status"]["low"])
        self.assertEqual(([run["state"] for run in self.runs(state)], harness.stage(state)), (["failed"], "level"))
        self.assertEqual(self.refused("/api/e3/real/arm", {"phase": "start"}), pushing.IN_BOX)
        self.assertEqual(self.refused("/api/e3/levelled"), pushing.IN_BOX)
        self.assertEqual(self.refused("/api/e3/real/arm", {"phase": "push"}), pushing.IN_BOX)
        self.assertEqual(self.refused("/api/e3/check/clear"), pushing.IN_BOX)
        self.assertEqual(self.refused("/api/e3/runs/discard", {"case": PAIR[0], "number": 1}), pushing.IN_BOX)
        # The way out may be interrupted too.
        state = harness.lift(until=lambda state: state["status"]["moving"])
        # The rest without the sensor: nothing but the way out is possible then.
        harness.sensor.active = 0
        self.assertTrue(wait(lambda: harness.desk.sensor.live() is None))
        state = harness.lift() if state["status"]["low"] else state
        harness.sensor.active = 1
        self.assertTrue(wait(lambda: harness.desk.sensor.live() is not None))
        self.assertFalse(state["status"]["low"], show(state, "messages"))
        self.assertEqual(self.refused("/api/e3/lift"), pushing.NOT_IN_BOX)
        harness.post("/api/e3/levelled")
        state = harness.to_start()
        self.assertTrue(state["status"]["sensor"]["at_start"])
        self.assertEqual(harness.stage(harness.take()), "push")

    def test_the_software_is_closed_in_a_push(self):
        harness = self.harness
        harness.walk("real")
        harness.checked()
        harness.take()
        harness.push(until=harness.deep)
        session, stopped_at = harness.desk.session, list(harness.controller.q)
        cases = session.progress()["measure"]["cases"]          # as if it had ended before the result was in the records
        cases[PAIR[0]]["runs"][0].update(outcome="running", reason="")
        session.update_progress(measure={**session.progress()["measure"], "cases": cases})
        harness.close()

        self.calibrated = False             # the one of the first start is still there
        self.harness = harness = self.open()
        harness.controller.q = stopped_at
        self.assertEqual(harness.get("/api/state")["resume"]["experiments"], ["e3"])
        state = harness.post("/api/session/resume")
        run, = self.runs(state)
        self.assertEqual((run["state"], harness.stage(state), state["current_step"]), ("failed", "level", "real"))
        self.assertIn("软件中途关闭", run["text"])
        harness.post("/api/e3/real/prepare")
        self.assertEqual(self.refused("/api/e3/real/arm", {"phase": "start"}), pushing.IN_BOX)
        self.assertFalse(harness.lift()["status"]["low"])


class TooMuchForceTest(DynamicsFlowCase):
    settings = "\n[dynamics]\nforce_limit_n = 8.0\n"

    def test_the_arm_stops_and_comes_out(self):
        harness = self.harness
        harness.walk("real")
        harness.checked()
        harness.take()
        state = harness.push()
        run, = self.runs(state)
        self.assertEqual((run["state"], state["status"]["low"]), ("failed", True))
        self.assertIn("超过了 8 N", run["text"])
        # The sand still pushes as hard, and lets go on the way out: neither stops the arm again.
        state = harness.lift()
        self.assertFalse(state["status"]["low"], show(state, "messages"))


class RefusedTest(DynamicsFlowCase):
    def test_at_the_arm(self):
        harness, sensor = self.harness, self.harness.sensor
        harness.walk("simulation")
        self.assertIn("请先完成仿真", self.refused("/api/e3/reading"))
        harness.walk_on("real")
        self.assertIn("未连接", self.refused("/api/e3/real/arm", {"phase": "start"}))
        self.assertIn("phase", self.refused("/api/e3/real/arm", {"phase": "x"}))
        harness.post("/api/e3/real/prepare")
        self.assertIn("移到", self.refused("/api/e3/reading"))
        sensor.hang((500, (0, 0)))
        sensor._hung_at -= 60.0
        self.assertTrue(wait(lambda: "可能还挂着砝码" in str(harness.desk.loaded())))
        self.assertIn("可能还挂着砝码", self.refused("/api/e3/real/arm", {"phase": "start"}))
        sensor.hang()
        self.assertTrue(wait(lambda: harness.desk.loaded() is None))
        state = harness.to_start()
        self.assertTrue(state["status"]["sensor"]["at_start"])
        harness.take()
        harness.take(weight=True)
        harness.post("/api/e3/levelled")
        harness.take()
        # A weight hung back on after the zero: neither armed, nor started when it comes between arming and the press.
        sensor.hang((1000, (0, 0)))
        sensor._hung_at -= 60.0
        self.assertTrue(wait(lambda: harness.desk.loaded()))
        self.assertIn("砝码", self.refused("/api/e3/real/arm", {"phase": "push"}))
        sensor.hang()
        self.assertTrue(wait(lambda: harness.desk.loaded() is None))

        def hang():
            sensor.hang((1000, (0, 0)))
            sensor._hung_at -= 60.0
            wait(lambda: harness.desk.loaded())

        state = harness.push(armed=hang)
        self.assertEqual((self.runs(state), harness.stage(state)), ([], "push"), show(state, "messages"))
        sensor.hang()
        harness.post("/api/e3/check/clear")
        self.assertEqual(harness.stage(), "check_zero")

    def test_the_plate_is_still_in_the_sand(self):
        """Another experiment is opened while the arm stands in the box."""
        harness = self.harness
        desk = harness.desk
        harness.controller.q = list(pushing.push_poses(CASES[PAIR[0]], desk.place, [50.0])[0])
        self.assertTrue(wait(lambda: pushing.low(desk.raw_status()["q_deg"], desk.place)))
        harness.post("/api/experiment", {"experiment": "e2"})
        desk.real["connected"] = True
        desk.plate_in_sand(True)
        with self.assertRaisesRegex(ValueError, "推板还停在沙箱里"):
            desk.may_arm()
        try:
            desk.may_arm(lifting=True)
        except ValueError as error:         # the step is not open yet, which is another matter
            self.assertNotIn("沙箱", str(error))
        desk.plate_in_sand(False)
        self.assertFalse(desk.plate_left_down())

    def test_the_other_plate(self):
        """Experiment 1 needs the perforated plate, which nobody has calibrated here."""
        harness = self.harness
        harness.post("/api/experiment", {"experiment": "e1"})
        self.assertEqual(harness.get("/api/scene")["plate"]["kind"], "holes")
        self.assertIsNone(harness.desk.calibration)


class TeacherTest(DynamicsFlowCase):
    calibrated = False

    def test_the_push_plate_is_calibrated_and_the_box_found(self):
        harness = self.harness
        harness.walk("simulation")
        harness._simulation()
        self.assertIn("标定", self.step(harness.get("/api/state"), "real")[1])
        self.assertIn("维护", self.refused("/api/maintenance/dynamics/place", expect=(400, 403, 409)))
        harness.post("/api/maintenance/enter")
        self.assertIn("请先用推板标定传感器", self.refused("/api/maintenance/dynamics/place"))
        state = harness.teach()
        self.assertEqual(state["procedure"]["attachment"], PUSH.key)
        harness.post("/api/maintenance/calibration/store")
        overview = harness.get("/api/maintenance/calibration")
        holes, push = overview["plates"]
        self.assertIsNone(holes["current"])
        self.assertAlmostEqual(harness.desk.calibrations["push"].frame.psi0_deg, FRAME.psi0_deg, delta=0.5)
        self.assertAlmostEqual(harness.desk.calibrations["push"].fit.mass_kg, PUSH_KG, delta=0.02)

        settings = harness.get("/api/maintenance/dynamics")
        self.assertEqual((settings["blocked"], settings["sand_measured"], settings["library"]["fits"]), ([], False, True))
        self.assertEqual(sorted(settings["library"]["cases"] + settings["library"]["missing"]), sorted(CASES))
        # The arm still holds the plate upright where the last reading was taken: too high for the vertical plate.
        found = harness.post("/api/maintenance/dynamics/place")
        self.assertEqual(sorted(found["values"]), [f"dynamics.{key}" for key in ("push_deg", "sand_level_mm", "start_x_mm", "start_y_mm")])
        self.assertEqual({case["rake_deg"] for case in found["blocked"]}, {90})
        # New settings hold at once, for the moves the teacher makes before leaving; the arm stays connected.
        desk = harness.desk
        before, connected = desk.place, desk.real["connected"]
        values = {**desk.station.values, "dynamics.start_x_mm": before.start_mm[0] - 5.0}
        harness.post("/api/maintenance/station", {"values": values})
        self.assertEqual((desk.place.start_mm[0], desk.real["connected"], connected), (before.start_mm[0] - 5.0, True, True))
        self.assertEqual(desk.experiments["e3"].place, desk.place)
        harness.post("/api/maintenance/station", {"values": {**values, "dynamics.start_x_mm": before.start_mm[0], "robot.global_speed": 5}})
        self.assertEqual((desk.place, desk.real["connected"]), (before, False))
        harness.post("/api/maintenance/exit")
        self.assertEqual(self.step(harness.walk_on("real"), "real")[0], "active")


if __name__ == "__main__":
    unittest.main()
