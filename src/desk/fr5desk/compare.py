"""Step 7: theory, simulation and one measured run of the current condition, judged and drawn.

The PNGs come from :mod:`fr5lab.plotting.kinematics` (paper style, threshold lines) and go into
the report; the frontend draws the same series interactively. Measured runs are the local-fit
tables (±144 ms), lag-aligned by :func:`fr5lab.data.estimate_lag` inside the three-way module.

A comparison is kept with ``newest``, the latest complete run when it was made: once there is a
newer one it is :func:`outdated` and made again with that run. The student's own choice of a run
holds until then. With another run what was exported before no longer counts.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from fr5desk import kinematics
from fr5desk.records import Session, write_json
from fr5lab.experiments.kinematics.compare import save_three_way_figures

NAMES = {"position": "位移", "velocity": "速度", "acceleration": "加速度"}


def _run(session: Session, index: int, fingerprint: Optional[str] = None) -> Dict[str, object]:
    runs = session.real_runs(fingerprint)
    if not 1 <= index <= len(runs):
        raise ValueError(f"没有第 {index} 次运行")
    run = runs[index - 1]
    if run["outcome"] != "completed":
        raise ValueError(f"第 {index} 次运行未完成（{run['reason']}），不能用于对照")
    return run


def _without_nan(judgement: Dict[str, object]) -> Dict[str, object]:
    """JSON has no NaN: a value that could not be computed is None."""
    return {key: None if isinstance(value, float) and math.isnan(value) else value for key, value in judgement.items()}


def default_run(session: Session, fingerprint: Optional[str] = None) -> Optional[int]:
    completed = [run["index"] for run in session.real_runs(fingerprint) if run["outcome"] == "completed"]
    return completed[-1] if completed else None


def outdated(session: Session) -> bool:
    """There is a complete run the comparison has not been made with (or none was made yet)."""
    newest = default_run(session)
    return newest is not None and (session.progress().get("compare") or {}).get("newest") != newest


def build(session: Session, index: int) -> Dict[str, object]:
    """Figures, judgements and the detail rows for run ``index``; stored in the session."""
    fingerprint = session.fingerprint
    newest = default_run(session, fingerprint)
    run = _run(session, index, fingerprint)
    theory = kinematics.theory_table(session, fingerprint)
    simulation = kinematics.simulation_table(session, fingerprint)
    measured = kinematics.measured_table(session.directory / run["dir"])
    if measured is None:
        raise ValueError(f"第 {index} 次运行没有测量数据")
    platforms = {"actual_fit": measured}
    if simulation is not None:
        platforms["chrono"] = simulation
    out = session.condition_dir(fingerprint) / "compare" / f"run{index:02d}"
    summaries = save_three_way_figures(out, theory, platforms, kinematics.POINT)
    judgements: List[Dict[str, object]] = []
    rows: List[Dict[str, object]] = []
    figures = []
    lag = None
    for summary in summaries:
        quantity = summary["quantity"]
        figures.append({"quantity": quantity, "title": f"J4 {NAMES[quantity]}", "png": "/files/" + session.relative(summary["path"])})
        for source, judgement in (("实测", (summary["measured_judgements"] or [None])[0]),
                                  ("仿真", summary["simulation_judgement"])):
            if judgement is None:
                continue
            judgement = _without_nan(judgement)
            judgements.append({**judgement, "source": source, "quantity": quantity})
            rows.append({"quantity": NAMES[quantity], "source": source,
                         "statistic": judgement["statistic"], "value": judgement["value"],
                         "threshold": judgement["threshold"], "unit": judgement["unit"],
                         "passed": judgement["passed"], "note": judgement.get("note", "")})
        if lag is None and summary["lag_judgements"]:
            lag = summary["lag_judgements"][0]
    result = {"run": index, "newest": newest, "judgements": judgements, "lag": lag, "figures": figures, "rows": rows,
              "passed": all(item["passed"] is not False for item in judgements) and (lag is None or lag["passed"])}
    write_json(out / "compare.json", result)
    stored = session.progress(fingerprint).get("compare") or {}
    if (stored.get("run"), stored.get("newest")) != (index, newest):
        session.update_progress(fingerprint=fingerprint, report=None)
    session.update_progress(fingerprint=fingerprint, compare=result)
    session.event("compare", run=index, passed=result["passed"])
    return result


def payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or session.fingerprint is None:
        return None
    return session.progress().get("compare")


def series(session: Session) -> Dict[str, object]:
    stored = session.progress().get("compare")
    if not stored:
        raise ValueError("请先生成对照")
    run = _run(session, stored["run"])
    theory = kinematics.theory_table(session)
    others, numbers = [], []
    for other in session.real_runs():
        if other["outcome"] == "completed" and other["index"] != run["index"]:
            table = kinematics.measured_table(session.directory / other["dir"])
            if table is not None:
                others.append(table)
                numbers.append(other["index"])
    measured = kinematics.measured_table(session.directory / run["dir"])
    return {**kinematics.curves(theory, kinematics.simulation_table(session), [measured], others), "other_runs": numbers}
