"""``run --chrono``: the Chrono solve joins the comparison and the tables, and a failed solve only warns."""

import csv
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

from _support import REPO_ROOT

from fr5lab.experiments.kinematics import run as kinematics_run

sys.path.append(str(REPO_ROOT / "src" / "sim"))
from chrono_env import pychrono_available  # noqa: E402

# Scheme 1 shortened: J2 turns 3 deg in 1 s (0.2 s accelerating, 0.6 s cruising, 0.2 s decelerating).
ARGUMENTS = [
    "--theory-only", "--trajectory-source", "generate", "--experiment-name", "chrono",
    "--start", "0,-90,90,0,20,0", "--end", "0,-87,90,0,20,0",
    "--accel-time", "0.2", "--cruise-time", "0.6", "--decel-time", "0.2", "--chrono",
]


class ChronoRunTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="fr5_chrono_run_"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def run_experiment(self) -> Path:
        output = StringIO()
        with redirect_stdout(output):
            code = kinematics_run.run(ARGUMENTS + ["--output-root", str(self.root)])
        self.assertEqual(code, 0, output.getvalue()[-2000:])
        (out,) = self.root.iterdir()
        return out

    @unittest.skipUnless(pychrono_available(), "Chrono Python binding unavailable")
    def test_chrono_solve_is_compared_and_fills_the_platform_column(self):
        out = self.run_experiment()
        self.assertTrue((out / kinematics_run.CHRONO_CSV).is_file())
        metadata = (out / "metadata.txt").read_text(encoding="utf-8")
        self.assertIn("Chrono 求解: Chrono 求解 126 个采样点", metadata)
        with (out / "comparison" / "errors.csv").open(encoding="utf-8", newline="") as handle:
            rows = [row for row in csv.DictReader(handle) if row["platform"] == "chrono"]
        self.assertTrue(rows)
        for row in rows:  # errors.csv keeps 4 decimals
            self.assertLess(float(row["max"]), 1e-3, row)
        self.assertIn("平台仿真值", (out / "tables_4_2.md").read_text(encoding="utf-8"))

    def test_failed_solve_warns_and_keeps_the_theory(self):
        failing = self.root.parent / f"{self.root.name}_failing_solver.py"
        failing.write_text("import sys\nsys.exit('no Chrono here')\n", encoding="utf-8")
        self.addCleanup(failing.unlink)
        with mock.patch.object(kinematics_run, "CHRONO_SOLVER", failing):
            out = self.run_experiment()
        self.assertFalse((out / kinematics_run.CHRONO_CSV).exists())
        self.assertFalse((out / "comparison").exists())
        self.assertIn("Chrono 求解: 失败（no Chrono here）", (out / "metadata.txt").read_text(encoding="utf-8"))
        self.assertNotIn("平台仿真值", (out / "tables_4_2.md").read_text(encoding="utf-8"))

    def test_failure_after_the_solve_keeps_the_theory_tables(self):
        def solved(config):
            # Stands in for the subprocess: the theory CSV has the same columns as the Chrono CSV.
            path = config.output_dir / kinematics_run.CHRONO_CSV
            shutil.copyfile(config.output_dir / "theoretical_joint_centers.csv", path)
            return path

        with mock.patch.object(kinematics_run, "solve_with_chrono", solved), \
                mock.patch.object(kinematics_run, "generate_comparison_results", side_effect=OSError("disk full")):
            out = self.run_experiment()
        metadata = (out / "metadata.txt").read_text(encoding="utf-8")
        self.assertIn("Chrono 求解: 失败（OSError: disk full）", metadata)
        self.assertIn("状态: theory_only_done", metadata)
        tables = (out / "tables_4_2.md").read_text(encoding="utf-8")
        self.assertIn("### 表4.2-1", tables)
        self.assertNotIn("平台仿真值", tables)

    def test_chrono_with_start_file_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "--wait-for-start-file"):
            kinematics_run.run(ARGUMENTS + ["--output-root", str(self.root),
                                            "--wait-for-start-file", str(self.root / "ready")])


if __name__ == "__main__":
    unittest.main()
