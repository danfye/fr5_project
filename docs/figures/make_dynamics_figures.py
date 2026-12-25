"""Figures of experiment 3 for the internal docs: SPH simulation against the wedge theory.

Run from the repository root:

    python3 docs/figures/make_dynamics_figures.py

Reads the force records in work/verified/dynamics_20261224/ (tracked) and fr5lab, writes the
comparison table there and the figures next to this script, and prints the numbers quoted in
docs/experiments/推板推沙理论与仿真对照.md. The pictures of the moving sand need the particle
files, which are too large for the repository; they are drawn when --raw names the folder with
the complete runs (the archive on the NAS or work/sph_plate_sand/runs).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fr5lab.experiments.dynamics import compare, hand  # noqa: E402
from fr5lab.experiments.dynamics.presets import CASES as PRESENT_CASES  # noqa: E402
from fr5lab.experiments.dynamics.presets import Plate  # noqa: E402
from fr5lab.plotting import dynamics as plots  # noqa: E402
from fr5lab.plotting import style  # noqa: E402

EVIDENCE = ROOT / "work" / "verified" / "dynamics_20261224"
# What those runs assumed: an 80 mm plate on an adapter, the sensor upright 120 mm above the tip, a
# 200 mm push. The present plate and stroke are in fr5lab.experiments.dynamics.presets.
PLATE_20261224 = Plate(height=0.080, tip_to_sensor=0.120, fold=0.0, sensor_leans=False)
CASES = {name: replace(case, plate=PLATE_20261224, stroke=0.200) for name, case in PRESENT_CASES.items()}
GEOMETRIES = ("d50_a90", "d50_a60", "d30_a90", "d30_a60")
SHORT_WINDOW_M = (0.020, 0.045)     # covered by the 2.5 mm runs as well


def load(name: str, folder: Path = EVIDENCE) -> compare.Comparison:
    geometry = "_".join(name.split("_")[1:3])
    return compare.compare(folder / name, CASES[f"{geometry}_v30"])


def print_numbers(coarse, fine) -> None:
    for item, other in zip(fine, coarse):
        by_hand = hand.solve(item.case)
        late = [other.push.mean(other.push.horizontal, *w) / other.theory.extended_mean(*w)[0] - 1
                for w in ((0.100, 0.150), (0.150, 0.195))]
        print(f"{item.case.name}: 手算 H {by_hand.horizontal:.2f} N；程序 {item.extended[0]:.2f} N；"
              f"仿真 3.33 mm {item.simulated[0]:.2f} N（{100 * compare.difference(item.simulated[0], item.extended[0]):+.0f}%），"
              f"5 mm {other.simulated[0]:.2f} N；5 mm 的阻力功 {other.work:.2f} J，理论 {other.theory.extended_work():.2f} J；"
              f"100–150 mm {100 * late[0]:+.0f}%，150–195 mm {100 * late[1]:+.0f}%")
    for name in ("a5_d50_a90", "a33_d50_a90", "a25_d50_a90", "a5_d30_a90", "a33_d30_a90", "a25_d30_a90"):
        push = compare.sph_result.load(EVIDENCE / name)
        case = CASES["_".join(name.split("_")[1:3]) + "_v30"]
        expected = compare.theory.solve(case).extended_mean(*SHORT_WINDOW_M)[0]
        value = push.mean(push.horizontal, *SHORT_WINDOW_M)
        print(f"{name}: 20–45 mm 平均 H {value:.2f} N，理论 {expected:.2f} N（{100 * (value / expected - 1):+.0f}%）")
    slow = compare.sph_result.load(EVIDENCE / "a5_d50_a90_v10")
    print(f"d50_a90，5 mm，10 mm/s: H {slow.mean(slow.horizontal, *compare.sph_result.STEADY_WINDOW_M):.2f} N")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", type=Path, help="完整算例的目录；给出后重画砂的运动图")
    args = parser.parse_args()
    coarse = [load(f"a5_{name}") for name in GEOMETRIES]
    fine = [load(f"a33_{name}") for name in GEOMETRIES]
    compare.write_table(EVIDENCE / compare.TABLE_FILE, coarse + fine)
    with style.paper_rc():
        for key, figure in compare.steady_figures(coarse + fine):
            if key != "vertical":
                plots.save(figure, HERE / f"dynamics_steady_{key}.png")
        for item, name in zip(coarse[:2], GEOMETRIES):
            plots.save(plots.stroke_figure(compare.stroke_curves(item)["horizontal"]),
                       HERE / f"dynamics_{name}_horizontal.png")
        for name in GEOMETRIES[:2] if args.raw else ():
            plots.save(compare.sand_picture(load(f"a33_{name}", args.raw), 0.040), HERE / f"dynamics_{name}_sand.png", 150)
    print_numbers(coarse, fine)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
