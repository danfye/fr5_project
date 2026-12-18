"""Theory-only run of the web-input kinematics CLI: output files, CSV header and scheme-1 baseline.

The baseline values match the course guide, the original video and the recovered logs
(docs/sim_render/README.md section 3). Those logs used finite-difference velocities;
the analytic base-point values that replaced them differ by less than 0.006 mm/s, inside
the velocity tolerance below.
"""

import csv
import re
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from _support import read_numeric_csv, remove_web_input_trajectories, run_theory_only

JOINTS = [f"J{index}" for index in range(1, 7)]
EXPECTED_HEADER = (
    ["time_s"] + [f"q{i}_deg" for i in range(1, 7)] + [f"q{i}_deg_s" for i in range(1, 7)]
    + [f"{joint}_{axis}_mm" for joint in JOINTS for axis in "xyz"]
    + [f"{joint}_v{axis}_mm_s" for joint in JOINTS for axis in "xyz"]
    + [f"{joint}_speed_mm_s" for joint in JOINTS]
    + [f"{joint}_absolute_omega_{part}_rad_s" for joint in JOINTS for part in ("x", "y", "z", "norm")]
    + [f"q{i}_deg_s2" for i in range(1, 7)]
    + [f"{joint}_a{axis}_mm_s2" for joint in JOINTS for axis in "xyz"]
    + [f"{joint}_acceleration_mm_s2" for joint in JOINTS]
)
EXPECTED_FILES = {
    "trajectory.txt", "trajectory_rates.csv", "metadata.txt", "theoretical_joint_centers.csv", "ideal_joint_angles.png",
    "theoretical_joint_center_speeds.png", "theoretical_joint_center_velocity_components", "tables_4_2.md",
} | {f"table_4_2_{number}.csv" for number in range(1, 8)}


class TheoryCliTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = "test_theory_" + uuid.uuid4().hex[:8]
        cls.root = Path(tempfile.mkdtemp(prefix="fr5_theory_"))
        cls.result = run_theory_only(cls.root, cls.name, ends=[0, 10, 0, 0, 0, 0], duration=11)
        outputs = sorted(cls.root.iterdir()) if cls.result.returncode == 0 else []
        cls.out = outputs[0] if outputs else None

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)
        remove_web_input_trajectories(cls.name)

    def setUp(self):
        self.assertEqual(self.result.returncode, 0, self.result.stdout[-2000:] + self.result.stderr[-2000:])
        self.assertIsNotNone(self.out)

    def test_output_files(self):
        self.assertTrue(EXPECTED_FILES.issubset({path.name for path in self.out.iterdir()}))
        components = self.out / "theoretical_joint_center_velocity_components"
        self.assertEqual({path.name for path in components.iterdir()},
                         {f"{joint}_velocity_components.png" for joint in JOINTS})
        self.assertEqual(len((self.out / "trajectory.txt").read_text().splitlines()), 1376)

    def test_csv_header(self):
        with (self.out / "theoretical_joint_centers.csv").open(encoding="utf-8") as handle:
            header = handle.readline().strip().split(",")
        self.assertEqual(header, EXPECTED_HEADER)

    def test_metadata_marks_confirmed_model(self):
        # src/web/app.py treats a run without this marker as legacy and rewrites it.
        metadata = (self.out / "metadata.txt").read_text(encoding="utf-8")
        self.assertIn("状态: theory_only_done", metadata)
        self.assertIn("已确认关节中心模型", metadata)
        self.assertIn("理论关节角速度/角加速度: 解析", metadata)

    def test_scheme1_baseline(self):
        rows = read_numeric_csv(self.out / "theoretical_joint_centers.csv")
        row = min(rows, key=lambda item: abs(item["q2_deg"] + 75.009))
        self.assertAlmostEqual(row["time_s"], 5.072, delta=1e-6)
        self.assertAlmostEqual(row["J4_x_mm"], -491.490, delta=1.5e-3)
        self.assertAlmostEqual(row["J4_y_mm"], 0.0, delta=1.5e-3)
        self.assertAlmostEqual(row["J4_z_mm"], 460.362, delta=1.5e-3)
        self.assertAlmostEqual(row["J4_vx_mm_s"], -16.151, delta=0.01)
        self.assertAlmostEqual(row["J4_vz_mm_s"], -25.731, delta=0.01)
        self.assertAlmostEqual(max(item["J4_speed_mm_s"] for item in rows), 30.381, delta=0.01)
        # Cruising at 3 deg/s, J4 has only the normal acceleration v^2 / rho = qd * v.
        self.assertAlmostEqual(row["q2_deg_s"], 3.0, delta=1e-4)
        self.assertAlmostEqual(row["q2_deg_s2"], 0.0, delta=1e-9)
        self.assertAlmostEqual(row["J4_acceleration_mm_s2"], 0.0523599 * 30.381, delta=2e-3)
        self.assertAlmostEqual(rows[-1]["q2_deg"], -60.224987, delta=1e-6)

    def test_tables_match_theory_csv(self):
        markdown = (self.out / "tables_4_2.md").read_text(encoding="utf-8")
        time_k = float(re.search(r"t_k = ([0-9.]+) s", markdown).group(1))
        row = min(read_numeric_csv(self.out / "theoretical_joint_centers.csv"), key=lambda item: abs(item["time_s"] - time_k))
        with (self.out / "table_4_2_4.csv").open(encoding="utf-8") as handle:
            velocity = {cells[0]: cells[1] for cells in csv.reader(handle)}
        for axis in "xyz":
            self.assertAlmostEqual(float(velocity[f"v_{axis}"]), row[f"J4_v{axis}_mm_s"], delta=1e-3)
        self.assertAlmostEqual(float(velocity["‖v_J4‖"]), row["J4_speed_mm_s"], delta=1e-3)
        with (self.out / "table_4_2_7.csv").open(encoding="utf-8") as handle:
            check = {cells[0]: cells[1:3] for cells in csv.reader(handle)}
        theory, difference = (float(value) for value in check["‖a_J4‖"])
        self.assertAlmostEqual(theory, row["J4_acceleration_mm_s2"], delta=1e-3)
        self.assertAlmostEqual(difference, theory, delta=1e-3)
        self.assertIn("单关节模式", markdown)


if __name__ == "__main__":
    unittest.main()
