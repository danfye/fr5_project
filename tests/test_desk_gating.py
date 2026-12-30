"""fr5desk.gating rules and fr5desk.records fingerprints, without a server (UI spec §6.1).

Runs in any interpreter: gating and records need only the standard library, the task test
fr5lab (numpy) like the rest of tests/.
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _support import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

from fr5desk import gating  # noqa: E402
from fr5desk.records import Session  # noqa: E402

ALL_BEFORE_REAL = dict(has_session=True, quiz_done=True, condition_ok=True, handcalc_remaining=0, theory_done=True,
                       simulation_done=True)


def states(inputs, current=None):
    return {item["key"]: (item["state"], item["reason"]) for item in gating.evaluate(inputs, current)}


class GatingTest(unittest.TestCase):
    def test_no_session_locks_everything(self):
        result = states(gating.Inputs())
        self.assertEqual({state for state, _ in result.values()}, {"locked"})
        self.assertEqual(result["prepare"][1], "请先开始实验（填写学号）")

    def test_steps_open_in_order_with_the_spec_reasons(self):
        result = states(gating.Inputs(has_session=True), current="prepare")
        self.assertEqual(result["prepare"], ("active", ""))
        self.assertEqual(result["condition"], ("locked", "请先完成：准备与概念"))
        result = states(gating.Inputs(has_session=True, quiz_done=True, condition_ok=True, handcalc_remaining=2))
        self.assertEqual(result["handcalc"][0], "available")
        self.assertEqual(result["theory"], ("available", ""))

    def test_the_hand_calculation_may_be_left_undone(self):
        for remaining in (None, 6, 0):
            result = states(gating.Inputs(**{**ALL_BEFORE_REAL, "handcalc_remaining": remaining}))
            self.assertEqual([result[key][0] for key in ("theory", "simulation", "real")], ["done", "done", "available"])
        result = states(gating.Inputs(has_session=True, quiz_done=True, handcalc_remaining=None))
        self.assertEqual(result["handcalc"], ("locked", "请先完成：选工况"))
        self.assertEqual(result["theory"], ("locked", "请先完成：选工况"))

    def test_real_needs_the_simulation_of_this_condition(self):
        inputs = gating.Inputs(**{**ALL_BEFORE_REAL, "simulation_done": False})
        self.assertEqual(states(inputs)["real"], ("locked", "请先完成仿真"))
        inputs = gating.Inputs(**ALL_BEFORE_REAL, simulation_collision="child3 与 base")
        self.assertEqual(states(inputs)["real"], ("locked", "仿真发现碰撞：child3 与 base"))
        inputs = gating.Inputs(**ALL_BEFORE_REAL, robot_enabled=False)
        self.assertEqual(states(inputs)["real"], ("locked", "这台电脑没有连接机械臂"))
        self.assertEqual(states(gating.Inputs(**ALL_BEFORE_REAL))["real"], ("available", ""))

    def test_red_status_blocks_arming_not_the_step(self):
        inputs = gating.Inputs(**ALL_BEFORE_REAL, robot_problems=("实时数据中断", "急停已按下"))
        self.assertEqual(states(inputs)["real"], ("available", ""))
        self.assertEqual(gating.arming_reason(inputs), "实时数据中断；急停已按下")
        self.assertIsNone(gating.arming_reason(gating.Inputs(**ALL_BEFORE_REAL)))

    def test_compare_and_report(self):
        inputs = gating.Inputs(**ALL_BEFORE_REAL)
        self.assertEqual(states(inputs)["compare"], ("locked", "还差 1 次完整的实机运行"))
        inputs = gating.Inputs(**ALL_BEFORE_REAL, completed_runs=1)
        self.assertEqual(states(inputs)["compare"][0], "available")
        self.assertEqual(states(inputs)["report"], ("locked", "请填写误差分析"))
        inputs = gating.Inputs(**ALL_BEFORE_REAL, completed_runs=1, analysis_done=True, report_done=True)
        self.assertTrue(all(item["done"] for item in gating.evaluate(inputs)))

    def test_new_condition_marks_finished_steps_for_redo(self):
        inputs = gating.Inputs(has_session=True, quiz_done=True, condition_ok=True, handcalc_remaining=0,
                               done_elsewhere=("theory", "simulation", "real"))
        result = states(inputs)
        self.assertEqual(result["theory"][0], "redo")
        self.assertEqual(result["simulation"][0], "locked")     # theory of this condition comes first

    def test_experiment_3(self):
        before = {**ALL_BEFORE_REAL, "experiment": "e3"}
        result = states(gating.Inputs(**before))
        self.assertEqual(list(result), ["prepare", "condition", "handcalc", "theory", "simulation", "real", "compare", "report"])
        self.assertEqual((result["real"], result["compare"]), (("available", ""), ("locked", "请先测完两个工况")))
        for changed, why in (({"sensor_problem": "传感器还没有标定，请告诉老师"},) * 2, ({"simulation_collision": "机械臂到不了"},) * 2):
            self.assertEqual(states(gating.Inputs(**before, **changed))["real"], ("locked", *why.values()))
        self.assertEqual(states(gating.Inputs(**before, completed_runs=1))["compare"], ("available", ""))

    def test_maintenance_locks_the_rail(self):
        result = states(gating.Inputs(**ALL_BEFORE_REAL, maintenance=True))
        self.assertEqual({reason for _, reason in result.values()}, {"维护模式中"})


class FingerprintTest(unittest.TestCase):
    def test_a_new_fingerprint_keeps_the_old_results(self):
        with tempfile.TemporaryDirectory() as root:
            session = Session.create(Path(root), station_id="T1", station_sha256=None, group="4", students=["s"],
                                     experiment="e2", commit="test")
            self.assertTrue(session.set_condition("aaaaaaaaaaaa", {"preset": "A"}))
            session.update_progress(theory={"peaks": 1})
            (session.condition_dir() / "theory").mkdir(parents=True)
            self.assertFalse(session.set_condition("aaaaaaaaaaaa", {"preset": "A"}))
            self.assertTrue(session.set_condition("bbbbbbbbbbbb", {"preset": "B"}))
            self.assertEqual(session.fingerprint, "bbbbbbbbbbbb")
            self.assertEqual(session.progress(), {})
            self.assertTrue((Path(session.directory) / "conditions" / "aaaaaaaaaaaa" / "theory").is_dir())
            self.assertEqual(session.data["progress"]["aaaaaaaaaaaa"]["theory"], {"peaks": 1})
            stored = (Path(session.directory) / "session.json").read_text(encoding="utf-8")
            self.assertIn('"group": "4"', stored)
            self.assertTrue(session.directory.name.endswith("_T1_4_e2"))

    def test_runs_go_to_the_condition_they_were_armed_for(self):
        with tempfile.TemporaryDirectory() as root:
            session = Session.create(Path(root), station_id="T1", station_sha256=None, group="4", students=["s"],
                                     experiment="e2", commit="test")
            session.set_condition("aaaaaaaaaaaa", {"preset": "A"})
            run_dir = session.next_run_dir("aaaaaaaaaaaa")
            session.set_condition("bbbbbbbbbbbb", {"preset": "B"})
            session.add_run({"index": 1, "outcome": "completed"}, "aaaaaaaaaaaa")
            self.assertEqual(run_dir.parent.parent.name, "aaaaaaaaaaaa")
            self.assertEqual(session.real_runs(), [])
            self.assertEqual(len(session.real_runs("aaaaaaaaaaaa")), 1)
            session.complete_step("real", "aaaaaaaaaaaa")
            self.assertEqual(session.data["steps"]["real"]["condition"], "aaaaaaaaaaaa")

    def test_a_task_stores_its_results_under_the_condition_it_started_with(self):
        """Chrono solving B while the student picks A: B gets the result, A stays unsimulated."""
        from unittest import mock

        from fr5desk import kinematics

        with tempfile.TemporaryDirectory() as root:
            session = Session.create(Path(root), station_id="T1", station_sha256=None, group="4", students=["s"],
                                     experiment="e2", commit="test")
            kinematics.set_condition(session, {"preset": "A"})
            condition_a = session.fingerprint
            kinematics.run_theory(session)
            kinematics.set_condition(session, {"preset": "B"})
            condition_b = session.fingerprint
            kinematics.run_theory(session)

            def switch_then_solve(command, **options):
                kinematics.set_condition(session, {"preset": "A"})
                shutil.copy(kinematics.theory_dir(session, condition_b) / kinematics.THEORY_CSV, command[-1])
                return subprocess.CompletedProcess(command, 0, "", "")

            with mock.patch.object(kinematics.subprocess, "run", switch_then_solve):
                kinematics.run_simulation(session, condition_b, lambda data: None)
            self.assertEqual(session.fingerprint, condition_a)
            self.assertIsNone(session.progress(condition_a).get("simulation"))
            self.assertEqual(session.progress(condition_b)["simulation"]["state"], "done")
            self.assertFalse(kinematics.simulation_dir(session, condition_a).exists())
            self.assertTrue(kinematics.simulation_dir(session, condition_b).is_dir())


if __name__ == "__main__":
    unittest.main()
