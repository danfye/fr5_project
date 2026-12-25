"""Experiment 3 simulation side: the solver input, reading results, comparison with the theory."""

import contextlib
import csv
import io
import json
import math
import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

import _support  # puts src on the path
from fr5lab.experiments.dynamics import compare, motion, run, sph_result, wedge
from fr5lab.experiments.dynamics.presets import CASES
from fr5lab.experiments.dynamics.sph_case import SphSettings, solver_input, write_case


class SolverInput(unittest.TestCase):
    def test_material_and_contact_follow_the_case(self):
        case = CASES["d50_a60_v30"]
        data = solver_input(case, SphSettings())
        self.assertAlmostEqual(data["Physical Properties of Sph"]["Density"] * 9.81, case.sand.unit_weight)
        self.assertEqual(data["Granular Phase"]["MC friction angle (deg)"], 35.0)
        self.assertAlmostEqual(data["Boundary Conditions"]["Friction Coefficient"], math.tan(math.radians(17.5)))
        self.assertEqual(data["Plate Push"]["Rake Angle (deg)"], 60.0)
        # The solver's domain ends 120 mm above the tip; the plate goes on to the sensor.
        self.assertEqual((data["Plate Push"]["Plate Height"], case.plate.height), (0.120, 0.160))

    def test_step_fits_the_output_interval_and_scales_with_the_spacing(self):
        settings = SphSettings()
        step = settings.time_step(1530.0)
        self.assertAlmostEqual((settings.force_interval_s / step) % 1.0, 0.0, places=6)
        self.assertLess(SphSettings(spacing=0.0025).time_step(1530.0), 0.55 * step)

    def test_plate_thinner_than_the_contact_search_is_refused(self):
        with self.assertRaises(ValueError):
            solver_input(CASES["d50_a90_v30"], SphSettings(min_plate_layers=2.0))

    def test_written_path_starts_at_depth(self):
        with tempfile.TemporaryDirectory() as folder:
            write_case(Path(folder), CASES["d30_a90_v30"], SphSettings())
            table = np.loadtxt(Path(folder) / "plate_path.csv", delimiter=",", skiprows=1)
            self.assertAlmostEqual(table[0, 2], -0.03)
            self.assertAlmostEqual(table[-1, 1], 0.1)


def fake_run(folder: Path, case, push_force: float, lift: float, height: float, spacing: float = 0.005,
             alpha: float = 0.1) -> Path:
    """A finished run whose plate force is constant during the push, with a flat bed in one frame."""
    settings = SphSettings(spacing=spacing, viscosity_alpha=alpha)
    write_case(folder, case, settings)
    out = folder / "out"
    (out / "frames").mkdir(parents=True)
    path = motion.plate_path(case)
    lean = height / math.tan(math.radians(case.rake_deg))
    tip_moment = -(height * push_force) + lean * lift
    with (out / "plate_force.csv").open("w") as force, (out / "plate_faces.csv").open("w") as faces:
        force.write("time_s,phase,tip_x_m,tip_z_m,vx_m_s,vz_m_s,Fx_N,Fy_N,Fz_N,Tx_Nm,Ty_Nm,Tz_Nm,Fx_std_N\n")
        names = [f"{face}_{q}" for face in sph_result.FACES for q in ("Fx", "Fz", "Ty")]
        faces.write("time_s,phase,tip_x_m," + ",".join(names) + "\n")
        for t, x, z, vx, vz, phase in zip(path.time_s, path.x, path.z, path.vx, path.vz, path.phase):
            on = 1.0 if phase == motion.PUSH else 0.0
            force.write(f"{t},{phase},{x},{z},{vx},{vz},{-push_force * on},0,{lift * on},0,{tip_moment * on},0,0\n")
            faces.write(f"{t},{phase},{x},{-push_force * on},{lift * on},{tip_moment * on}" + ",0" * 18 + "\n")
    s = settings.spacing
    x, y, z = np.meshgrid(np.arange(-0.1 + s / 2, 0.4, s), np.arange(-0.025 + s / 2, 0.025, s),
                          -np.arange(s / 2, 0.12, s), indexing="ij")
    table = np.zeros((x.size, 14), dtype=np.float32)
    table[:, 0], table[:, 1], table[:, 2] = x.ravel(), y.ravel(), z.ravel()
    raw = struct.pack("<i", len(table)) + struct.pack("<3d", 1.7, 0.04, -case.depth) + table.tobytes()
    (out / "frames" / "0001.bin").write_bytes(raw)
    (out / "summary.json").write_text(json.dumps({"status": "complete", "spacing_m": s}))
    return folder


class Comparing(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def test_theory_forces_come_back_unchanged(self):
        for name in ("d50_a90_v30", "d50_a60_v30"):
            with self.subTest(case=name):
                case = CASES[name]
                plane = wedge.plane(case)
                folder = fake_run(self.root / name, case, plane.horizontal, plane.vertical, plane.point_height)
                item = compare.compare(folder, case)
                np.testing.assert_allclose(item.simulated, item.plane, atol=1e-5)
                self.assertAlmostEqual(item.work, item.theory.plane_work(), delta=0.01 * item.work)
                self.assertAlmostEqual(item.point_height, plane.point_height, places=5)

    def test_strip_is_compared_with_a_wide_plate(self):
        case = CASES["d50_a90_v30"]
        folder = fake_run(self.root / "strip", case, 15.0, 4.0, 0.02)
        whole = compare.compare(folder, case)
        data = json.loads((folder / "case.json").read_text())
        data["Plate Push"].update({"Periodic Y": True, "Bed Width": 0.02})
        (folder / "case.json").write_text(json.dumps(data))
        strip = compare.compare(folder, case)
        self.assertAlmostEqual(strip.simulated[0], 5 * whole.simulated[0])
        self.assertLess(strip.extended[0], whole.extended[0])

    def test_runs_that_differ_in_spacing_only_are_carried_on_to_zero_spacing(self):
        case = CASES["d50_a90_v30"]
        runs = [("coarse", 18.0, 0.005, 0.1), ("fine", 17.0, 0.004, 0.1), ("viscous", 25.0, 0.004, 0.3)]
        items = [compare.compare(fake_run(self.root / name, case, force, 4.0, 0.02, spacing, alpha), case)
                 for name, force, spacing, alpha in runs]
        (result,) = compare.to_zero_spacing(items)
        self.assertEqual(result.spacings, (0.004, 0.005))
        np.testing.assert_allclose([result.simulated[0], result.front[0], result.step[0]], [13.0, 13.0, 4.0])
        self.assertEqual(compare.to_zero_spacing(items[1:]), [])
        compare.write_table(self.root / "table.csv", items)
        with (self.root / "table.csv").open(encoding="utf-8") as stream:
            last = [r for r in csv.DictReader(stream) if r["run"] == "zero_spacing"]
        self.assertEqual([(r["quantity"], r["simulation"], r["simulation_front_face"]) for r in last[:2]],
                         [("H", "13.0000", "13.0000"), ("V", "4.0000", "4.0000")])

    def test_unfinished_run_is_refused(self):
        folder = fake_run(self.root / "a", CASES["d30_a90_v30"], 5.0, 1.0, 0.01)
        (folder / "out" / "summary.json").write_text(json.dumps({"status": "diverged", "spacing_m": 0.005}))
        with self.assertRaises(ValueError):
            sph_result.load(folder)

    def test_run_of_another_case_is_refused(self):
        folder = fake_run(self.root / "a", CASES["d30_a90_v30"], 5.0, 1.0, 0.01)
        case = CASES["d30_a90_v30"]
        compare.compare(folder, case)
        for other in (CASES["d30_a60_v30"], CASES["d50_a90_v30"], case.with_sand(friction_deg=30.0),
                      replace(case, plate=replace(case.plate, height=0.080)),
                      replace(case, plate=replace(case.plate, width=0.120))):
            with self.assertRaises(ValueError):
                compare.compare(folder, other)

    def test_runs_of_2026_12_24_do_not_pass_for_the_present_plate(self):
        folder = _support.REPO_ROOT / "work/verified/dynamics_20261224/a5_d50_a90"
        with self.assertRaisesRegex(ValueError, "板高（0.08）"):
            compare.compare(folder, CASES["d50_a90_v30"])

    def test_command_line(self):
        first = fake_run(self.root / "a", CASES["d50_a90_v30"], 15.0, 4.0, 0.02)
        second = fake_run(self.root / "b", CASES["d50_a60_v30"], 8.0, -1.0, 0.02)
        out = self.root / "report"
        with contextlib.redirect_stdout(io.StringIO()) as text:
            run.main(["compare", "--run", f"d50_a90_v30={first}", "--run", f"d50_a60_v30={second}",
                      "--output-dir", str(out)])
            run.main(["theory", "--output-dir", str(out)])
        self.assertIn("仿真 H 15.00 N；平面楔体 13.16 N (+14%)", text.getvalue())
        with (out / "comparison.csv").open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([r["quantity"] for r in rows], ["H", "V", "M", "W"] * 2)
        for name in ("a_horizontal.png", "b_sand.png", "steady_moment.png", "theory_table.csv"):
            self.assertGreater((out / name).stat().st_size, 500)


class PresentPlate(unittest.TestCase):
    """The four runs of 2026-12-25 with the plate and stroke of the manual, against its formula."""

    LIMITS = ((0.020, 0.060, 0.25), (0.060, 0.0999, 0.20))

    def test_force_and_moment_stay_near_the_formula(self):
        for geometry in ("d50_a90", "d50_a60", "d30_a90", "d30_a60"):
            case = CASES[f"{geometry}_v30"]
            item = compare.compare(_support.REPO_ROOT / "work/verified/dynamics_20261225" / f"h120_{geometry}", case)
            for low, high, limit in self.LIMITS:
                force, _, moment = item.theory.extended_mean(low, high)
                for name, values, expected in (("H", item.push.horizontal, force),
                                               ("M", item.push.moment(case), moment)):
                    with self.subTest(case=case.name, quantity=name, stretch=(low, high)):
                        self.assertLess(abs(compare.difference(item.push.mean(values, low, high), expected)), limit)


class Smoothing(unittest.TestCase):
    def test_running_mean_keeps_a_straight_line(self):
        s = np.linspace(0, 0.2, 1001)
        np.testing.assert_allclose(sph_result.smooth(3 * s, s, 0.0041)[20:-20], 3 * s[20:-20], atol=1e-9)


if __name__ == "__main__":
    unittest.main()
