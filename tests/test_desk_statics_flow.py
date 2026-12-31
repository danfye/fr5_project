"""Experiment 1 over HTTP on the virtual arm and force sensor (tests/_statics_harness.py): the whole way for
the students, what is refused at the arm, and the teacher's procedure.

The rules behind single readings are in tests/test_desk_statics.py. Skipped without aiohttp or the vendor SDK.
"""

import asyncio
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

from _virtual_controller import RobotStatePkg

if RobotStatePkg is None or importlib.util.find_spec("aiohttp") is None:
    raise unittest.SkipTest("needs aiohttp and the vendor SDK (fr5-local)")

from _statics_harness import StaticsHarness, show, wait
from _virtual_sensor import FRAME, PLATE_KG, SCALE
from fr5desk.calibration import HOLES
from fr5lab.experiments.statics.presets import MEASURE_POSE_DEG


class StaticsFlowCase(unittest.TestCase):
    calibrated = True

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fr5desk_statics_")
        self.addCleanup(tmp.cleanup)
        self.harness = StaticsHarness(Path(tmp.name), calibrated=self.calibrated)
        self.addCleanup(self.harness.close)

    def step(self, state, key):
        item = next(item for item in state["steps"] if item["key"] == key)
        return item["state"], item["reason"]

    def refused(self, path, body=None, expect=(400, 409)):
        return self.harness.post(path, body, expect=expect)["error"]


class StudentsTest(StaticsFlowCase):
    def test_from_the_first_step_to_the_results(self):
        harness = self.harness
        state = harness.walk("handcalc")
        self.assertEqual((state["experiment"], [case["key"] for case in state["condition"]["cases"]]),
                         ("e1", ["s1_1", "s1_2", "s1_3", "s1_4", "s2"]))
        state = harness.walk_on("calibration")
        self.assertTrue(state["simulation"]["passed"], show(state, "simulation"))
        curve = harness.get("/api/e1/series/simulation")["cases"]["s2"]
        self.assertEqual((len(curve["load"]), len(curve["load"][2])), (6, len(curve["time_s"])))
        self.assertEqual(self.step(state, "real"), ("locked", "请先完成传感器的清零和自检"))

        # Zero and self check are enough for the measurement; the rest of the calibration may follow later.
        harness.to_pose()
        state = harness.take("calibration", until="force_0")
        self.assertTrue(state["calibration"]["checked"])
        self.assertEqual(self.step(state, "real")[0], "available")
        state = harness.take("calibration")
        state = harness.answer()
        self.assertTrue(state["calibration"]["done"])
        self.assertEqual([row["label"] for row in state["calibration"]["findings"] if not row["passed"]], [])

        state = harness.walk_on("compare")
        self.assertTrue(state["compare"]["passed"], show(state, "compare", "cases"))
        self.assertEqual(self.step(state, "report"), ("available", ""))
        state = harness.walk_on("end")
        self.assertTrue(state["report"]["files"]["zip"], show(state, "report"))

        directory = harness.desk.session.directory
        html = next((directory / "report").glob("实验一_*.html")).read_text(encoding="utf-8")
        for text in ("实验一（静力学）实验结果汇总", "1 实验条件", "2 传感器标定", "3 三种结果的比较", "2026101、2026102"):
            self.assertTrue(text in html, text)
        with zipfile.ZipFile(next((directory / "report").glob("*.zip"))) as packed:
            names = packed.namelist()
        self.assertEqual([Path(name).suffix for name in names if "/" not in name], [".xlsx", ".html"])
        self.assertEqual(sorted(name for name in names if "/" in name), [
            "曲线图/图1 力的标定 Fz.png", "曲线图/图2 力矩的标定 Mx.png", "曲线图/图3 力矩的标定 My.png", "曲线图/图4 合力作用点.png"])
        self.assertEqual(len(list((directory / "calibration" / "readings").glob("*.csv"))), len(state["calibration"]["steps"]))
        self.assertEqual(len(list(directory.rglob("real/*.csv"))), len(state["measure"]["steps"]))

        # The teacher looks at the result and takes the scale factors over; the next group measures with them.
        harness.post("/api/maintenance/enter")
        found, = harness.get("/api/maintenance/calibration")["students"]
        self.assertEqual((found["acceptable"], found["used"], found["current"]), (True, False, True))
        harness.post("/api/maintenance/calibration/accept", {"session": found["session"]})
        overview = harness.get("/api/maintenance/calibration")
        self.assertTrue(overview["students"][0]["used"])
        holes, push = overview["plates"]
        self.assertEqual((holes["key"], holes["current"]["corrected"], push["key"], push["current"]), ("holes", True, "push", None))
        self.assertAlmostEqual(holes["current"]["scale"]["mx"], SCALE[3], delta=0.004)
        harness.post("/api/maintenance/exit")
        self.assertEqual(harness.desk.calibration.origin, found["teacher"])

    def test_at_the_arm(self):
        harness, sensor = self.harness, self.harness.sensor
        harness.walk("simulation")
        self.assertIn("请先完成仿真", self.refused("/api/e1/reading", {"key": "zero"}))
        harness.walk_on("calibration")
        self.assertIn("请先回到「传感器标定」或「实验测量」", self.refused_at_step("simulation", "/api/e1/reading", {"key": "zero"}))
        self.assertIn("未连接", self.refused("/api/e1/real/arm"))
        self.assertIsNone(harness.get("/api/state")["status"]["sensor"]["reading"])
        self.assertIn("移到测量位形", self.refused("/api/e1/reading", {"key": "zero"}))

        harness.post("/api/e1/real/prepare")
        sensor.hang((500, (0, 0)))
        sensor._hung_at -= 60.0
        self.assertTrue(wait(lambda: "可能还挂着砝码" in str(harness.desk.loaded())))
        self.assertIn("可能还挂着砝码", self.refused("/api/e1/real/arm"))
        sensor.active = 0
        self.assertTrue(wait(lambda: "没有数据" in str(harness.desk.loaded())))
        self.assertIn("传感器没有数据", self.refused("/api/e1/real/arm"))
        sensor.active = 1
        sensor.hang()
        self.assertTrue(wait(lambda: harness.desk.loaded() is None))
        state = harness.move()
        self.assertFalse(state["status"]["sensor"]["zeroed"])

        # Weights that never come to rest: the page says so, nothing else starts, the student gives up.
        sensor.swing_s = 1e6
        sensor.hang((500, (0, 0)))
        harness.post("/api/e1/reading", {"key": "zero"})
        state = harness.wait_state(lambda s: (s["status"]["sensor"]["reading"] or {}).get("reason") == "swinging", 5)
        self.assertEqual((state["busy"], state["status"]["sensor"]["reading"]["text"]), ("读数", "等砝码停止摆动"))
        self.assertIn("正在读数", self.refused("/api/e1/real/arm"))
        self.assertIn("正在读数", self.refused("/api/e1/reading", {"key": "zero"}))
        state = harness.post("/api/e1/reading/cancel")
        self.assertEqual((state["busy"], state["calibration"]["next"]), (None, "zero"))

        sensor.swing_s = 0.1
        sensor.hang()
        state = harness.read("/api/e1/reading", {"key": "zero"})
        self.assertTrue(state["calibration"]["zero"]["passed"], show(state, "calibration", "zero"))
        state = harness.wait_state(lambda s: s["status"]["sensor"]["zeroed"], 5)
        self.assertLess(abs(state["status"]["sensor"]["load"][2]), 0.1)

        # Leaving the steps at the arm releases it.
        harness.post("/api/step", {"step": "simulation"})
        self.assertFalse(harness.wait_state(lambda s: not s["real"]["connected"], 10)["real"]["connected"])

    def test_a_new_plate_is_calibrated_with_a_session_open(self):
        """The old calibration does not know the new plate; the teacher may move the arm all the same."""
        harness = self.harness
        harness.walk("simulation")
        harness.walk_on("calibration")
        harness.sensor.plate_kg += 0.3
        self.assertTrue(wait(lambda: "可能还挂着砝码" in str(harness.desk.loaded())))
        state = harness.teach()
        self.assertAlmostEqual(state["procedure"]["plate"]["mass_g"], 1000 * (PLATE_KG + 0.3), delta=5)

    def test_the_teacher_calibrates_again_with_a_session_open(self):
        """Readings of before and after do not mix; nothing the students have finished is lost."""
        harness = self.harness
        harness.walk("simulation")
        harness.walk_on("calibration")
        harness.to_pose()
        harness.take("calibration", until="force_2")

        def again():
            harness.teach()
            harness.post("/api/maintenance/calibration/store")
            return harness.post("/api/maintenance/exit")

        state = again()
        self.assertEqual((state["current_step"], state["calibration"]["next"], state["calibration"]["checked"]),
                         ("calibration", "zero", False))
        self.assertEqual(self.step(state, "real"), ("locked", "请先完成传感器的清零和自检"))

        state = harness.walk_on("compare")
        self.assertTrue(state["compare"]["passed"])
        state = again()
        self.assertEqual((state["current_step"], state["calibration"]["renewed"], state["measure"]["complete"]), ("compare", True, True))
        self.assertEqual(self.step(state, "real")[0], "done")
        self.assertIn("重新标定了传感器", self.refused_at_step("real", "/api/e1/reading", {"key": "s2"}))

    def test_the_settings_of_the_sensor_changed(self):
        """What the controller makes of the sensor is part of the calibration."""
        harness = self.harness
        harness.walk("calibration")
        config, harness.sensor.config = harness.sensor.config, [17, 0, 0, 0]
        state = harness.post("/api/e1/real/prepare")
        self.assertEqual(self.step(state, "calibration"), ("locked", "控制器中的传感器设置与标定时不同，请联系教师"))
        self.assertIn("与标定时不同", self.refused("/api/e1/real/arm"))
        harness.post("/api/step", {"step": "simulation"})
        harness.sensor.config = config
        harness.post("/api/step", {"step": "calibration"})
        self.assertEqual(self.step(harness.post("/api/e1/real/prepare"), "calibration")[0], "active")

    def moved_deg(self):
        """How far the arm stands from the measuring pose."""
        return float(np.abs(np.array(self.harness.controller.q) - MEASURE_POSE_DEG).max())

    def test_let_go_just_before_the_pose(self):
        """0.3° away is no pose for a reading: the next press has to finish the move."""
        harness = self.harness
        harness.walk("calibration")
        harness.post("/api/e1/real/prepare")
        near = list(MEASURE_POSE_DEG)
        near[0] -= 0.3
        harness.controller.q = near
        state = harness.wait_state(lambda s: abs(s["status"]["q_deg"][0] - near[0]) < 0.01, 5)
        self.assertFalse(state["status"]["sensor"]["at_pose"])
        state = harness.move()
        self.assertTrue(state["status"]["sensor"]["at_pose"])
        self.assertLess(self.moved_deg(), 0.01)

    def test_weights_hung_after_arming(self):
        harness, sensor = self.harness, self.harness.sensor
        harness.walk("calibration")
        harness.post("/api/e1/real/prepare")
        before = self.moved_deg()
        self.assertGreater(before, 1.0)

        def hang():
            sensor.hang((1000, (0, 0)))
            self.assertTrue(wait(lambda: "可能还挂着砝码" in str(harness.desk.loaded())))

        state = harness.move(armed=hang, until=lambda s: not s["status"]["armed"])
        self.assertAlmostEqual(self.moved_deg(), before)
        self.assertIn("可能还挂着砝码", state["messages"][-1]["text"])

        # The same after letting go halfway: the weights are looked for before the arm goes on.
        sensor.hang()
        self.assertTrue(wait(lambda: harness.desk.loaded() is None))
        harness.virtual_arm.move_rate_deg_s = 5.0

        def pause_and_hang():
            asyncio.run_coroutine_threadsafe(self.hold_until(lambda: self.moved_deg() < 0.5 * before), harness.loop).result(20)
            harness.wait_state(lambda s: not s["status"]["moving"], 5)
            hang()

        harness.move(armed=pause_and_hang, until=lambda s: not s["status"]["armed"])
        self.assertGreater(self.moved_deg(), 1.0)

    def test_weights_left_hanging_in_experiment_2(self):
        """Experiment 2 needs neither plate nor sensor, but the weights of experiment 1 must be off before it moves."""
        from _desk_harness import QUIZ, DeskHarness
        from fr5desk import kinematics
        from fr5lab.experiments.kinematics import handcalc

        harness, sensor, desk = self.harness, self.harness.sensor, self.harness.desk

        def arm(phase="start"):
            return self.refused("/api/e2/real/arm", {"phase": phase})

        harness.walk("calibration")
        harness.to_pose()
        harness.post("/api/experiment", {"experiment": "e2"})
        harness.post("/api/e2/quiz", {"answers": QUIZ})
        harness.post("/api/e2/condition", {"preset": "B"})
        DeskHarness._handcalc(harness, kinematics, handcalc)
        harness.post("/api/e2/theory")
        DeskHarness._simulation(harness)
        harness.post("/api/step", {"step": "real"})
        harness.post("/api/e2/real/prepare")
        standing = list(harness.controller.q)

        def armed(state):
            return state["status"]["armed"]

        # Against the teacher's calibration, before anything was read for experiment 1.
        sensor.hang((1000, (40, 20)), (1000, (-40, -20)))
        self.assertTrue(wait(lambda: desk.weights_left()))
        self.assertIn("可能还挂着砝码", arm())
        sensor.active = 0                       # this experiment does without the sensor, as long as nothing was hung
        self.assertTrue(wait(lambda: desk.weights_left() is None))
        sensor.active = 1
        sensor.hang()
        self.assertTrue(wait(lambda: desk.sensor.live() is not None and desk.weights_left() is None))

        # Against the unloaded reading of the group: the lightest weight is seen, and a silent sensor is no answer.
        harness.post("/api/experiment", {"experiment": "e1"})
        harness.post("/api/e1/real/prepare")
        harness.read("/api/e1/reading", {"key": "zero"})
        harness.post("/api/experiment", {"experiment": "e2"})
        harness.post("/api/e2/real/prepare")
        sensor.hang((100, (0, 0)))
        self.assertTrue(wait(lambda: desk.weights_left()))
        self.assertIn("可能还挂着砝码", arm())
        sensor.hang()
        sensor.active = 0
        self.assertTrue(wait(lambda: "没有数据" in str(desk.weights_left())))
        self.assertIn("传感器没有数据", arm())
        sensor.active = 1
        self.assertTrue(wait(lambda: desk.weights_left() is None))

        # Hung after arming: the arm does not start, neither to the start nor on the trajectory.
        def hang():
            sensor.hang((500, (0, 0)))
            self.assertTrue(wait(lambda: desk.weights_left()))

        state = harness.move("/api/e2/real/arm", {"phase": "start"}, armed=hang, until=lambda s: not armed(s))
        self.assertIn("可能还挂着砝码", state["messages"][-1]["text"])
        self.assertEqual(list(harness.controller.q), standing)

        # With the plate taken off the sensor is pulled less than with the empty plate: that is how it should be.
        sensor.hang()
        sensor.plate_kg = 0.0
        self.assertTrue(wait(lambda: desk.weights_left() is None))
        state = harness.move("/api/e2/real/arm", {"phase": "start"}, until=lambda s: s["status"]["phase"] == "at_start" and not armed(s))
        self.assertEqual(state["real"]["phase"], "at_start")
        there = list(harness.controller.q)
        harness.move("/api/e2/real/arm", {"phase": "trajectory"}, armed=lambda: (setattr(sensor, "plate_kg", PLATE_KG), hang()),
                     until=lambda s: not armed(s))
        self.assertEqual(list(harness.controller.q), there)
        self.assertEqual(self.harness.get("/api/state")["real"]["runs"], [])

    async def hold_until(self, reached):
        """Hold on the connection that has the button already; let go once ``reached()``."""
        motion = self.harness.desk.motion
        await asyncio.to_thread(motion.hold, True)
        try:
            for _ in range(400):
                motion.page_beat()
                await asyncio.sleep(0.02)
                if reached():
                    return
            raise AssertionError("the arm did not get there")
        finally:
            await asyncio.to_thread(motion.hold, False)

    def refused_at_step(self, step, path, body):
        self.harness.post("/api/step", {"step": step})
        try:
            return self.refused(path, body)
        finally:
            self.harness.post("/api/step", {"step": "calibration"})

    def test_going_on_after_the_software_was_closed(self):
        harness = self.harness
        harness.walk("calibration")
        harness.to_pose()
        harness.take("calibration", until="force_0")
        root = harness.root
        harness.close()
        again = StaticsHarness(root, calibrated=False)
        self.addCleanup(again.close)
        self.assertEqual(again.get("/api/state")["resume"]["experiments"], ["e1"])
        state = again.post("/api/session/resume")
        self.assertEqual((state["experiment"], state["current_step"], state["calibration"]["next"]), ("e1", "calibration", "force_0"))
        self.assertTrue(state["calibration"]["checked"])
        self.assertIsNotNone(again.desk.calibration)

    def test_the_experiments_do_not_mix(self):
        harness = self.harness
        harness.walk("condition")
        for path in ("/api/e2/condition", "/api/e2/real/arm"):
            self.assertIn("现在打开的是实验一", self.refused(path, {"phase": "start"}))
        harness.post("/api/experiment", {"experiment": "e2"})
        self.assertIn("现在打开的是实验二", self.refused("/api/e1/reading", {"key": "zero"}))
        self.assertIn("现在打开的是实验二", self.refused("/api/e1/condition", {}))


class WithoutCalibrationTest(StaticsFlowCase):
    calibrated = False

    def test_the_teacher_calibrates_first(self):
        harness = self.harness
        harness.walk("simulation")
        state = harness._simulation()
        self.assertEqual(self.step(state, "calibration"), ("locked", "传感器还没有标定，请联系教师"))
        self.assertIn("请先进入教师维护", self.refused("/api/maintenance/calibration/begin"))

        state = harness.teach()
        procedure = state["procedure"]
        self.assertTrue(procedure["passed"], [row for row in procedure["rows"] or [] if not row["passed"]])
        self.assertAlmostEqual(procedure["plate"]["mass_g"], 1000 * PLATE_KG, delta=5)
        self.assertAlmostEqual(procedure["plate"]["psi0_deg"], FRAME.psi0_deg, delta=1)
        self.assertIsNone(harness.desk.calibration)         # only once the teacher takes it
        self.assertEqual(harness.post("/api/maintenance/calibration/back")["procedure"]["next"], "weight")
        self.assertIn("读数还没有测完", self.refused("/api/maintenance/calibration/store"))
        harness.sensor.hang((1000, (0, 0)))
        harness.read("/api/maintenance/calibration/reading", {})
        harness.sensor.hang()
        harness.post("/api/maintenance/calibration/store")
        state = harness.post("/api/maintenance/exit")
        # The load cases were made without knowing how the plate is turned, which moves J4 in the sensor frame.
        self.assertIn("请重新确定工况", state["condition"]["problems"][0])
        self.assertEqual(self.step(state, "calibration"), ("locked", "请先完成：仿真计算"))
        state = harness.walk_on("calibration")
        self.assertEqual(self.step(state, "calibration")[0], "active")
        stored = json.loads(next(harness.desk.calibration_root(HOLES).glob("*/calibration.json")).read_text(encoding="utf-8"))
        self.assertEqual(len(stored["readings"]), 11)

    def test_a_calibration_file_that_cannot_be_read(self):
        harness = self.harness
        harness.install_calibration()
        path = next(harness.desk.calibration_root(HOLES).glob("*/calibration.json"))
        path.write_text("{", encoding="utf-8")
        with self.assertLogs("fr5desk", "WARNING"):
            harness.desk.use_calibration()
        harness.walk("simulation")
        self.assertEqual(self.step(harness._simulation(), "calibration"), ("locked", "传感器的标定文件不能用，请联系教师"))
        harness.post("/api/maintenance/enter")
        self.assertIn("读不出来", harness.get("/api/maintenance/calibration")["plates"][0]["error"])


if __name__ == "__main__":
    unittest.main()
