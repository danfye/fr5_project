"""Judge the full A and B runs the desk backend made in the scripted-hold acceptance.

    python3 work/verified/real_arm_20261220/desk_acceptance/judge_desk_runs.py

Same method as ../judgement/judge_condition_b.py: theory from the base-point method for the preset
(2 s), simulation from the Chrono solve the desk wrote for that condition (chrono_<a|b>_2s.csv),
measured from each run's 20004 joint angles through forward kinematics and the ±144 ms local
quadratic fit, aligned by the lag estimated from the joint angles. Writes judgement_<a|b>.json and
desk_<a|b>_j4_*_three_way.png here.
"""
import json
import sys
from pathlib import Path

from fr5lab.data import read_kinematics_csv
from fr5lab.experiments.kinematics.presets import check, condition
from fr5lab.experiments.kinematics.theory import joint_center_table
from fr5lab.plotting.kinematics import three_way, write_figures

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "judgement"))
from judge_condition_b import measured  # noqa: E402  (shared 20004 → filtered J4 kinematics)

DURATION_S = 2.0


def judge(preset: str) -> dict:
    item = condition(preset, None, DURATION_S, None)
    theory = joint_center_table(check(item).trajectory)
    chrono = read_kinematics_csv(HERE / f"chrono_{preset.lower()}_2s.csv")
    runs = sorted(HERE.glob(f"runs_{preset}_r*"))
    tables = [measured(run) for run in runs]
    report = {"preset": preset, "duration_s": DURATION_S, "fingerprint": item.fingerprint,
              "runs": [run.name for run in runs], "quantities": []}
    for summary in write_figures(HERE, theory, "J4", chrono, tables, prefix=f"desk_{preset.lower()}_j4"):
        judged = three_way(theory, summary["quantity"], "J4", chrono, tables).judgements()
        report["quantities"].append({
            "quantity": summary["quantity"], "unit": summary["unit"], "theory_peak": summary["theory_peak"],
            "simulation": judged["simulation"].as_dict() if judged["simulation"] else None,
            "measured": [entry.as_dict() for entry in judged["measured"]],
            "lag": [entry.as_dict() for entry in judged["lag"]],
        })
    text = json.dumps(report, ensure_ascii=False, indent=1, default=float)
    (HERE / f"judgement_{preset.lower()}.json").write_text(text + "\n", encoding="utf-8")
    return report


def main() -> None:
    for preset in ("A", "B"):
        report = judge(preset)
        for quantity in report["quantities"]:
            verdicts = ", ".join(f"{m['value']:.3g}{'✓' if m['passed'] else '✗'}" for m in quantity["measured"])
            sim = quantity["simulation"]
            print(f"{preset} {quantity['quantity']}: peak {quantity['theory_peak']:.1f} {quantity['unit']}; "
                  f"measured {verdicts}; simulation {sim['value']:.3g}{'✓' if sim['passed'] else '✗'}; "
                  f"lag {[lag['value'] for lag in quantity['lag']]} ms")


if __name__ == "__main__":
    main()
