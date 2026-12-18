"""Guide §4.2 data tables, the theory/platform comparison and the joint-centre CSV.

The expected table values for scheme 1 are worked by hand from the joint-centre model:
at t_k = 5.016 s only J2 turns (3 deg/s, cruise), J4 sits at (-490.584, 0, 461.802) mm,
its distance to the J2 axis is d_2 = sqrt(490.584^2 + 309.802^2) = 580.215 mm, so
|v| = omega d_2 = 30.380 mm/s and the acceleration is the normal term omega^2 d_2 = 1.591 mm/s^2.
"""

import contextlib
import csv
import dataclasses
import io
import tempfile
import unittest
from pathlib import Path

import numpy as np

from _support import SCHEME1_INITIAL, SCHEME1_SPEEDS_RAD_S

from fr5lab.data import estimate_lag, read_kinematics_csv, write_kinematics_csv
from fr5lab.experiments.kinematics import compare
from fr5lab.experiments.kinematics.compare import comparison_errors, write_comparison
from fr5lab.experiments.kinematics.tables import default_table_index, write_kinematics_tables
from fr5lab.experiments.kinematics.theory import joint_center_table
from fr5lab.trajectory import web_input_trajectory

TABLE_TIME_S = 5.016
LAG_S = 0.12


def scheme1():
    return web_input_trajectory(SCHEME1_INITIAL, SCHEME1_SPEEDS_RAD_S, [0] * 6, [10] * 6, 10.0, 0.15)


def read_table(directory: Path, number: int):
    with (directory / f"table_4_2_{number}.csv").open(encoding="utf-8") as handle:
        return {cells[0]: cells[1:] for cells in csv.reader(handle)}


def shifted(table, lag_s):
    """The same motion reached ``lag_s`` later, as a lagging platform would record it."""
    return dataclasses.replace(table, time_s=table.time_s + lag_s)


class TablesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.traj = scheme1()
        cls.theory = joint_center_table(cls.traj)

    def write(self, **kwargs):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = Path(tmp.name)
        markdown = write_kinematics_tables(directory, self.traj, "J4", TABLE_TIME_S, **kwargs)
        return directory, markdown.read_text(encoding="utf-8")

    def test_theory_values_match_hand_calculation(self):
        directory, markdown = self.write()
        self.assertIn("t_k = 5.016 s", markdown)
        position = read_table(directory, 1)
        self.assertEqual([position[f"{axis}_J4"][0] for axis in "xyz"], ["-490.584", "0.000", "461.802"])
        velocity = read_table(directory, 4)
        self.assertEqual([velocity[f"v_{axis}"][0] for axis in "xyz"], ["-16.221", "0.000", "-25.687"])
        self.assertEqual(velocity["‖v_J4‖"][0], "30.380")
        self.assertEqual(velocity["‖v_J4‖"][1], "—")
        raw = read_table(directory, 5)
        self.assertEqual(raw["J2"][3], "580.215")
        terms = read_table(directory, 6)
        self.assertEqual(terms["J2"][:2], ["0.000", "1.591"])
        self.assertEqual(terms["J1"][:2], ["0.000", "0.000"])
        check = read_table(directory, 7)
        self.assertEqual([check[f"a_{axis}"][0] for axis in "xyz"], ["1.345", "0.000", "-0.849"])
        self.assertEqual(check["‖a_J4‖"][:2], ["1.591", "1.591"])
        self.assertEqual(check["耦合项"][0], "(0.000, 0.000, 0.000)")
        self.assertIn("单关节模式", markdown)

    def test_platform_column_is_read_after_the_lag(self):
        directory, markdown = self.write(platform_table=shifted(self.theory, LAG_S), platform_label="实测", lag_s=LAG_S)
        self.assertIn("t_k + 0.120 s = 5.136 s", markdown)
        position = read_table(directory, 1)
        self.assertEqual(position["Δp"][2], "0.000")
        velocity = read_table(directory, 4)
        self.assertEqual(velocity["‖v_J4‖"][:2], ["30.380", "30.380"])
        self.assertEqual(velocity["Δv"][0], "0.000")
        self.assertEqual(velocity["ε_v"][0], "0.00")
        self.assertIn("平台实测速度三帧中心差分", markdown)

    def test_platform_without_the_instant_leaves_the_column_empty(self):
        late = shifted(self.theory, 20.0)
        directory, markdown = self.write(platform_table=late)
        self.assertEqual(read_table(directory, 4)["‖v_J4‖"][1], "—")
        self.assertIn("平台列留空", markdown)

    def test_platform_without_acceleration_keeps_position_and_velocity(self):
        no_acceleration = dataclasses.replace(shifted(self.theory, LAG_S), qdd_deg_s2=None, accelerations_mm_s2=None)
        directory, markdown = self.write(platform_table=no_acceleration, lag_s=LAG_S)
        self.assertEqual(read_table(directory, 4)["‖v_J4‖"][1], "30.380")
        self.assertIn("理论速度三帧中心差分（平台实测数据没有加速度列）", markdown)

    def test_unknown_lag_reads_the_platform_at_t_k(self):
        directory, markdown = self.write(platform_table=self.theory, lag_s=None)
        self.assertEqual(read_table(directory, 4)["Δv"][0], "0.000")
        self.assertIn("滞后无法估计", markdown)

    def test_table_time_outside_the_trajectory_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "超出轨迹时间范围"):
            write_kinematics_tables(Path(tmp), self.traj, "J4", 99.0)

    def test_default_instant_is_the_middle_of_the_motion(self):
        index = default_table_index(self.traj, "J4")
        self.assertAlmostEqual(self.traj.time_s[index], 5.0, delta=0.1)


class ComparisonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.theory = joint_center_table(scheme1())

    def test_lag_is_found_and_aligned_errors_vanish(self):
        platform = shifted(self.theory, LAG_S)
        self.assertAlmostEqual(estimate_lag(self.theory.time_s, self.theory.q_deg, platform.time_s, platform.q_deg),
                               LAG_S, places=6)
        rows = {(row["alignment"], row["quantity"]): row for row in comparison_errors(self.theory, platform, "实测")}
        # Unshifted, J2 is LAG_S * 3 deg/s behind during the cruise.
        self.assertAlmostEqual(rows[("未对齐", "关节角")]["max"], LAG_S * 3.0, places=3)
        for quantity in ("关节角", "J4 位置", "J4 速度", "J4 加速度"):
            aligned = rows[("对齐滞后", quantity)]
            self.assertLess(aligned["max"], 1e-6, quantity)
            self.assertGreater(aligned["samples"], 1000)

    def test_lag_without_overlap_is_reported_as_unknown(self):
        far = shifted(self.theory, 50.0)
        self.assertIsNone(estimate_lag(self.theory.time_s, self.theory.q_deg, far.time_s, far.q_deg))
        rows = comparison_errors(self.theory, far, "实测")
        self.assertEqual({row["alignment"] for row in rows}, {"未对齐"})
        with tempfile.TemporaryDirectory() as tmp:
            lags = write_comparison(Path(tmp), self.theory, {"actual": far}, {}, "J4", 15)
        self.assertEqual(lags, {"actual": None})

    def test_write_comparison_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            lags = write_comparison(directory, self.theory, {"actual": shifted(self.theory, LAG_S)},
                                    {"理论": directory / "theory.csv"}, "J4", 15)
            names = sorted(path.name for path in directory.iterdir())
            errors = (directory / "errors.md").read_text(encoding="utf-8")
        self.assertAlmostEqual(lags["actual"], LAG_S, places=6)
        for name in ("errors.csv", "errors.md", "metadata.txt", "joint_angle_compare.png",
                     "joint_angle_velocity_compare.png", "joint_center_speed_compare.png",
                     "joint_center_velocity_components_compare"):
            self.assertIn(name, names)
        self.assertIn("| actual | 对齐滞后 | 0.120 | J4 速度 |", errors)

    def test_command_line_reads_the_csvs(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            write_kinematics_csv(directory / "theory.csv", self.theory)
            write_kinematics_csv(directory / "actual.csv", shifted(self.theory, LAG_S))
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code = compare.main([str(directory / "theory.csv"), f"actual={directory / 'actual.csv'}",
                                     "--out", str(directory / "out")])
            self.assertTrue((directory / "out" / "errors.csv").is_file())
        self.assertEqual(code, 0)
        self.assertIn("actual 相对理论滞后 0.120 s", output.getvalue())


class KinematicsCsvTest(unittest.TestCase):
    def test_round_trip_keeps_every_block(self):
        table = joint_center_table(scheme1())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kinematics.csv"
            write_kinematics_csv(path, table)
            back = read_kinematics_csv(path)
            header = path.read_text(encoding="utf-8").splitlines()[0].split(",")
        self.assertEqual(len(header), 109)
        for name in ("time_s", "q_deg", "qd_deg_s", "centers_mm", "velocities_mm_s", "qdd_deg_s2",
                     "accelerations_mm_s2"):
            np.testing.assert_allclose(getattr(back, name), getattr(table, name), atol=1e-6, err_msg=name)
        np.testing.assert_allclose(back.omegas_rad_s, table.omegas_rad_s, atol=1e-9)

    def test_time_must_increase(self):
        table = joint_center_table(scheme1())
        reversed_time = dataclasses.replace(table, time_s=table.time_s[::-1].copy())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "kinematics.csv"
            write_kinematics_csv(path, reversed_time)
            with self.assertRaisesRegex(ValueError, "严格递增"):
                read_kinematics_csv(path)

    def test_other_csv_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "other.csv"
            path.write_text("time_s,x\n0,1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "不是关节中心运动学 CSV"):
                read_kinematics_csv(path)


if __name__ == "__main__":
    unittest.main()
