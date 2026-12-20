"""Judge the condition-B runs of this directory with fr5lab.tolerance and draw the three-way figures.

    python3 work/verified/real_arm_20261220/judgement/judge_condition_b.py 2   # or 3 (seconds)

Theory: the base-point method for preset B with the given duration; simulation: the Chrono solve
written by the run (chrono_b_<T>s.csv); measured: each run's 20004 joint angles through forward
kinematics and the ±144 ms local quadratic fit (fr5lab.data.filtered_kinematics), aligned by the
lag estimated from the joint angles. Writes judgement_<T>s.json and cond_b<T>s_j4_*_three_way.png here.
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

from fr5lab.data import KinematicsTable, filtered_kinematics, read_kinematics_csv
from fr5lab.experiments.kinematics.presets import check, condition
from fr5lab.experiments.kinematics.theory import joint_center_table
from fr5lab.model import forward_kinematics
from fr5lab.plotting.kinematics import three_way, write_figures

HERE = Path(__file__).resolve().parent


def measured(run: Path) -> KinematicsTable:
    with (run / "actual_state_20004.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    time_s = np.array([float(row["time_s"]) for row in rows])
    q_deg = np.array([[float(row[f"q{j}_deg"]) for j in range(1, 7)] for row in rows])
    centers = np.array([forward_kinematics(q).centers for q in q_deg])
    zeros = np.zeros_like(centers)
    return filtered_kinematics(KinematicsTable(time_s, q_deg, np.zeros_like(q_deg), centers, zeros, zeros))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("duration", type=int, choices=(2, 3))
    duration = parser.parse_args().duration
    item = condition("B", None, float(duration), None)
    theory = joint_center_table(check(item).trajectory)
    chrono = read_kinematics_csv(HERE / f"chrono_b_{duration}s.csv")
    runs = sorted(HERE.parent.glob(f"cond_b_{duration}s_r*"))
    tables = [measured(run) for run in runs]
    report = {"preset": "B", "duration_s": duration, "fingerprint": item.fingerprint,
              "runs": [run.name for run in runs], "quantities": []}
    for summary in write_figures(HERE, theory, "J4", chrono, tables, prefix=f"cond_b{duration}s_j4"):
        judged = three_way(theory, summary["quantity"], "J4", chrono, tables).judgements()
        report["quantities"].append({
            "quantity": summary["quantity"], "unit": summary["unit"], "theory_peak": summary["theory_peak"],
            "simulation": judged["simulation"].as_dict() if judged["simulation"] else None,
            "measured": [item.as_dict() for item in judged["measured"]],
            "lag": [item.as_dict() for item in judged["lag"]],
        })
    text = json.dumps(report, ensure_ascii=False, indent=1, default=float)
    (HERE / f"judgement_{duration}s.json").write_text(text + "\n", encoding="utf-8")
    for quantity in report["quantities"]:
        verdicts = ", ".join(f"{m['value']:.3g}{'✓' if m['passed'] else '✗'}" for m in quantity["measured"])
        print(f"{quantity['quantity']}: peak {quantity['theory_peak']:.1f} {quantity['unit']}; measured {verdicts}; "
              f"lag {[lag['value'] for lag in quantity['lag']]} ms")


if __name__ == "__main__":
    main()
