"""Going through experiment 2 (plan WP2): what the hand calculation is given, the latest run, a failed
simulation, a run that cannot be aligned, and going on after the software was killed."""

import asyncio
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from _support import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

NEEDS_DESK = unittest.skipUnless(importlib.util.find_spec("aiohttp") and importlib.util.find_spec("akai_fr_xmlrpc"),
                                 "needs aiohttp and the vendor SDK (fr5-local)")
HAVE_QT = importlib.util.find_spec("PySide6") is not None


def printed_matrix(q: np.ndarray) -> np.ndarray:
    """The forearm's direction cosines by the formula the page prints (joint angles in radians)."""
    source = (REPO_ROOT / "src" / "desk" / "static" / "js" / "exp_kinematics.js").read_text(encoding="utf-8")
    body = re.search(r"\\mathbf A=\\begin\{bmatrix\}(.*?)\\end\{bmatrix\}", source.replace("\\\\", "\\")).group(1)
    values = {"s_1": np.sin(q[0]), "c_1": np.cos(q[0]), "s_{23}": np.sin(q[1] + q[2]), "c_{23}": np.cos(q[1] + q[2])}

    def entry(text: str) -> float:
        if text in ("0", "1"):
            return float(text)
        sign, factors = re.fullmatch(r"(-?)((?:[sc]_(?:1|\{23\}))+)", text).groups()
        return (-1.0 if sign else 1.0) * float(np.prod([values[f] for f in re.findall(r"[sc]_(?:1|\{23\})", factors)]))

    return np.array([[entry(text.strip()) for text in row.split("&")] for row in re.split(r"\\+\s+", body)])


def by_hand(given: dict) -> dict:
    """The items of the hand calculation from the numbers on the page alone, base point by base point."""
    q = np.radians(np.round(given["q_deg"], 3))
    qd, qdd = (np.radians(np.round(given[key], 3)) for key in ("qd_deg_s", "qdd_deg_s2"))
    centres, k = np.array(given["centers_mm"]), np.array(given["axes"])
    p = centres[2] + printed_matrix(q) @ given["link_zero_mm"]
    items, r = {"position": p}, p - centres
    v = [qd[i] * np.cross(k[i], r[i]) for i in range(3)]
    for i in range(3):
        items[f"velocity_J{i + 1}"] = v[i]
        items[f"tangential_J{i + 1}"] = np.linalg.norm(qdd[i] * np.cross(k[i], r[i]))
        items[f"normal_J{i + 1}"] = np.linalg.norm(qd[i] ** 2 * np.cross(k[i], np.cross(k[i], r[i])))
    items["velocity"] = sum(v)
    # J2 -> J3 -> J4: a_B = a_A + eps x r + omega x (omega x r); the turntable carries J2 on a circle about J1.
    w1, e1 = qd[0] * k[0], qdd[0] * k[0]
    w2, e2 = w1 + qd[1] * k[1], e1 + qdd[1] * k[1] + np.cross(w1, qd[1] * k[1])
    w3, e3 = w2 + qd[2] * k[2], e2 + qdd[2] * k[2] + np.cross(w2, qd[2] * k[2])
    a = np.zeros(3)
    for omega, epsilon, arm in ((w1, e1, centres[1] - centres[0]), (w2, e2, centres[2] - centres[1]), (w3, e3, p - centres[2])):
        a = a + np.cross(epsilon, arm) + np.cross(omega, np.cross(omega, arm))
    items["acceleration"] = a
    return items


class GivenQuantitiesTest(unittest.TestCase):
    """AC2.1"""

    def session(self, condition: dict, group: str):
        from fr5desk import kinematics
        from fr5desk.records import Session

        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        session = Session.create(Path(root.name), station_id="T", station_sha256=None, group=group, students=["s"],
                                 experiment="e2", commit="test")
        kinematics.set_condition(session, condition)
        return kinematics, session

    def test_the_page_gives_enough_to_find_every_answer(self):
        from fr5lab.experiments.kinematics import handcalc

        start = [12.0, -70.0, 45.0, -67.68, -85.87, -136.24]
        instants = set()
        for condition in ({"preset": "A"}, {"preset": "B"}, {"preset": "B", "amplitudes_deg": [20, 25], "start_deg": start},
                          {"preset": "A", "amplitudes_deg": [30], "start_deg": start}):
            for group in range(12):
                kinematics, session = self.session(condition, str(group))
                payload = json.loads(json.dumps(kinematics.handcalc_payload(session)))
                instants.add(payload["time_s"])
                answers = handcalc.answers(kinematics.planned(session).trajectory, kinematics._question(session).index)
                found = by_hand(payload)
                self.assertEqual({item["key"] for item in payload["items"]}, set(answers))
                for key, answer in answers.items():
                    error = np.abs(np.atleast_1d(found[key]) - answer).max() / max(np.linalg.norm(answer), 1.0)
                    self.assertLess(error, 1e-3, (condition, group, key, found[key], answer))
        self.assertGreater(len(instants), 4)

    def test_the_position_of_j4_is_not_handed_out(self):
        kinematics, session = self.session({"preset": "B"}, "1")
        payload = kinematics.handcalc_payload(session)
        self.assertEqual(set(payload), {"index", "time_s", "point", "q_deg", "qd_deg_s", "qdd_deg_s2", "centers_mm", "axes",
                                        "link_zero_mm", "items", "remaining", "unlocked"})
        self.assertEqual((len(payload["centers_mm"]), len(payload["axes"])), (3, 3))
        self.assertEqual(payload["link_zero_mm"], [-395.0, 138.0, 0.0])
        text = json.dumps(payload)
        j4 = by_hand(payload)["position"]
        for value in j4:
            self.assertNotIn(f"{abs(value):.1f}"[:-1], text)

    def test_a_session_with_three_answered_questions_stays_valid(self):
        """Sessions from before the fourth question open with their answers."""
        kinematics, session = self.session({"preset": "A"}, "1")
        session.data["quiz"] = {"answers": {"q1": "a", "q2": "b", "q3": "a"}, "correct": 3, "total": 3}
        self.assertEqual(kinematics.prepare_payload(session)["correct"], 3)
        with self.assertRaisesRegex(ValueError, "还有 1 道"):
            kinematics.submit_quiz(session, {"q1": "a", "q2": "b", "q3": "a"})


class HarnessCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fr5desk_flow_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def harness(self, **options):
        from _desk_harness import DeskHarness

        harness = DeskHarness(self.root, **options)
        self.addCleanup(harness.close)
        return harness

    def step(self, state, key):
        return next(item for item in state["steps"] if item["key"] == key)

    def report_text(self, harness):
        from fr5desk import report

        return report.render(harness.desk.session, harness.desk.station)


@NEEDS_DESK
class LatestRunTest(HarnessCase):
    """AC2.2: comparison, analysis and report are always about the same run."""

    def test_a_new_run_replaces_the_old_one_everywhere(self):
        from _desk_harness import ANALYSIS

        harness = self.harness()
        state = harness.walk("end")
        self.assertEqual((state["compare"]["run"], state["report"]["ready"]), (1, True))
        harness.post("/api/step", {"step": "real"})
        state = harness.run_trajectory()
        state = harness.wait_state(lambda s: len(s["real"]["runs"]) == 2)
        self.assertEqual(self.step(state, "report")["state"], "locked")         # not with the report of run 1
        self.assertIn("重新保存", self.step(state, "report")["reason"])
        harness.post("/api/step", {"step": "report"}, expect=(409,))

        state = harness.post("/api/step", {"step": "compare"})
        self.assertEqual(state["compare"]["run"], 2)
        self.assertEqual((state["compare"]["analysis"], state["compare"]["analysis_done"]), (ANALYSIS, False))
        self.assertIsNone(state["report"])
        self.assertEqual(self.step(state, "report")["state"], "locked")
        state = harness.post("/api/e2/compare/analysis", {"text": ANALYSIS})
        self.assertTrue(state["compare"]["analysis_done"])
        harness.post("/api/step", {"step": "report"})
        state = harness.post("/api/e2/report/export")
        self.assertIn("采用第 2 次运行", self.report_text(harness))
        exported = harness.desk.session.directory / state["report"]["files"]["html"].removeprefix("/files/")
        self.assertIn("采用第 2 次运行", exported.read_text(encoding="utf-8"))

        # The student's own choice holds until the next run, and asks for the analysis again.
        harness.post("/api/step", {"step": "compare"})
        state = harness.post("/api/e2/compare/select", {"run": 1})
        self.assertEqual((state["compare"]["run"], state["compare"]["analysis_done"], state["report"]), (1, False, None))
        harness.post("/api/e2/compare/analysis", {"text": ANALYSIS})
        harness.post("/api/step", {"step": "report"})
        state = harness.post("/api/step", {"step": "compare"})
        self.assertEqual((state["compare"]["run"], state["compare"]["analysis_done"]), (1, True))
        self.assertIn("采用第 1 次运行", self.report_text(harness))

    def test_a_report_without_the_hand_calculation_says_so(self):
        harness = self.harness()
        harness.walk("handcalc")
        state = harness.walk_on("end", skip=("handcalc",))
        self.assertEqual([item["key"] for item in state["steps"] if not item["done"]], ["handcalc"])
        self.assertEqual([part["name"] for part in state["report_outline"] if not part["ok"]], ["手算核对"])
        self.assertIn("没有提交手算结果", self.report_text(harness))

        # One item of six: the others stay blank.
        values = {harness.get("/api/state")["handcalc"]["items"][0]["key"]: [1.0, 2.0, 3.0]}
        harness.post("/api/e2/handcalc", {"values": values})
        text = self.report_text(harness)
        self.assertNotIn("没有提交手算结果", text)
        self.assertNotIn("<td class='num'>— %", text)
        self.assertEqual(text.split("3 手算核对")[1].split("4 理论计算")[0].count(" %"), 1)

    def test_a_changed_analysis_needs_a_new_export(self):
        harness = self.harness()
        harness.walk("end")
        harness.post("/api/step", {"step": "compare"})
        from _desk_harness import ANALYSIS

        self.assertIsNotNone(harness.post("/api/e2/compare/analysis", {"text": ANALYSIS})["report"])    # nothing new in it
        self.assertIsNone(harness.post("/api/e2/compare/analysis", {"text": "误差来自滞后。"})["report"])

    def test_a_run_recorded_after_the_student_went_on_still_counts(self):
        """The arm stands before the run's data are worked out; the comparison may be opened in between."""
        from fr5desk import kinematics

        harness = self.harness()
        harness.walk("compare")
        harness.post("/api/step", {"step": "real"})
        finish, seen = kinematics.finish_run, []

        def slowly(session, fingerprint, record):
            deadline = time.monotonic() + 10
            while harness.desk.current_step != "compare" and time.monotonic() < deadline:
                if not harness.desk.motion.status()["moving"] and not seen:
                    seen.append(True)
                    self.opening = harness.loop.run_in_executor(None, harness.post, "/api/step", {"step": "compare"})
                time.sleep(0.02)
            return finish(session, fingerprint, record)

        with mock.patch.object(kinematics, "finish_run", slowly):
            try:
                harness.run_trajectory()
            finally:
                state = harness.wait_state(lambda s: len(s["real"]["runs"]) == 2 and s["compare"]["run"] == 2, 30)
        self.assertEqual((seen, state["current_step"]), ([True], "compare"))

    def test_a_run_that_cannot_be_aligned_is_not_judged(self):
        from fr5lab.plotting import kinematics as three_way

        harness = self.harness()
        harness.walk("real")
        with mock.patch.object(three_way, "estimate_lag", lambda *args: None):
            harness.run_trajectory()
            state = harness.post("/api/step", {"step": "compare"})
            result = state["compare"]
            self.assertEqual({row["passed"] for row in result["rows"] if row["source"] == "实测"}, {None})
            self.assertEqual({row["passed"] for row in result["rows"] if row["source"] == "仿真"}, {True})
            self.assertIsNone(result["lag"]["value"])
            self.assertFalse(result["passed"])
            curves = harness.get("/api/e2/series/compare")["curves"]
            self.assertEqual([entry["threshold_meas"] for entry in curves.values()], [None] * 3)
            self.assertNotIn(None, [entry["threshold_sim"] for entry in curves.values()])
            section = self.report_text(harness).split("<h2>7 三方对照</h2>")[1].split("</table>")[0]
        self.assertIn("它与理论曲线的时间没有对上，误差不作判定", section)
        self.assertEqual(section.count("不作判定</td>"), 3)
        self.assertNotIn("合格", section)


@NEEDS_DESK
class LeavingTheRealStepTest(HarnessCase):
    """The arm is released when the student leaves the step, whatever is clicked meanwhile."""

    def leave(self, during):
        """Go on to the comparison and call ``during(harness)`` while its figures are drawn."""
        from fr5desk import compare

        harness = self.harness()
        harness.walk("real")
        harness.run_trajectory()
        build, seen = compare.build, []

        def slowly(*args):
            seen.append(during(harness))
            return build(*args)

        with mock.patch.object(compare, "build", slowly):
            state = harness.post("/api/step", {"step": "compare"})
        self.assertEqual((len(seen), state["current_step"]), (1, "compare"))
        return harness, state

    def test_an_arm_brought_back_while_the_figures_are_drawn(self):
        def click(harness):
            for path, body in (("prepare", None), ("enable", None), ("arm", {"phase": "start"})):
                state = harness.post(f"/api/e2/real/{path}", body)
            self.assertEqual(state["real"]["armed"], "start")

        harness, state = self.leave(click)
        self.assertEqual((state["real"]["connected"], state["real"]["armed"]), (False, None))
        self.assertIsNone(harness.desk.motion._arm)

    def test_connecting_that_ends_after_the_student_left(self):
        """The release waits for it instead of leaving the arm connected behind its back."""
        harness = self.harness()
        harness.walk("real")
        prepare, begun, asked = harness.desk.motion.prepare, threading.Event(), []

        def slowly():
            begun.set()
            time.sleep(0.6)
            return prepare()

        with mock.patch.object(harness.desk.motion, "prepare", slowly):
            thread = threading.Thread(target=lambda: asked.append(harness.post("/api/e2/real/prepare")))
            thread.start()
            self.assertTrue(begun.wait(5))
            state = harness.post("/api/step", {"step": "simulation"})
            thread.join(10)
        self.assertEqual(len(asked), 1)
        self.assertEqual((state["current_step"], state["real"]["connected"]), ("simulation", False))
        self.assertIsNone(harness.desk.motion._arm)

    def test_a_run_that_ends_while_the_arm_is_released(self):
        """The figures of run 1 are drawn already; the page still opens with run 2."""
        harness = self.harness()
        harness.walk("real")
        harness.run_trajectory()
        release = harness.desk.release_arm

        async def and_run_2_is_recorded():
            runs = harness.desk.session.progress()["runs"]
            directory = harness.desk.session.directory / runs[0]["dir"]
            shutil.copytree(directory, directory.with_name("run_2"))
            harness.desk.session.update_progress(runs=[*runs, {**runs[0], "index": 2, "dir": str(Path(runs[0]["dir"]).with_name("run_2"))}])
            await release()

        with mock.patch.object(harness.desk, "release_arm", and_run_2_is_recorded):
            state = harness.post("/api/step", {"step": "compare"})
        self.assertEqual((state["current_step"], state["compare"]["run"]), ("compare", 2))

    def test_away_from_the_step_the_arm_stays_out_of_reach(self):
        harness = self.harness()
        harness.walk("real")
        harness.post("/api/step", {"step": "simulation"})
        for path in ("prepare", "enable", "arm"):
            answer = harness.post(f"/api/e2/real/{path}", {"phase": "start"}, expect=(400,))
            self.assertIn("请先回到「实机」", answer["error"])
        self.assertIsNone(harness.desk.motion._arm)


@NEEDS_DESK
class RunWithoutDataTest(HarnessCase):
    def test_a_run_without_live_data_does_not_count(self):
        from fr5desk import kinematics

        harness = self.harness()
        harness.walk("real")
        finish = kinematics.finish_run

        def without(session, fingerprint, record):
            record.frames.clear()
            return finish(session, fingerprint, record)

        with mock.patch.object(kinematics, "finish_run", without):
            asyncio.run_coroutine_threadsafe(harness._hold_run(), harness.loop).result(90)
        state = harness.get("/api/state")
        self.assertEqual([run["outcome"] for run in state["real"]["runs"]], ["failed"])
        self.assertIn("没有收到实测数据", state["real"]["runs"][0]["reason"])
        self.assertEqual(self.step(state, "compare")["state"], "locked")


@NEEDS_DESK
class FailedSimulationTest(HarnessCase):
    def test_a_failed_simulation_keeps_the_arm_locked_until_one_works(self):
        """AC2.4"""
        from fr5desk import kinematics

        harness = self.harness()
        state = harness.walk("simulation")
        broken = self.root / "broken.py"
        broken.write_text("raise SystemExit('libChrono_core.so 打不开')", encoding="utf-8")
        with mock.patch.object(kinematics, "CHRONO_SOLVER", broken):
            state = harness._simulation()
        self.assertEqual(state["simulation"]["state"], "failed")
        self.assertEqual((self.step(state, "simulation")["done"], self.step(state, "real")["state"]), (False, "locked"))
        harness.post("/api/step", {"step": "real"}, expect=(409,))
        with self.assertRaises(Exception):
            harness.get("/api/e2/series/simulation")
        check = next(item for item in harness.get("/api/maintenance/diagnostics")["checks"] if item["label"] == "仿真计算")
        self.assertFalse(check["ok"])
        self.assertIn("libChrono_core.so 打不开", check["detail"])
        self.assertIn("未完成", self.report_text(harness).split("<h2>5 仿真</h2>")[1].split("<h2>")[0])

        state = harness._simulation()
        self.assertEqual((state["simulation"]["state"], self.step(state, "real")["state"]), ("done", "available"))
        checks = harness.get("/api/maintenance/diagnostics")["checks"]
        self.assertNotIn("上次仿真失败", json.dumps(checks, ensure_ascii=False))

    def test_a_full_disk_does_not_leave_the_simulation_running_for_ever(self):
        harness = self.harness()
        harness.walk("simulation")
        with mock.patch.object(harness.desk.session, "update_progress", side_effect=OSError("no space left")):
            harness.post("/api/e2/simulation", expect=(500,))
        self.assertIsNone(harness.desk.busy)
        self.assertEqual(harness._simulation()["simulation"]["state"], "done")

    def test_an_earlier_result_does_not_stand_in_for_a_failed_solve(self):
        from fr5desk import kinematics

        harness = self.harness()
        harness.walk("real")
        session = harness.desk.session
        with mock.patch.object(kinematics, "CHRONO_SOLVER", self.root / "missing.py"):
            state = harness._simulation()
        self.assertEqual(state["simulation"]["state"], "failed")
        self.assertIsNone(kinematics.simulation_table(session))


# A desk on the virtual arm in a process of its own, brought to the point where it gets killed.
VICTIM = """
import sys, threading, time
from pathlib import Path
sys.path.insert(0, {tests!r})
from _desk_harness import DeskHarness

harness = DeskHarness(Path(sys.argv[1]))
if sys.argv[2] == "simulation":
    from fr5desk import kinematics
    slow = Path(sys.argv[1]) / "slow.py"
    slow.write_text("import time; time.sleep(3)", encoding="utf-8")
    kinematics.CHRONO_SOLVER = slow
    harness.walk("simulation")
    harness.post("/api/e2/simulation")
    harness.wait_state(lambda s: s["simulation"]["state"] == "running")
else:
    harness.walk("real")
    threading.Thread(target=harness.run_trajectory, daemon=True).start()
    harness.wait_state(lambda s: s["real"]["phase"] == "running")
    time.sleep(0.5)
print("now", flush=True)
time.sleep(60)
"""


@NEEDS_DESK
class ResumeTest(HarnessCase):
    """AC2.3"""

    def kill_during(self, step):
        victim = subprocess.Popen([sys.executable, "-c", VICTIM.format(tests=str(REPO_ROOT / "tests")), str(self.root), step],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(victim.stderr.close)
        self.addCleanup(victim.stdout.close)
        self.addCleanup(victim.kill)
        said = next((line for line in victim.stdout if line.strip() == "now"), None)       # the SDK prints there too
        self.assertIsNotNone(said, "" if said else victim.stderr.read()[-3000:])
        victim.send_signal(signal.SIGKILL)
        victim.wait(10)

    def session_file(self):
        return max(self.root.glob("sessions/*/*/session.json"))

    def test_killed_during_the_simulation_or_a_run_the_experiment_reaches_its_report(self):
        for step in ("simulation", "real"):
            with self.subTest(step):
                shutil.rmtree(self.root / "sessions", ignore_errors=True)
                self.kill_during(step)
                harness = self.harness()
                state = harness.get("/api/state")
                self.assertIsNone(state["session"])
                self.assertRegex(state["resume"]["started_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d")
                self.assertNotIn("2026101", json.dumps(state))          # whose it is stays unsaid
                state = harness.post("/api/session/resume")
                self.assertEqual((state["resume"], state["current_step"]), (None, step))
                self.assertFalse(state["real"]["connected"])
                if step == "simulation":        # not 「正在仿真」 for ever
                    self.assertIsNone(state["simulation"])
                self.assertEqual(self.step(state, "real")["state"], "locked" if step == "simulation" else "active")
                self.assertEqual(self.step(state, step)["done"], False)
                self.assertEqual(state["real"]["runs"], [])
                state = harness.walk_on("end")
                self.assertTrue(state["report"]["ready"])
                self.assertIn("采用第 1 次运行", self.report_text(harness))
                harness.post("/api/session/resume", expect=(400,))      # one is open

    def test_a_damaged_or_foreign_file_is_not_offered(self):
        harness = self.harness()
        harness.walk("condition")
        path = self.session_file()
        good = path.read_text(encoding="utf-8")
        begun = json.loads(good)
        begun.update(conditions=["x"], current_condition="x", progress={"x": []})
        for text in (good[:len(good) // 2], "", "[]", good.replace("fr5desk.session/1", "fr5desk.session/9"),
                     good.replace('"progress": {}', '"progress": []'), json.dumps(begun)):
            with self.subTest(text[:20]):
                self.assertNotEqual(text, good)
                path.write_text(text, encoding="utf-8")
                with self.assertLogs("fr5desk.records", "WARNING"):
                    harness = self.harness()
                self.assertIsNone(harness.get("/api/state")["resume"])
                harness.post("/api/session/resume", expect=(400,))
                self.assertEqual(self.step(harness.walk("handcalc"), "handcalc")["state"], "active")
                shutil.rmtree(max(self.root.glob("sessions/*/*")))      # the one just begun

    def test_a_file_that_turns_out_damaged_when_it_is_opened(self):
        harness = self.harness()
        harness.walk("handcalc")
        path = self.session_file()
        good = json.loads(path.read_text(encoding="utf-8"))
        shape = good["current_condition"]
        for key, value in (("simulation", "x"), ("condition", {"duration_s": 2}), ("handcalc", "x"), ("runs", 1)):
            with self.subTest(key):
                damaged = json.loads(json.dumps(good))
                damaged["progress"][shape][key] = value
                path.write_text(json.dumps(damaged), encoding="utf-8")
                harness = self.harness()
                self.assertIsNotNone(harness.get("/api/state")["resume"])
                with self.assertLogs("fr5desk", "ERROR"):
                    answer = harness.post("/api/session/resume", expect=(400,))
                self.assertEqual(answer["error"], "上次的实验不能继续，请开始新实验")
                state = harness.get("/api/state")
                self.assertEqual((state["resume"], state["session"]), (None, None))
                self.assertEqual(self.step(harness.walk("handcalc"), "handcalc")["state"], "active")
                shutil.rmtree(max(self.root.glob("sessions/*/*")))      # the one just begun

    def test_a_full_disk_or_a_second_click_leaves_the_experiment_to_be_opened(self):
        harness = self.harness()
        harness.walk("handcalc")
        harness = self.harness()
        with mock.patch.object(harness.desk.last_session, "event", side_effect=OSError("no space left")):
            harness.post("/api/session/resume", expect=(500,))
        state = harness.get("/api/state")
        self.assertEqual((state["session"], harness.desk.busy), (None, None))
        self.assertIsNotNone(state["resume"])

        release, answers = harness.desk.release_arm, []

        async def slowly():
            await asyncio.sleep(0.5)
            await release()

        with mock.patch.object(harness.desk, "release_arm", slowly):
            first = threading.Thread(target=lambda: answers.append(harness.post("/api/session/resume")))
            first.start()
            harness.wait_state(lambda s: harness.desk.busy)
            self.assertIn("请稍候", harness.post("/api/session/resume", expect=(400,))["error"])
            first.join(20)
        self.assertEqual((len(answers), answers[0]["current_step"]), (1, "handcalc"))

    def test_only_an_unfinished_last_experiment_is_offered(self):
        harness = self.harness()
        self.assertIsNone(harness.get("/api/state")["resume"])
        harness.post("/api/session", {"students": ["1"]})
        self.assertIsNone(self.harness().get("/api/state")["resume"])          # nothing done in it
        harness.post("/api/e2/quiz", {"answers": {"q1": "a", "q2": "b", "q3": "a", "q4": "b"}})
        self.assertIsNotNone(self.harness().get("/api/state")["resume"])
        harness.walk_on("end")
        self.assertIsNone(self.harness().get("/api/state")["resume"])          # its report is exported
        harness.post("/api/step", {"step": "condition"})
        harness.post("/api/e2/condition", {"preset": "A"})
        state = self.harness().post("/api/session/resume")                      # went on with another condition
        self.assertEqual((state["condition"]["preset"], state["current_step"]), ("A", "condition"))

    def test_an_experiment_begun_by_mistake_does_not_hide_the_unfinished_one(self):
        harness = self.harness()
        harness.walk("handcalc")
        begun = harness.desk.session.id
        for _ in range(2):          # 「开始实验」 out of habit after each crash
            harness = self.harness()
            harness.post("/api/session", {"students": ["1"]})
            self.assertNotEqual(harness.desk.session.id, begun)
        harness = self.harness()
        self.assertEqual(harness.post("/api/session/resume")["current_step"], "handcalc")
        self.assertEqual(harness.desk.session.id, begun)

    def test_a_run_after_the_export_leaves_something_to_do(self):
        harness = self.harness()
        harness.walk("end")
        harness.post("/api/step", {"step": "real"})
        harness.run_trajectory()
        self.assertIsNone(harness.wait_state(lambda s: len(s["real"]["runs"]) == 2)["report"])
        harness = self.harness()
        self.assertEqual(harness.post("/api/session/resume")["current_step"], "real")
        self.assertEqual(harness.post("/api/step", {"step": "compare"})["compare"]["run"], 2)

    def test_the_condition_is_checked_against_the_limits_of_now(self):
        from _desk_harness import STATION_TOML

        harness = self.harness(station_toml=STATION_TOML + "allow_slow = true\n")
        harness.walk("condition")
        harness.post("/api/e2/condition", {"preset": "A", "duration_s": 6})
        harness.walk_on("simulation")
        from fr5desk import kinematics

        kinematics._PLANNED.clear()             # a new program has none
        state = self.harness().post("/api/session/resume")
        self.assertFalse(state["condition"]["ok"])
        self.assertEqual((state["current_step"], self.step(state, "handcalc")["state"]), ("condition", "locked"))
        self.assertIn("时长 6 s", json.dumps(state["condition"]["checks"], ensure_ascii=False))

    def test_a_session_from_before_these_rules(self):
        """No record of the newest run or of the run the analysis is about; a preview as the simulation."""
        harness = self.harness()
        harness.walk("report")
        path = self.session_file()
        data = json.loads(path.read_text(encoding="utf-8"))
        progress = data["progress"][data["current_condition"]]
        for key in ("newest", "analysis_run"):
            del progress["compare"][key]
        path.write_text(json.dumps(data), encoding="utf-8")
        state = self.harness().post("/api/session/resume")
        self.assertEqual((state["current_step"], state["compare"]["newest"]), ("compare", 1))
        self.assertTrue(state["compare"]["analysis"])
        self.assertFalse(state["compare"]["analysis_done"])

        progress["simulation"].update(engine="基点法预览", preview=True, judgements=[])
        path.write_text(json.dumps(data), encoding="utf-8")
        state = self.harness().post("/api/session/resume")
        self.assertEqual((state["simulation"], state["current_step"]), (None, "simulation"))

    def test_an_old_preview_of_another_condition_does_not_open_the_arm_either(self):
        harness = self.harness()
        harness.walk("real")
        path = self.session_file()
        data = json.loads(path.read_text(encoding="utf-8"))
        data["progress"][data["current_condition"]]["simulation"].update(engine="基点法预览", preview=True, judgements=[])
        path.write_text(json.dumps(data), encoding="utf-8")
        harness.desk.session.data.update(data)
        harness.post("/api/e2/condition", {"preset": "A"})

        harness = self.harness()
        self.assertEqual(harness.post("/api/session/resume")["condition"]["preset"], "A")
        state = harness.post("/api/e2/condition", {"preset": "B"})
        self.assertIsNone(state["simulation"])
        self.assertEqual(self.step(state, "real")["state"], "locked")
        harness.post("/api/step", {"step": "real"}, expect=(409,))


@NEEDS_DESK
@unittest.skipUnless(HAVE_QT, "needs PySide6")
class FlowPageTest(HarnessCase):
    def page(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from _desk_qt import Page, app

        app()
        page = Page(1366, 768)
        self.addCleanup(page.close)
        return page

    def test_numbers_as_a_chinese_input_method_types_them(self):
        page, harness = self.page(), self.harness()
        page.load(harness.page_url)
        cases = {"１２．５": 12.5, "12。5": 12.5, "\u22123.2": -3.2, "－３": -3, "1,234.5": 1234.5, "１，２３４": 1234, " 7 ": 7,
                 ".5": 0.5, "5.": 5, "1e3": 1000, "+4": 4, "1,5": None, "12,34": None, "0,123": None, "": None, "-": None,
                 ".": None, "0x10": None, "1 2": None, "Infinity": None, "12abc": None, "1.2.3": None}
        page.js("import(location.origin + '/static/js/ui.js').then((m) => { window.parsed = %s.map((t) => m.parseNumber(t)); }).catch((e) => { window.parsed = String(e); }); 0"
                % json.dumps(list(cases)))
        page.wait("!!window.parsed")
        self.assertEqual(dict(zip(cases, page.json("window.parsed"))), cases)       # NaN is null in JSON

    def test_going_on_from_the_first_dialog(self):
        self.harness().walk("handcalc")
        page, harness = self.page(), self.harness()
        page.load(harness.page_url)
        page.wait("!!document.querySelector('.start-resume')")
        text = page.js("document.querySelector('.start-resume').textContent")
        self.assertTrue(re.match(r"上次的实验二没有做完（\d+ 月 \d+ 日 \d\d:\d\d 开始）继续上次实验$", text), text)
        if os.environ.get("FR5DESK_FLOW_SHOTS"):
            page.view.grab().save(str(Path(os.environ["FR5DESK_FLOW_SHOTS"]) / "resume.png"))
        page.js("document.querySelector('.start-resume button').click()")
        page.wait("!!document.querySelector('.hc-item') && !document.querySelector('.modal')")
        self.assertEqual(harness.get("/api/state")["current_step"], "handcalc")
        # What the hand calculation is given, and an entry that is no number.
        self.assertEqual(page.json("[...document.querySelectorAll('.given td')].filter(e => /395|138\\.0/.test(e.textContent)).length"), 0)
        self.assertEqual(page.json("document.querySelectorAll('.given table').length"), 2)
        fill = ("(() => { const i = document.querySelector('.hc-input'); i.value = '%s';"
                " i.dispatchEvent(new Event('input', {bubbles: true})); return i.closest('.hc-cell').classList.contains('is-invalid'); })()")
        self.assertEqual([page.js(fill % text) for text in ("12,5", "１２．５", "")], [True, False, False])

    def test_the_page_says_when_a_run_was_not_aligned(self):
        from fr5lab.plotting import kinematics as three_way

        page, harness = self.page(), self.harness()
        harness.walk("real")
        with mock.patch.object(three_way, "estimate_lag", lambda *args: None):
            harness.run_trajectory()
            harness.post("/api/step", {"step": "compare"})
            page.load(harness.page_url)
            page.wait("document.querySelectorAll('.cmp-plots canvas').length === 2 && !!document.querySelector('.dtable-err')")
        text = page.js("document.querySelector('.panel-body').textContent")
        self.assertIn("实测与理论的时间没有对上", text)
        self.assertEqual(text.count("不作判定"), 4)            # three cells and the banner
        self.assertNotIn("实测比理论滞后", text)

    def test_the_page_asks_for_the_analysis_again_after_a_new_run(self):
        page, harness = self.page(), self.harness()
        harness.walk("report")
        harness.post("/api/step", {"step": "real"})
        harness.run_trajectory()
        harness.wait_state(lambda s: len(s["real"]["runs"]) == 2)
        harness.post("/api/step", {"step": "compare"})
        page.load(harness.page_url)
        page.wait("document.querySelectorAll('.cmp-plots canvas').length === 2 && !!document.querySelector('.panel-foot button')")
        button = "document.querySelector('.panel-foot button:not(:disabled)').textContent"
        self.assertEqual(page.js(button), "保存误差分析")
        self.assertIn("现在对照的是第 2 次运行", page.js("document.querySelector('.panel-body').textContent"))
        if os.environ.get("FR5DESK_FLOW_SHOTS"):
            page.view.grab().save(str(Path(os.environ["FR5DESK_FLOW_SHOTS"]) / "again.png"))
        page.js("document.querySelector('.panel-foot button').click()")
        page.wait(f"{button} === '下一步：报告'")


if __name__ == "__main__":
    unittest.main()
