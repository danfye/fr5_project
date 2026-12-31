"""The demo without a robot (tests/desk_demo.py): what hangs by itself, and that window and results say it is one."""

import importlib.util
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _support import REPO_ROOT
from _virtual_controller import RobotStatePkg

if RobotStatePkg is None or any(importlib.util.find_spec(name) is None for name in ("PySide6", "aiohttp")):
    raise unittest.SkipTest("needs PySide6, aiohttp and the vendor SDK (fr5-local)")

from _dynamics_harness import PAIR, QUIZ
from _statics_harness import StaticsHarness, wait
from _virtual_sensor import VirtualSensor, taught
from desk_demo import MARK, Hands, prepare
from fr5desk.calibration import PUSH


class HandsTest(unittest.TestCase):
    def setUp(self):
        self.harness = StaticsHarness()
        self.addCleanup(self.harness.close)
        sensor, desk = self.harness.sensor, self.harness.desk
        sensor.mount_push_plate(desk.place)
        taught(desk.station, sensor, PUSH).store(desk.calibration_root(PUSH))
        sensor.mount_perforated_plate()
        desk.use_calibration()
        hands = Hands(self.harness.sensor, self.harness.base)
        self.addCleanup(hands.join, 5)
        self.addCleanup(hands.done.set)
        hands.start()

    def hangs(self, *loads):
        found = lambda: [(round(1000 * load.mass_kg), (load.x_mm, load.y_mm)) for load in self.harness.sensor.loads]
        self.assertTrue(wait(lambda: found() == list(loads), 5), found())

    def test_the_weights_follow_the_page(self):
        harness = self.harness
        harness.walk("calibration")
        harness.to_pose()
        self.hangs()
        state = harness.read("/api/e1/reading", {"key": "zero"})
        self.hangs((500, (40, 20)))
        while state["calibration"]["next"] != "force_1":
            state = harness.read("/api/e1/reading", {"key": state["calibration"]["next"]})
        self.assertEqual([step["hint"] for step in state["calibration"]["steps"] if step["hint"]], [])
        self.assertTrue(state["calibration"]["checked"])
        self.hangs((100, (0, 0)))
        harness.post("/api/step", {"step": "real"})
        self.hangs()

    def test_in_maintenance(self):
        state = self.harness.teach()
        self.assertTrue(state["procedure"]["passed"], state["procedure"]["rows"])

    def test_the_plate_of_the_experiment(self):
        """Experiment 3 gets the push plate with the sand and its weight, the next group the perforated one again."""
        harness, sensor = self.harness, self.harness.sensor
        self.assertIsNone(sensor.sand)
        harness.begin("e3")
        self.assertTrue(wait(lambda: sensor.sand is not None, 5))
        self.assertEqual(sensor.sand.place, harness.desk.place)
        for path, body in (("quiz", {"answers": QUIZ}), ("condition", {"cases": PAIR}), ("theory", {}), ("simulation", {})):
            harness.post(f"/api/e3/{path}", body)
        harness.wait_state(lambda state: (state["simulation"] or {}).get("state") == "done" and not state["busy"], 30)
        harness.post("/api/step", {"step": "real"})
        harness.post("/api/e3/real/prepare")
        harness.move("/api/e3/real/arm", {"phase": "start"})
        self.hangs()
        harness.read("/api/e3/reading", {})
        self.hangs((1000, (0, 0)))
        state = harness.read("/api/e3/reading", {})
        self.assertTrue(state["measure"]["cases"][PAIR[0]]["checked"], state["measure"]["cases"][PAIR[0]]["check"])
        self.hangs()
        harness.begin("e1")
        self.assertTrue(wait(lambda: sensor.sand is None, 5))


class DemoTest(unittest.TestCase):
    def test_the_window_says_so(self):
        address = "127.{}.{}.{}".format(*(random.randint(2, 250) for _ in range(3)))
        probe = ("JSON.stringify([window.fr5desk.snapshot.app.demo, document.querySelector('.link-flag').offsetParent !== null,"
                 " window.fr5desk.snapshot.status.items[0].value, window.fr5desk.snapshot.station.robot_enabled])")
        with tempfile.TemporaryDirectory(prefix="fr5desk_demo_") as tmp:
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
            command = [sys.executable, str(REPO_ROOT / "tests" / "desk_demo.py"), "--work-dir", tmp, "--controller", address,
                       "--size", "1366x768", "--screenshot", f"{tmp}/demo.png", "--eval", probe]
            completed = subprocess.run(command, env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(completed.returncode, 0, completed.stderr[-3000:])
            self.assertEqual(json.loads(Path(tmp, "demo.json").read_text(encoding="utf-8")), [True, True, "在线", True])
            stored, = Path(tmp, "calibration").glob("*/calibration.json")       # ready for the students
            self.assertTrue(json.loads(stored.read_text(encoding="utf-8"))["demo"])

    def test_everything_done_at_once(self):
        """--finished: every step of every experiment is open from the start."""
        address = "127.{}.{}.{}".format(*(random.randint(2, 250) for _ in range(3)))
        # The experiments are taken up again half a second after the page is there: the probe waits for it.
        probe = ("(() => { const end = Date.now() + 20000; let snap; do { const ask = new XMLHttpRequest();"
                 " ask.open('GET', '/api/state', false); ask.send(); snap = JSON.parse(ask.responseText); }"
                 " while (!snap.begun.length && Date.now() < end);"
                 " return JSON.stringify([snap.begun, snap.current_step,"
                 " snap.steps.filter((step) => step.state === 'locked').length, snap.resume]); })()")
        with tempfile.TemporaryDirectory(prefix="fr5desk_demo_") as tmp:
            command = [sys.executable, str(REPO_ROOT / "tests" / "desk_demo.py"), "--finished", "--controller", address,
                       "--size", "1366x768", "--screenshot", f"{tmp}/demo.png", "--eval", probe]
            completed = subprocess.run(command, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, capture_output=True, text=True, timeout=150)
            self.assertEqual(completed.returncode, 0, completed.stderr[-3000:])
            self.assertEqual(json.loads(Path(tmp, "demo.json").read_text(encoding="utf-8")), [["e1", "e2", "e3"], "simulation", 0, None])

    def test_a_real_address_is_refused(self):
        command = [sys.executable, str(REPO_ROOT / "tests" / "desk_demo.py"), "--controller", "192.0.2.1"]
        self.assertEqual(subprocess.run(command, capture_output=True, timeout=60).returncode, 2)

    def test_the_work_directory_of_something_else_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "sessions").mkdir()
            command = [sys.executable, str(REPO_ROOT / "tests" / "desk_demo.py"), "--work-dir", tmp]
            completed = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual((completed.returncode, [path.name for path in Path(tmp).iterdir()]), (2, ["sessions"]))
            self.assertIn("something else than a demo", completed.stderr)

    def test_a_calibration_of_an_earlier_version_is_replaced(self):
        from unittest import mock

        from fr5desk import calibration, config

        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {config.DEMO_ENV: "1"}):
            work = Path(tmp)
            prepare(work, VirtualSensor())
            first = calibration.current(work / "calibration")
            prepare(work, VirtualSensor())
            self.assertEqual(calibration.current(work / "calibration").name, first.name)       # once is enough
            path = work / "calibration" / first.name / "calibration.json"
            path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "demo": False}), encoding="utf-8")
            prepare(work, VirtualSensor())
            self.assertNotEqual(calibration.current(work / "calibration").name, first.name)
            self.assertTrue((work / MARK).exists())

    def test_the_results_say_so(self):
        import io
        from unittest import mock

        import openpyxl

        from fr5desk import config, records, results, station

        with tempfile.TemporaryDirectory() as tmp:
            loaded = station.load(Path(tmp) / "none.toml")
            for value, shown in (("1", True), ("", False)):
                with mock.patch.dict(os.environ, {config.DEMO_ENV: value}):
                    session = records.Session.create(Path(tmp), station_id="1", station_sha256=None, experiment="e1", commit="test")
                # They stay those of a demo when the software is opened normally later.
                text = "演示数据，不是真实的测量结果"
                self.assertEqual(text in results.render(session, loaded, []), shown)
                part = results.Part("误差", [results.Table("", ["a"], [[results.N(1.0)]])])
                sheet = openpyxl.load_workbook(io.BytesIO(results.workbook(session, [part]))).active
                self.assertEqual(text in [cell.value for cell in sheet["A"]], shown)


if __name__ == "__main__":
    unittest.main()
