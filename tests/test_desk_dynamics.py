"""fr5desk.dynamics and fr5desk.pushing: what the students of experiment 3 may do in which order, and what counts.

A session on disk, readings and pushes of the virtual sensor and sand (tests/_virtual_sensor.py); no server.
tests/test_desk_dynamics_flow.py takes the same steps over HTTP.
"""

import importlib.util
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from _virtual_controller import RobotStatePkg

if RobotStatePkg is None or importlib.util.find_spec("aiohttp") is None:
    raise unittest.SkipTest("needs aiohttp and the vendor SDK (fr5-local)")

from _dynamics_harness import PAIR, Pushed, frames
from _virtual_sensor import VirtualSensor, taught
from fr5desk import dynamics, dynamics_report, pushing, station as station_module
from fr5desk.calibration import PUSH
from fr5desk.experiments import Dynamics
from fr5desk.records import Session
from fr5lab.experiments.dynamics import handcalc
from fr5lab.experiments.dynamics.presets import CASES

VERTICAL, LEANING = (CASES[name] for name in PAIR)


def stopped(moved=True, frames=()):
    """What the motion layer reports of a push that did not go through."""
    return lambda run_dir: SimpleNamespace(run_dir=run_dir, outcome="interrupted", reason="松开按钮", started_at="", moved=moved, frames=list(frames))


class Bench:
    """One group with the push plate on the arm: ``take`` does whatever comes next."""

    def __init__(self, root, settings=""):
        self.root = Path(root)
        self.path = self.root / "station.toml"
        self.sensor = VirtualSensor()
        self.configure(settings)
        self.sensor.mount_push_plate(pushing.place_of(self.station, None))
        self.calibration = taught(self.station, self.sensor, PUSH).store(self.root / "calibration")
        self.place = pushing.place_of(self.station, self.calibration)
        self.sensor.mount_push_plate(self.place)
        self.session = self.group("1")

    def configure(self, settings):
        self.path.write_text(f'[station]\nid = "1"\n{settings}\n', encoding="utf-8")
        self.station = station_module.load(self.path)
        assert not self.station.problems, self.station.problems

    def group(self, number):
        return Session.create(self.root / "sessions", station_id="1", station_sha256=None, group=number,
                              students=[number], experiment="e3", commit="test")

    def choose(self, *names):
        return dynamics.set_condition(self.session, {"cases": list(names or PAIR)}, self.station)

    def stage(self):
        payload = self.payload()
        return payload["cases"][payload["active"]]["stage"]

    def payload(self):
        return dynamics.measure_payload(self.session, self.station)

    def reading(self, *grams, drift_n=0.0):
        push = pushing.planned(dynamics.active(self.session), self.place)
        self.sensor.zero = self.sensor.zero + np.array([0.0, 0.0, drift_n, 0.0, 0.0, 0.0])
        return self.sensor.still_reading(push.trajectory.q_deg[0], *[(mass, (0, 0)) for mass in grams])

    def read(self, key, *grams, drift_n=0.0):
        dynamics.add_reading(self.session, self.station, key, self.reading(*grams, drift_n=drift_n), self.calibration)

    def push(self, case=None, record=None):
        """A push that goes through, or ends the way ``record(run_dir)`` says."""
        case, run_dir = case or dynamics.active(self.session), self.session.next_run_dir()
        dynamics.begin_push(self.session, case, run_dir, self.place)
        record = record(run_dir) if record else Pushed(run_dir, frames(self.sensor, pushing.planned(case, self.place).trajectory))
        return dynamics.finish_push(self.session, self.session.fingerprint, record, self.calibration)

    def take(self, until=None, cases=1):
        """What the page asks for, until the stage ``until`` or ``cases`` pushes are measured completely."""
        while not dynamics.complete(self.session) and self.stage() != until:
            if sum(item["stage"] == "done" for item in self.payload()["cases"].values()) >= cases:
                break
            stage = self.stage()
            if stage == "level":
                dynamics.confirm_level(self.session)
            elif stage == "push":
                self.push()
            else:
                self.read(stage, *([1000] if stage == "check" else []))

    def quickly(self, session=None):
        """All pushes with results put into the records, for tests of what comes after them."""
        session = session or self.session
        cases = dynamics._measure(session)
        for k, name in enumerate(cases):
            item = cases[name]
            zero = {"wrench": [0.0] * 6, "time": f"t{k}", "q_deg": [0.0] * 6}
            item.update(origin=self.calibration.origin, check_zero=zero, check={"rows": [], "passed": True, "time": f"t{k}"})
            item["runs"] = [{"number": n, "dir": f"none/{name}/{n}", "zero": [0.0] * 6, "outcome": "completed", "reason": "",
                             "result": {"H": 20.0 - 5.0 * k + 0.2 * n, "V": 6.0, "M": 2.8, "W": 2.1, "depth_mm": 50.0, "speed_mm_s": 30.0},
                             "drift_n": 0.01} for n in (1, 2, 3)]
        dynamics._save(session, session.fingerprint, cases, self.calibration, changed_at="t")
        session.complete_step("real")


class BenchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bench = Bench(tmp.name)
        self.session, self.station = self.bench.session, self.bench.station


class ConditionTest(BenchTest):
    def test_the_pushes_differ_in_one_factor(self):
        bench = self.bench
        for names, problem in ((["d50_a90_v30"] * 2, "两个工况相同"), (["d50_a90_v30", "d30_a60_v30"], "深度、倾角都不同")):
            bench.choose(*names)
            payload = dynamics.condition_payload(self.session)
            self.assertFalse(payload["ok"])
            self.assertIn(problem, payload["problems"][0])
            self.assertEqual(dynamics.chosen(self.session), ())
            with self.assertRaisesRegex(ValueError, "请先确定工况"):
                dynamics.run_theory(self.session)
        for names, factor in ((["d50_a90_v30", "d30_a90_v30"], "depth"), (PAIR, "rake"), (["d50_a90_v30", "d50_a90_v10"], "speed")):
            self.assertTrue(bench.choose(*names))
            self.assertEqual(dynamics.condition_payload(self.session)["factor"], factor)
        self.assertFalse(bench.choose("d50_a90_v30", "d50_a90_v10"))
        for wrong in ([], ["d50_a90_v30"], ["d50_a90_v30", "unknown"]):
            with self.assertRaisesRegex(ValueError, "请选两个工况"):
                dynamics.set_condition(self.session, {"cases": wrong}, self.station)

    def test_the_teacher_changes_the_sand(self):
        bench = self.bench
        bench.choose()
        before = dynamics.chosen(self.session)[0].sand
        bench.configure("[dynamics]\nfriction_deg = 38.0")
        dynamics.recheck_condition(self.session, bench.station, bench.calibration)
        self.assertIn("老师改了沙的参数", dynamics.condition_payload(self.session)["problems"][0])
        self.assertTrue(dynamics.set_condition(self.session, {"cases": PAIR}, bench.station))
        self.assertNotEqual(before.friction_deg, 38.0)
        self.assertEqual(dynamics.chosen(self.session)[0].sand.friction_deg, 38.0)

    def test_hand_calculation(self):
        self.bench.choose()
        asked = handcalc.asked_case(dynamics.chosen(self.session))
        answers = {key: [float(v) for v in value] for key, value in handcalc.answers(asked).items()}
        payload = dynamics.handcalc_payload(self.session)
        self.assertEqual((payload["remaining"], [item["answer"] for item in payload["items"]]), (len(answers), [None] * len(answers)))
        dynamics.submit_handcalc(self.session, answers)
        payload = dynamics.handcalc_payload(self.session)
        self.assertEqual((payload["remaining"], payload["unlocked"]), (0, True))
        self.assertTrue(all(item["answer"] for item in payload["items"]))


class SimulationTest(BenchTest):
    def run_it(self):
        dynamics.run_simulation(self.session, self.session.fingerprint, lambda message: None, self.bench.station, self.bench.calibration)
        return dynamics.simulation_payload(self.session)

    def test_the_finished_results(self):
        self.bench.choose()
        with self.assertRaisesRegex(ValueError, "还没有仿真结果"):
            dynamics.simulation_series(self.session, self.station, self.bench.calibration)
        payload = self.run_it()
        self.assertEqual((payload["state"], payload["collision"]["ok"], payload["fits"]), ("done", True, True))
        self.assertEqual(self.session.data["steps"]["simulation"]["state"], "done")
        series = dynamics.simulation_series(self.session, self.station, self.bench.calibration)["cases"]
        for name in PAIR:
            curve, poses = series[name], series[name]["poses"]
            self.assertEqual(len(curve["stroke_mm"]), len(curve["H"]))
            self.assertEqual(len(poses["stroke_mm"]), len(poses["matrices"]))
            self.assertEqual((poses["stroke_mm"][0], poses["stroke_mm"][-1]), (0.0, 100.0))

    def test_other_sand_and_no_library(self):
        self.bench.configure("[dynamics]\nunit_weight_kn_m3 = 16.0")
        self.bench.choose()
        self.assertFalse(self.run_it()["fits"])
        self.bench.quickly()
        compared = dynamics.compare_payload(self.session)
        self.assertEqual({row["passed"] for case in compared["cases"] for row in case["rows"]}, {None})
        self.assertIn("另一组沙", compared["notes"][0])
        self.bench.configure(f'[dynamics]\nlibrary = "{self.bench.root}"')
        with self.assertRaisesRegex(RuntimeError, "请告诉老师"):
            self.run_it()
        self.assertFalse(dynamics.library_summary(self.bench.station)["ok"])

    def test_a_box_the_arm_cannot_reach(self):
        self.bench.choose()
        self.bench.configure("[dynamics]\nstart_x_mm = -940.0")
        payload = self.run_it()
        self.assertEqual((payload["collision"]["ok"], payload["collision"]["message"]), (False, "机械臂到不了沙箱上方的起点" + pushing.TELL))
        self.assertEqual(self.session.data["steps"]["simulation"]["state"], "pending")
        self.assertEqual(len(dynamics.blocked_cases(pushing.place_of(self.bench.station, self.bench.calibration))), 8)
        self.bench.configure("")
        dynamics.recheck_condition(self.session, self.bench.station, self.bench.calibration)
        self.assertTrue(dynamics.simulation_payload(self.session)["collision"]["ok"])


class MeasureTest(BenchTest):
    def setUp(self):
        super().setUp()
        self.bench.choose()

    def refused(self, reason, action, *args, **kwargs):
        with self.assertRaisesRegex(ValueError, reason):
            action(*args, **kwargs)

    def test_the_order(self):
        bench = self.bench
        self.assertEqual(bench.stage(), "check_zero")
        self.refused("现在应该清零", bench.read, "check", 1000)
        self.refused("与标定时相差", bench.read, "check_zero", 500)
        bench.read("check_zero")
        self.refused("现在应该自检", dynamics.confirm_level, self.session)
        self.refused("检查砝码有没有挂上", bench.read, "check")
        bench.read("check", 900)                                        # a wrong weight: judged, and taken again
        item = bench.payload()["cases"][PAIR[0]]
        self.assertEqual((item["checked"], item["stage"]), (False, "check"))
        self.assertEqual([row["name"] for row in item["check"] if not row["passed"]], ["Fz"])
        bench.read("check", 1000)
        self.refused("现在应该刮平沙面", dynamics.push_ready, self.session)
        dynamics.confirm_level(self.session)
        self.refused("检查砝码是否已取下", bench.read, "zero", 1000)
        bench.read("zero")
        dynamics.check_again(self.session)
        self.assertEqual(bench.stage(), "check_zero")

    def test_three_pushes_and_the_other_case(self):
        bench = self.bench
        bench.take(until="after")
        self.assertEqual([run["state"] for run in bench.payload()["cases"][PAIR[0]]["runs"]], ["waiting"])
        bench.read("after")
        self.assertEqual(bench.stage(), "level")                        # the self check is taken once for a case
        bench.take()
        payload = bench.payload()
        first = payload["cases"][PAIR[0]]
        self.assertEqual((first["stage"], first["valid"], payload["active"], bench.stage()), ("done", 3, PAIR[1], "check_zero"))
        self.assertFalse(payload["complete"])
        theory = dynamics._theory(VERTICAL)
        self.assertAlmostEqual(first["mean"]["H"]["mean"] / theory["H"], 1.25, delta=0.08)
        self.assertEqual([round(run["result"]["depth_mm"]) for run in first["runs"]], [50, 50, 50])
        series = dynamics.measure_series(self.session)["cases"]
        self.assertEqual(([run["number"] for run in series[PAIR[0]]], series[PAIR[1]]), ([1, 2, 3], []))
        self.assertGreater(len(series[PAIR[0]][0]["H"]), 90)

    def test_the_zero_moved(self):
        bench = self.bench
        bench.take(until="after")
        bench.read("after", drift_n=0.6)
        run, = bench.payload()["cases"][PAIR[0]]["runs"]
        self.assertEqual((run["state"], bench.payload()["cases"][PAIR[0]]["valid"], bench.stage()), ("drifted", 0, "level"))
        self.assertGreater(run["drift_n"], 0.2)

    def test_an_interrupted_push(self):
        bench = self.bench
        bench.take(until="push")
        text, level = bench.push(record=stopped())
        self.assertEqual(level, "warn")
        self.assertIn("第 1 次推沙中断", text)
        run, = bench.payload()["cases"][PAIR[0]]["runs"]
        self.assertEqual((run["state"], bench.stage()), ("failed", "level"))
        self.assertIn("重做", run["text"])
        # A push that never began leaves the sand as it was.
        dynamics.confirm_level(self.session)
        bench.read("zero")
        text, _ = bench.push(record=stopped(moved=False))
        self.assertIn("推沙没有开始", text)
        self.assertEqual((len(bench.payload()["cases"][PAIR[0]]["runs"]), bench.stage()), (1, "zero"))
        bench.read("zero")
        bench.push()
        self.assertEqual([run["number"] for run in bench.payload()["cases"][PAIR[0]]["runs"]], [1, 2])

    def test_let_go_above_the_sand(self):
        """The group levels the sand again only when the plate got down to it."""
        bench = self.bench
        way = pushing.planned(VERTICAL, bench.place).trajectory
        down = np.argmax(pushing.arm_path.tips(VERTICAL, bench.place, way.q_deg)[:, 2] < 0.0)
        for points, stage, told in ((down - 200, "zero", True), (down + 200, "level", False)):
            bench.take(until="push")
            recorded = frames(bench.sensor, replace(way, q_deg=way.q_deg[:points]))
            text, _ = bench.push(record=stopped(frames=recorded))
            self.assertEqual((bench.stage(), "不用重新刮平" in text), (stage, told))
        self.assertEqual([run["state"] for run in bench.payload()["cases"][PAIR[0]]["runs"]], ["failed", "failed"])

    def test_the_result_is_not_there_yet(self):
        bench = self.bench
        bench.take(until="push")
        dynamics.begin_push(self.session, VERTICAL, self.session.next_run_dir(), bench.place)
        self.refused("请稍候", dynamics.confirm_level, self.session)
        self.refused("请稍候", dynamics.discard, self.session, PAIR[0], 1, bench.calibration)

    def test_the_result_cannot_be_kept(self):
        bench = self.bench
        bench.take(until="push")
        run_dir = self.session.next_run_dir()
        dynamics.begin_push(self.session, VERTICAL, run_dir, bench.place)
        experiment = Dynamics(self.station, bench.calibration)
        with mock.patch.object(pushing, "evaluate", side_effect=RuntimeError("x")), self.assertRaises(RuntimeError):
            experiment.finish_run(self.session, self.session.fingerprint, Pushed(run_dir, []))
        run, = bench.payload()["cases"][PAIR[0]]["runs"]
        self.assertEqual((run["state"], bench.stage()), ("failed", "level"))
        self.assertIn("没有保存好", run["text"])

    def test_the_software_was_closed_in_a_push(self):
        bench = self.bench
        bench.take(until="push")
        dynamics.begin_push(self.session, VERTICAL, self.session.next_run_dir(), bench.place)
        session = Session.load(self.session.directory)
        dynamics.reopen(session, self.station, bench.calibration)
        item = dynamics.measure_payload(session, self.station)["cases"][PAIR[0]]
        self.assertEqual((item["runs"][0]["state"], item["stage"], item["checked"]), ("failed", "level", True))
        self.assertIn("软件中途关闭", item["runs"][0]["text"])
        # The next push has its own folder and its own result.
        bench.session = session
        bench.take(until="after")
        self.assertEqual([run["state"] for run in bench.payload()["cases"][PAIR[0]]["runs"]], ["failed", "waiting"])
        self.assertEqual(len({run["dir"] for run in dynamics._measure(session)[PAIR[0]]["runs"]}), 2)

    def test_calibrated_again(self):
        bench = self.bench
        bench.take(until="after")
        newer = replace(bench.calibration, name="2027")
        dynamics.recheck_condition(self.session, self.station, newer)
        item = bench.payload()["cases"][PAIR[0]]
        self.assertEqual((item["stage"], item["checked"], item["runs"][0]["state"]), ("check_zero", False, "failed"))
        self.assertIn("重新标定", item["runs"][0]["text"])

    def test_giving_a_push_up(self):
        bench = self.bench
        bench.quickly()
        dynamics.set_analysis(self.session, "水平阻力随倾角减小。")
        self.assertTrue(dynamics.analysis_done(self.session))
        self.refused("没有这次测量", dynamics.discard, self.session, PAIR[0], 9, bench.calibration)
        self.refused("没有这次测量", dynamics.discard, self.session, "unknown", 1, bench.calibration)
        dynamics.discard(self.session, PAIR[0], 2, bench.calibration)
        item = bench.payload()["cases"][PAIR[0]]
        self.assertEqual((item["valid"], item["runs"][1]["text"], item["stage"]), (2, "已作废", "level"))
        self.assertIsNone(dynamics.compare_payload(self.session))
        self.assertFalse(dynamics.analysis_done(self.session))
        # The teacher has calibrated again since: the case that is opened once more begins with the self check.
        dynamics.discard(self.session, PAIR[1], 1, replace(bench.calibration, name="2027"))
        self.assertEqual([item["stage"] for item in bench.payload()["cases"].values()], ["check_zero", "check_zero"])

    def test_comparison_and_the_class(self):
        bench = self.bench
        dynamics.run_simulation(self.session, self.session.fingerprint, lambda message: None, self.station, bench.calibration)
        self.assertIsNone(dynamics.compare_payload(self.session))
        bench.quickly()
        compared = dynamics.compare_payload(self.session)
        self.assertEqual((compared["factor"], compared["passed"], compared["fits"], compared["notes"]), ("rake", True, True, []))
        force, *others = compared["cases"][0]["rows"]
        self.assertEqual((force["key"], force["measured"], force["passed"], {row["passed"] for row in others}), ("H", 20.4, True, {None}))
        self.assertAlmostEqual(force["simulation_error"], 100.0 * (force["simulation"] / 20.4 - 1.0), delta=0.1)

        # Another group has measured one of the pushes too: the table of the class shows the mean of both.
        other = bench.group("2")
        dynamics.set_condition(other, {"cases": ["d50_a90_v30", "d30_a90_v30"]}, self.station)
        bench.quickly(other)
        table = {row["key"]: row for row in dynamics.class_table(self.session, self.station)}
        self.assertEqual({name: row["groups"] for name, row in table.items() if row["groups"]},
                         {"d50_a90_v30": 2, "d50_a60_v30": 1, "d30_a90_v30": 1})
        self.assertEqual(table["d30_a60_v10"]["measured"], None)
        # The same group with the push in another pair counts once.
        dynamics.set_condition(other, {"cases": ["d50_a90_v30", "d50_a90_v10"]}, self.station)
        bench.quickly(other)
        table = {row["key"]: row for row in dynamics.class_table(self.session, self.station)}
        self.assertEqual((table["d50_a90_v30"]["groups"], table["d50_a90_v10"]["groups"]), (2, 1))
        # The simulations cannot be read any more: theory and measurement are there without them, a report is not.
        series = dynamics.compare_series(self.session, self.station)
        self.assertTrue(series["simulated"] and series["cases"][PAIR[0]]["simulation"]["H"])
        with mock.patch.object(dynamics, "library_dir", return_value=self.session.directory):
            series = dynamics.compare_series(self.session, self.station)
            self.assertEqual((series["simulated"], series["cases"][PAIR[0]]["simulation"]), (False, {}))
            self.assertTrue(series["cases"][PAIR[0]]["theory"]["H"])
            self.assertEqual({row["simulation"] for row in series["class"]}, {None})
            self.refused("没有读到仿真曲线", dynamics_report._figures, self.session, self.station, compared)
        # Without a simulation of this sand nothing is judged, which is not the same as passed.
        with mock.patch.object(dynamics, "simulation_payload", return_value={}):
            self.assertIsNone(dynamics.compare_payload(self.session)["passed"])

    def test_the_sign_of_an_error(self):
        """Larger or smaller than what was measured, whichever way the force points."""
        for value, measured, percent in ((12.0, 10.0, 20.0), (-2.4, -3.0, -20.0), (-3.6, -3.0, 20.0), (1.5, -3.0, -150.0), (None, 1.0, None), (1.0, 0.0, None)):
            self.assertEqual(dynamics._error(value, measured), percent)
        self.assertIn("方向相反", dynamics_report._error_cell(-150.0))
        self.assertIn("−20.0", dynamics_report._error_cell(-20.0))

    def test_a_slow_push_says_what_the_simulation_lacks(self):
        self.bench.choose("d50_a90_v30", "d50_a90_v10")
        self.bench.quickly()
        self.assertTrue(any("10 mm/s" in note for note in dynamics.compare_payload(self.session)["notes"]))


class PushingTest(BenchTest):
    poses_at_start: dict = {}

    def poses(self, case):
        push = pushing.planned(case, self.bench.place)
        return push.trajectory.q_deg, pushing.push_poses(case, self.bench.place, [50.0])[0]

    def test_in_the_box_only_the_way_up(self):
        place, travel = self.bench.place, pushing.travel_range_deg((VERTICAL, LEANING), self.bench.place)
        for case, other in ((VERTICAL, LEANING), (LEANING, VERTICAL)):
            q, middle = self.poses(case)
            self.poses_at_start[case] = q[0]
            self.assertFalse(pushing.low(q[0], place) or pushing.low(q[-1], place))
            self.assertTrue(pushing.low(middle, place))
            self.assertEqual(pushing.start_problem(middle, case, place, travel), pushing.IN_BOX)
            self.assertIsNone(pushing.start_problem(q[-1], case, place, travel))
            self.assertIsNone(pushing.start_problem(q[0], other, place, travel))
            self.assertTrue(pushing.at_start(q[0], case, place) and pushing.ready_to_read(q[-1], case, place))
            self.assertFalse(pushing.at_start(q[-1], case, place) or pushing.ready_to_read(q[0], other, place))
            out = pushing.lift(middle, place).trajectory.q_deg
            np.testing.assert_allclose(out[0], middle, atol=1e-6)
            self.assertFalse(pushing.low(out[-1], place))
            with self.assertRaisesRegex(ValueError, "不用抬出"):
                pushing.lift(out[-1], place)
        # Asked several times a second, also while the arm moves: working out a push takes half a second.
        with mock.patch.object(pushing, "_planned", side_effect=AssertionError("planned")):
            pushing._start_pose.cache_clear()
            self.assertTrue(pushing.at_start(self.poses_at_start[VERTICAL], VERTICAL, place))
        askew = np.array(self.poses(VERTICAL)[1]) + np.array([0.0, 0.0, 0.0, 6.0, 0.0, 0.0])
        with self.assertRaisesRegex(ValueError, "示教器"):
            pushing.lift(askew, place)

    def test_the_place_is_read_off_the_arm(self):
        place = self.bench.place
        on_the_sand = next(q for q in self.poses(VERTICAL)[0] if pushing.arm_path.tips(VERTICAL, place, q)[0][2] <= 0.0005)
        values = pushing.taught(on_the_sand, place.psi0_deg, place.thickness_mm)
        found = [values[f"dynamics.{key}"] for key in ("start_x_mm", "start_y_mm", "sand_level_mm")]
        np.testing.assert_allclose(found, place.start_mm, atol=1.5)
        self.assertAlmostEqual(values["dynamics.push_deg"], place.push_deg, delta=0.05)
        with self.assertRaisesRegex(ValueError, "推板要竖直"):
            pushing.taught(self.poses(LEANING)[0][0], place.psi0_deg, place.thickness_mm)

    def test_too_much_force(self):
        bench = self.bench
        q, middle = self.poses(VERTICAL)

        def frame(pose, active=1):
            values = {**bench.sensor.fields(np.asarray(pose)), "ft_sensor_active": active}
            return SimpleNamespace(value=values.__getitem__)

        zero = bench.calibration.wrench(bench.sensor.fields(np.asarray(q[0]))["ft_sensor_raw_data"])
        watch = pushing.push_watch(bench.calibration, zero, 10.0)
        self.assertIsNone(watch(frame(q[0])))
        self.assertIn("超过了 10 N", watch(frame(middle)))
        self.assertEqual(watch(frame(q[0], 0)), pushing.NO_FORCE)

    def test_the_way_out_after_too_much_force(self):
        """What pulls on the plate in the sand is allowed, less of it too, but not much more."""
        bench, middle = self.bench, np.asarray(self.poses(VERTICAL)[1])
        raw = np.asarray(bench.sensor.fields(np.asarray(self.poses(VERTICAL)[0][0]))["ft_sensor_raw_data"], dtype=float)

        def frame(newtons, active=1):
            values = {"ft_sensor_active": active, "jt_cur_pos": middle, "ft_sensor_raw_data": raw + np.array([newtons, 0, 0, 0, 0, 0])}
            return SimpleNamespace(value=values.__getitem__)

        for start, limit in ((0.0, 50.0), (60.0, 70.0)):
            live = {"q_deg": middle, "raw": frame(start).value("ft_sensor_raw_data")}
            watch = pushing.lift_watch(bench.calibration, live, 50.0, 9.8)
            for newtons in (0.0, start, limit - 2.0):
                self.assertIsNone(watch(frame(newtons)))
            self.assertIn("超过了", watch(frame(limit + 2.0)))
            self.assertIsNone(watch(frame(200.0, 0)))           # a sensor that has failed must not keep it in the sand
        self.assertIn("超过了 50 N", pushing.lift_watch(bench.calibration, None, 50.0, 9.8)(frame(60.0)))


if __name__ == "__main__":
    unittest.main()
