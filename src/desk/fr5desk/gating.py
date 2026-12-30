"""Which step of the experiment may be entered, and why the others are locked (UI spec §6.1).

This module is the only place that decides step availability; the frontend shows the result and
the API refuses navigation and actions on a locked step. :func:`evaluate` is a pure function of
:class:`Inputs`, so the rules are tested without a server.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from fr5desk import config

# Steps whose result belongs to one condition fingerprint; a new fingerprint asks for them again.
PER_CONDITION = ("handcalc", "theory", "simulation", "real", "compare", "report")
# Steps that may be left undone: the next one opens with the step before them. The real step of experiment 1
# has its own rule about the calibration (_specific_reason).
OPTIONAL = ("handcalc", "calibration")
# Steps on whose page the arm is connected and moved; leaving the last of them releases it.
ARM_STEPS = ("calibration", "real")


@dataclass
class Inputs:
    """Everything the rules look at, for the current session and condition."""

    experiment: str = "e2"
    has_session: bool = False
    quiz_done: bool = False
    condition_ok: bool = False
    handcalc_remaining: Optional[int] = None     # items neither passed nor out of tries; None before the question
    theory_done: bool = False
    simulation_done: bool = False
    simulation_collision: Optional[str] = None   # collision description when the simulation found one
    robot_enabled: bool = True
    robot_problems: Sequence[str] = ()           # red status items (stale 20004, faults, e-stop, layout); block arming
    sensor_problem: Optional[str] = None         # experiments 1 and 3: why the force sensor may not be used
    sensor_checked: bool = False                 # experiment 1: its zero and self check passed in this session
    calibration_done: bool = False               # the students' calibration is measured and computed
    completed_runs: int = 0                      # experiments 1 and 3: 1 once every case is measured
    runs_required: int = 1
    analysis_done: bool = False
    analysis_overtaken: bool = False             # an analysis is saved, but for another run than the one to compare
    report_done: bool = False
    moving: bool = False
    maintenance: bool = False
    # Per-condition steps finished for an earlier fingerprint (shown as 需重做 when not done now).
    done_elsewhere: Sequence[str] = field(default_factory=tuple)


def _done(inputs: Inputs) -> Dict[str, bool]:
    return {
        "prepare": inputs.quiz_done,
        "condition": inputs.condition_ok,
        "handcalc": inputs.handcalc_remaining == 0,
        "theory": inputs.theory_done,
        "simulation": inputs.simulation_done and inputs.simulation_collision is None,
        "calibration": inputs.calibration_done,
        "real": inputs.completed_runs >= inputs.runs_required,
        "compare": inputs.analysis_done,
        "report": inputs.report_done,
    }


def _specific_reason(key: str, inputs: Inputs) -> Optional[str]:
    """The rule of a step beyond 'the previous step is done'."""
    if key in ARM_STEPS:
        if not inputs.simulation_done:
            return "请先完成仿真"
        if inputs.simulation_collision:
            return inputs.simulation_collision if inputs.experiment == "e3" else f"仿真发现碰撞：{inputs.simulation_collision}"
        if not inputs.robot_enabled:
            return "这台电脑没有连接机械臂"
        if inputs.sensor_problem:
            return inputs.sensor_problem
    if key == "real" and inputs.experiment == "e1" and not inputs.sensor_checked:
        return "请先完成传感器的清零和自检"
    if key == "compare" and inputs.completed_runs < inputs.runs_required:
        if inputs.experiment in ("e1", "e3"):
            return "请先测完全部工况" if inputs.experiment == "e1" else "请先测完两个工况"
        return f"还差 {inputs.runs_required - inputs.completed_runs} 次完整的实机运行"
    if key == "report" and not inputs.analysis_done:
        return "实测数据换过了，请检查误差分析并重新保存" if inputs.analysis_overtaken else "请填写误差分析"
    return None


def evaluate(inputs: Inputs, current: Optional[str] = None) -> List[Dict[str, object]]:
    """State and lock reason of every step; ``current`` is shown as active when it is not locked."""
    done = _done(inputs)
    result = []
    previous_done = True
    previous_title = ""
    for index, (key, title) in enumerate(config.STEPS[inputs.experiment], start=1):
        reason = ""
        if not inputs.has_session:
            reason = "请先开始实验（填写学号）"
        elif inputs.maintenance:
            reason = "维护模式中"
        elif not previous_done:
            reason = _specific_reason(key, inputs) if key in (*ARM_STEPS, "compare", "report") else None
            reason = reason or f"请先完成：{previous_title}"
        else:
            reason = _specific_reason(key, inputs) or ""
        if reason:
            state = "locked"
        elif key == current:
            state = "active"
        elif done[key]:
            state = "done"
        elif key in PER_CONDITION and key in inputs.done_elsewhere:
            state = "redo"
        else:
            state = "available"
        result.append({"key": key, "index": index, "title": title, "state": state, "reason": reason,
                       "done": done[key] and not reason})
        if key not in OPTIONAL:
            previous_done = done[key] and not reason
            previous_title = title
    return result


def arming_reason(inputs: Inputs) -> Optional[str]:
    """Why the arm may not be armed although the real step is open: the red status items.

    They do not lock the step itself, because 「连接机械臂」 on that step is what reconnects 20004.
    """
    return "；".join(inputs.robot_problems) or None


def unlocked(steps: Sequence[Dict[str, object]], key: str) -> bool:
    return any(item["key"] == key and item["state"] != "locked" for item in steps)


def reason(steps: Sequence[Dict[str, object]], key: str) -> str:
    for item in steps:
        if item["key"] == key:
            return str(item["reason"])
    raise KeyError(key)
