"""Experiment 1 (statics): what each step does, in terms of fr5lab calls.

Like :mod:`fr5desk.kinematics` for experiment 2. Results of a plan (hand calculation, theory,
simulation, readings) are in the session's per-condition progress. The students' part of the
sensor calibration belongs to the session, whatever the plan: ``session.data["calibration"]``. Every
reading keeps the raw values, ``wrench``, the same in the sensor frame S, and ``origin``, the teacher's
calibration behind it; loads are differences of readings with the same origin, so they can be computed
again at any time.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5desk import config, exercises, kinematics
from fr5desk.calibration import Calibration
from fr5desk.records import Session, write_json
from fr5desk.sensing import Reading
from fr5desk.station import Station
from fr5lab import frames, ft
from fr5lab.experiments.statics import calibration as sensor
from fr5lab.experiments.statics import compare, handcalc, presets, theory
from fr5lab.model import forward_kinematics

CHRONO_SOLVER = config.SIM_DIR / "chrono_statics.py"
CHRONO_TIMEOUT_S = 120.0
PLAN_JSON, RESULT_JSON, THEORY_JSON = "plan.json", "statics.json", "theory.json"
# The plate before a teacher has calibrated it; its weight is taken out of the result.
DESIGN_PLATE = {"mass_kg": 0.40, "centroid_mm": [0.0, 0.0, 25.0]}

FORGOTTEN_N = 0.5       # an unloaded reading this far from the last one: something still hangs on the plate
NOTHING_HANGS_N = 0.3   # a loaded reading this close to the unloaded one: the weight was not hung
WRONG_LOAD_N, WRONG_LOAD_RELATIVE, WRONG_POINT_MM = 0.5, 0.05, 10.0
# The plate was mounted at another angle: J4 is somewhere else in S.
TURNED_DEG = 1.0
RENEWED = "老师重新标定了传感器，请先重新清零和自检"

# Symbols and terms are those of the textbook (docs/experiments/教材符号对照.md).
INTRO = [
    "机械臂末端的开孔板上挂着几个砝码，它们的重力组成平行力系。六维力传感器一次测出这个力系的主矢和对传感器原点 $O_s$ 的主矩。",
    r"$$\vec F_{\mathrm R}=\sum_{i=1}^{n}\vec F_i,\qquad \vec M_{O_s}=\sum_{i=1}^{n}\vec r_i\times\vec F_i$$",
    r"$\vec r_i$ 是从 $O_s$ 到第 $i$ 个挂点的矢径。传感器坐标系的 $z_s$ 轴竖直向下，砝码重力的坐标为 $(0,\,0,\,m_ig)$，所以",
    r"$$F_z=\sum_{i=1}^{n}m_ig$$",
    r"$$M_x=\sum_{i=1}^{n}m_ig\,y_i,\qquad M_y=-\sum_{i=1}^{n}m_ig\,x_i$$",
    "主矢不为零且与主矩垂直，力系可以简化为一个合力，作用线通过板上的点 $C$：",
    r"$$x_C=-\frac{M_y}{F_z},\qquad y_C=\frac{M_x}{F_z}$$",
    "测量之前先标定传感器：挂上已知的砝码，看读数与砝码的重力是否一致。",
]
QUIZ = [
    {"key": "q1", "text": r"几个砝码的重力 $\vec F_i$ 组成一个力系，$\vec r_i$ 是从 $O_s$ 到第 $i$ 个挂点的矢径。力系对 $O_s$ 的主矩是",
     "options": [{"key": "a", "text": r"$\sum_i\vec r_i\times\vec F_i$"},
                 {"key": "b", "text": r"$\sum_i\vec F_i\times\vec r_i$"},
                 {"key": "c", "text": r"$\left(\sum_i\vec r_i\right)\times\left(\sum_i\vec F_i\right)$"}], "answer": "a"},
    {"key": "q2", "text": "换一个长一些的挂钩，砝码的位置降低，但仍在同一个孔的正下方。砝码的重力对 $O_s$ 的矩",
     "options": [{"key": "a", "text": "增大"}, {"key": "b", "text": "减小"}, {"key": "c", "text": "不变"}], "answer": "c"},
    {"key": "q3", "text": r"$z_s$ 轴竖直向下，重力为 $G$ 的砝码挂在 $x_s$ 轴正方向的孔 $(x,\,0)$ 中。它对 $O_s$ 的矩的坐标是",
     "options": [{"key": "a", "text": r"$M_x=Gx,\ M_y=0$"}, {"key": "b", "text": r"$M_x=0,\ M_y=-Gx$"},
                 {"key": "c", "text": r"$M_x=0,\ M_y=Gx$"}], "answer": "b"},
    {"key": "q4", "text": "把一个力系向一点简化，一般得到",
     "options": [{"key": "a", "text": "一个合力"}, {"key": "b", "text": "一个力和一个力偶，分别由主矢和对该点的主矩确定"},
                 {"key": "c", "text": "大小相等、方向相反的两个力"}], "answer": "b"},
    {"key": "q5", "text": "把简化中心换到另一点",
     "options": [{"key": "a", "text": "主矢不变，主矩一般要改变"}, {"key": "b", "text": "主矢和主矩都不变"},
                 {"key": "c", "text": "主矢和主矩一般都要改变"}], "answer": "a"},
    {"key": "q6", "text": "砝码重力组成的力系主矢不为零，对 $O_s$ 的主矩也不为零，两者互相垂直。这个力系的最简形式是",
     "options": [{"key": "a", "text": "平衡力系"}, {"key": "b", "text": "合力偶"}, {"key": "c", "text": "合力"},
                 {"key": "d", "text": "力螺旋"}], "answer": "c"},
    {"key": "q7", "text": "0.5 kg 和 1 kg 的砝码分别挂在两个孔中，合力的作用线通过两孔连线上的",
     "options": [{"key": "a", "text": "中点"}, {"key": "b", "text": "靠近 1 kg 砝码的三等分点"},
                 {"key": "c", "text": "靠近 0.5 kg 砝码的三等分点"}], "answer": "b"},
    {"key": "q8", "text": "开孔板和砝码静止，只由传感器支承。以板和砝码为研究对象，可以列出的独立平衡方程有",
     "options": [{"key": "a", "text": "2 个"}, {"key": "b", "text": "3 个"},
                 {"key": "c", "text": "6 个，正好求出传感器约束力和约束力偶的 6 个分量"}], "answer": "c"},
    {"key": "q9", "text": "挂砝码之前先在空载时读一次数，是为了",
     "options": [{"key": "a", "text": "扣除板的自重和传感器的零点"}, {"key": "b", "text": "让砝码停止摆动"},
                 {"key": "c", "text": "扩大传感器的量程"}], "answer": "a"},
    {"key": "q10", "text": "标定时以砝码的重力为横坐标、传感器的读数为纵坐标作图，得到一条斜率为 1.02 的直线，说明",
     "options": [{"key": "a", "text": "读数总比实际的力大 0.02 N"}, {"key": "b", "text": "读数总比实际的力大 2%"},
                 {"key": "c", "text": "传感器的重复性是 2%"}], "answer": "b"},
]
CENTRE_NAMES = {"sensor": "$O_s$", "hole": r"$O^\prime$", "j4": "$J_4$"}


def _list(values: Sequence[float], digits: int = 6) -> List[float]:
    return [round(float(value), digits) + 0.0 for value in values]


def _point(point: Optional[Sequence[float]]) -> Optional[List[float]]:
    return None if point is None else _list(point, 2)


# --- the 3D view -----------------------------------------------------------------------------------

@lru_cache(maxsize=4)
def scene(psi0_deg: float = 0.0, thickness_mm: float = ft.THICKNESS_MM) -> Dict[str, object]:
    """The plate on the sensor: where S sits on the last mesh, and the arm in the measuring pose (CAD, metres)."""
    zero = [0.0] * 6
    rotation = ft.sensor_rotation(zero, psi0_deg)
    origin = forward_kinematics(zero).point("flange") + thickness_mm * rotation[:, 2]
    placed = np.eye(4)
    placed[:3, :3], placed[:3, 3] = frames.BASE_TO_CAD @ rotation, frames.base_point_to_cad(origin)
    carrier = np.array(kinematics.pose_matrices(zero)[-1]).reshape(4, 4).T
    return {"matrix": [round(float(value), 9) for value in (np.linalg.inv(carrier) @ placed).T.reshape(-1)],
            "edge_mm": presets.PLATE_EDGE_MM, "holes": [list(hole) for hole in presets.holes()],
            "pose": kinematics.pose_matrices(presets.MEASURE_POSE_DEG), "pose_deg": list(presets.MEASURE_POSE_DEG)}


# --- steps 1 and 2: preparation, load cases --------------------------------------------------------

def prepare_payload(session: Optional[Session]) -> Dict[str, object]:
    return exercises.quiz_payload(INTRO, QUIZ, session)


def submit_quiz(session: Session, answers: Dict[str, str]) -> None:
    exercises.submit_quiz(QUIZ, session, answers)


def form(station: Station) -> Dict[str, object]:
    """What the students can choose from, and what the form starts with."""
    first = presets.DEFAULT_PLAN
    return {"weights_g": list(station.weights_g), "hook_g": float(station.get("statics.hook_mass_g")),
            "gravity": float(station.get("statics.g_m_s2")), "pitch_mm": presets.PITCH_MM, "reach": presets.REACH,
            "max_total_g": presets.MAX_TOTAL_G, "single_holes": list(presets.SINGLE_HOLES),
            "several_weights": list(presets.SEVERAL_WEIGHTS),
            "default": {"single_g": first.single_g, "single_holes": [list(hole) for hole in first.single_holes],
                        "several": [{"g": grams, "hole": list(hole)} for grams, hole in first.several],
                        "centre": list(first.centre)}}


def _judged(plan: presets.Plan, station: Station) -> Dict[str, object]:
    problems = presets.problems(plan, station.weights_g)
    return {**plan.canonical(), "ok": not problems, "problems": problems}


def set_condition(session: Session, payload: Mapping[str, object], station: Station, psi0_deg: float) -> bool:
    """Check the students' load cases; True when they differ from the current ones (later steps are redone)."""
    plan = presets.plan(payload, hook_g=float(station.get("statics.hook_mass_g")),
                        gravity=float(station.get("statics.g_m_s2")), psi0_deg=psi0_deg)
    stored = _judged(plan, station)
    changed = session.set_condition(plan.fingerprint, plan.canonical())
    session.update_progress(fingerprint=plan.fingerprint, condition=stored)
    session.event("condition", fingerprint=plan.fingerprint, ok=stored["ok"], problems=stored["problems"])
    if stored["ok"]:
        session.complete_step("condition")
    return changed


def recheck_condition(session: Session, station: Station, calibration: Optional[Calibration]) -> None:
    """Judge the current load cases again with the weights, the settings and the calibration of now."""
    stored = session.progress().get("condition")
    if stored:
        found = _judged(presets.stored_plan(stored), station)
        if (stored["hook_g"], stored["gravity"]) != (round(float(station.get("statics.hook_mass_g")), 3),
                                                     round(float(station.get("statics.g_m_s2")), 4)):
            found = {**found, "ok": False, "problems": ["老师改了挂钩的质量或重力加速度，请重新确定工况"]}
        elif calibration is not None and not measured(session) \
                and abs(stored["psi0_deg"] - calibration.frame.psi0_deg) > TURNED_DEG:
            found = {**found, "ok": False, "problems": ["开孔板的安装角与确定工况时不同，请重新确定工况"]}
        session.update_progress(condition=found)


def reopen(session: Session, station: Station, calibration: Optional[Calibration]) -> None:
    for fingerprint, progress in session.data["progress"].items():
        if (progress.get("simulation") or {}).get("state") == "running":
            session.update_progress(fingerprint=fingerprint, simulation=None)
    renew(session, calibration)
    recheck_condition(session, station, calibration)


def planned(session: Session, fingerprint: Optional[str] = None) -> Optional[presets.Plan]:
    """The current load cases, None while there are none that can be used."""
    stored = session.progress(fingerprint).get("condition") if (fingerprint or session.fingerprint) else None
    return presets.stored_plan(stored) if stored and stored["ok"] else None


def _need_plan(session: Session) -> presets.Plan:
    plan = planned(session)
    if plan is None:
        raise ValueError("请先确定工况")
    return plan


def _loads(loads: Sequence[theory.Load], gravity: float) -> List[Dict[str, object]]:
    return [{"mass_kg": round(load.mass_kg, 6), "hole": [load.x_mm, load.y_mm], "force_n": round(load.mass_kg * gravity, 6)}
            for load in loads]


def condition_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or session.fingerprint is None:
        return None
    stored = session.progress().get("condition")
    if stored is None:
        return None
    plan = presets.stored_plan(stored)
    return {"fingerprint": session.fingerprint, **stored,
            "cases": [{"key": case.key, "title": case.title, "loads": _loads(case.loads, plan.gravity)} for case in plan.cases()]
            if stored["ok"] else []}


# --- step 3: hand calculation ----------------------------------------------------------------------

def handcalc_remaining(session: Session, fingerprint: Optional[str] = None) -> Optional[int]:
    plan = planned(session, fingerprint)
    if plan is None:
        return None
    return exercises.remaining([item.key for item in handcalc.items(plan)], session.progress(fingerprint).get("handcalc", {}),
                               handcalc.MAX_TRIES)


def handcalc_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    plan = planned(session) if session is not None and session.fingerprint else None
    if plan is None:
        return None
    state, remaining = session.progress().get("handcalc", {}), handcalc_remaining(session)
    answers = handcalc.answers(plan) if remaining == 0 else {}
    asked = handcalc.asked_case(plan)
    return {
        "gravity": plan.gravity, "j4_mm": _list(plan.j4_mm(), 2), "centre": list(plan.centre),
        "given": [{"title": case.title, "loads": _loads(case.loads, plan.gravity)} for case in (asked, plan.case("s2"))],
        "items": [{**item.__dict__, "names": list(item.names), "size": item.size,
                   **exercises.shown(state.get(item.key, {}), handcalc.MAX_TRIES),
                   "answer": _list(answers[item.key], 4) if answers else None} for item in handcalc.items(plan)],
        "remaining": remaining, "unlocked": remaining == 0,
    }


def submit_handcalc(session: Session, values: Mapping[str, object]) -> None:
    fingerprint, plan = session.fingerprint, _need_plan(session)
    state = session.progress(fingerprint).setdefault("handcalc", {})
    accepted = exercises.accepted({item.key: item.size for item in handcalc.items(plan)}, state, values, handcalc.MAX_TRIES)
    judgements = handcalc.judge(plan, accepted)
    for judgement in judgements:
        exercises.record(state, judgement.key, accepted[judgement.key], judgement.passed, judgement.as_dict())
    session.update_progress(fingerprint=fingerprint, handcalc=state)
    session.event("handcalc", items={j.key: {"values": accepted[j.key], "passed": j.passed, "value": j.value} for j in judgements})
    if handcalc_remaining(session, fingerprint) == 0:
        session.complete_step("handcalc", fingerprint)


# --- step 4: theory --------------------------------------------------------------------------------

def run_theory(session: Session) -> None:
    plan, fingerprint = _need_plan(session), session.fingerprint
    cases = []
    for case in plan.cases():
        wrench = theory.resultant(case.loads, plan.level)
        cases.append({"key": case.key, "title": case.title, "loads": _loads(case.loads, plan.gravity),
                      "wrench": _list(wrench), "point": _point(theory.action_point(wrench))})
    several = plan.case("s2").loads
    centres = [{"key": centre["key"], "name": CENTRE_NAMES[centre["key"]], "point_mm": _list(centre["point_mm"], 2),
                "wrench": _list(theory.resultant(several, plan.level, centre["point_mm"]))} for centre in plan.centres()]
    result = {"cases": cases, "centres": centres}
    write_json(session.condition_dir(fingerprint) / "theory" / THEORY_JSON, result)
    session.update_progress(fingerprint=fingerprint, theory=result)
    session.event("theory")
    session.complete_step("theory", fingerprint)


def theory_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    return session.progress().get("theory") if session is not None and session.fingerprint else None


# --- step 5: simulation ----------------------------------------------------------------------------

def simulation_dir(session: Session, fingerprint: Optional[str] = None) -> Path:
    return session.condition_dir(fingerprint) / "simulation"


def run_simulation(session: Session, fingerprint: str, progress: Callable[[Dict[str, object]], None],
                   plate: Optional[Calibration] = None) -> None:
    """Chrono solve of the load cases of ``fingerprint`` (subprocess); raises when there is no result."""
    plan = planned(session, fingerprint)
    directory = simulation_dir(session, fingerprint)
    out = directory / RESULT_JSON
    out.unlink(missing_ok=True)         # nothing later may take an earlier solve for this one
    started = time.monotonic()
    progress({"task": "simulation", "fraction": None, "message": "仿真计算中…"})
    write_json(directory / PLAN_JSON, {
        "gravity": list(plan.level),
        "plate": DESIGN_PLATE if plate is None else {"mass_kg": plate.fit.mass_kg, "centroid_mm": list(plate.fit.centroid_mm)},
        "cases": [{"key": case.key, "loads": [load.__dict__ for load in case.loads]} for case in plan.cases()]})
    command = [sys.executable, str(CHRONO_SOLVER), "--plan", str(directory / PLAN_JSON), "--out", str(out)]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=CHRONO_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"计算超过 {CHRONO_TIMEOUT_S:g} s 没有结束")
    if completed.returncode != 0 or not out.is_file():
        tail = (completed.stderr or completed.stdout).strip().splitlines()
        raise RuntimeError(tail[-1] if tail else f"退出码 {completed.returncode}")
    solved = json.loads(out.read_text(encoding="utf-8"))["cases"]
    cases = {case.key: {"wrench": _list(solved[case.key]["load"]),
                        "judgement": compare.judge_simulation(theory.resultant(case.loads, plan.level), solved[case.key]["load"])}
             for case in plan.cases()}
    passed = all(case["judgement"]["passed"] for case in cases.values())
    session.update_progress(fingerprint=fingerprint, simulation={
        "state": "done", "engine": "Chrono 8", "progress": 1.0, "elapsed_s": time.monotonic() - started,
        "message": "仿真完成", "cases": cases, "passed": passed})
    session.event("simulation", engine="Chrono 8", passed=passed)
    session.complete_step("simulation", fingerprint)
    progress({"task": "simulation", "fraction": 1.0, "message": "仿真完成"})


def simulation_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    return session.progress().get("simulation") if session is not None and session.fingerprint else None


def simulation_series(session: Session) -> Dict[str, object]:
    """Reading of the simulated sensor in every case while the weights swing out."""
    path = simulation_dir(session) / RESULT_JSON
    if (simulation_payload(session) or {}).get("state") != "done" or not path.is_file():
        raise ValueError("还没有仿真结果")
    solved = json.loads(path.read_text(encoding="utf-8"))["cases"]
    return {"cases": {key: {"time_s": _list(case["series"]["time_s"], 4),
                            "load": [_list(column, 5) for column in np.array(case["series"]["load"]).T]}
                      for key, case in solved.items()}}


# --- readings: what hangs where --------------------------------------------------------------------

def _hang(loads: Sequence[Tuple[int, Tuple[int, int]]], weights_g: Sequence[int]) -> str:
    """What to do before a reading, in one line."""
    if not loads:
        return "取下全部砝码"
    parts = []
    for grams, (x, y) in loads:
        pieces = sensor.stack(grams, weights_g) or (grams,)
        parts.append(f"孔 ({x}, {y}) 挂 {' + '.join(map(str, pieces))} g".replace("-", "−"))
    return "，".join(parts)


def _record(reading: Reading, calibration: Calibration) -> Dict[str, object]:
    return {**reading.as_dict(), "wrench": _list(calibration.wrench(reading.raw)), "origin": calibration.origin}


def _refuse_nothing_hung(wrench: Sequence[float], unloaded: Sequence[float]) -> None:
    if abs(wrench[2] - unloaded[2]) < NOTHING_HANGS_N:
        raise ValueError("读数与空载时相同，请检查砝码有没有挂上")


def _suspicious(load: Sequence[float], wanted: Sequence[float]) -> str:
    """A hint when the reading does not fit what should hang there; students' errors, not the sensor's."""
    if wanted[2] and abs(load[2] - wanted[2]) > max(WRONG_LOAD_N, WRONG_LOAD_RELATIVE * wanted[2]):
        return "力与应挂的砝码不符，请检查砝码后重测"
    found, expected = theory.action_point(load), theory.action_point(wanted)
    if wanted[2] >= 4.0 and found and float(np.hypot(found[0] - expected[0], found[1] - expected[1])) > WRONG_POINT_MM:
        return "作用点与应挂的孔不符，请检查挂孔后重测"
    return ""


def _after(steps: Sequence[str], key: str, last: str) -> List[str]:
    """The readings that were compared with the unloaded reading ``key``: those after it up to ``last``."""
    return list(steps[steps.index(key) + 1:steps.index(last) + 1])


# --- step 6: calibration by the students -----------------------------------------------------------

CALIBRATION_KEYS = ("zero", *sensor.STEPS)
GROUP_TITLES = {"zero": "清零", "check": "自检", "force": "力的标定", "moment": "力矩的标定"}
_LAST_CHECK = f"check_{sensor.CHECK_TIMES}"
_LAST_MOMENT = f"moment_{len(sensor.MOMENT_HOLES)}"
# An unloaded reading and the last of those taken against it.
_BASE = {"zero": _LAST_CHECK, sensor.FORCE_FIRST: _LAST_MOMENT, sensor.FORCE_LAST: _LAST_MOMENT}


def _no_calibration() -> Dict[str, object]:
    return {"readings": {}, "answers": {}, "zero_rows": None}


def _calibration(session: Session) -> Dict[str, object]:
    return session.data.setdefault("calibration", _no_calibration())


def _calibration_wrenches(session: Session) -> Dict[str, Sequence[float]]:
    return {key: item["wrench"] for key, item in _calibration(session)["readings"].items()}


def _constants(session: Session, station: Station) -> Tuple[float, float]:
    """Mass of a hook in g and g, as they were when the calibration began."""
    stored = _calibration(session)
    return (float(stored.get("hook_g", station.get("statics.hook_mass_g"))),
            float(stored.get("gravity", station.get("statics.g_m_s2"))))


def _zero_ok(session: Session) -> bool:
    stored = _calibration(session)
    return "zero" in stored["readings"] and all(row["passed"] for row in stored["zero_rows"] or [{"passed": False}])


def renewed(session: Session, calibration: Optional[Calibration]) -> bool:
    """The teacher has calibrated again since these readings: they do not go with new ones."""
    stored = _calibration(session)
    return calibration is not None and bool(stored["readings"]) and stored.get("teacher") != calibration.origin


def renew(session: Session, calibration: Optional[Calibration]) -> bool:
    """Drop what was begun with an earlier calibration of the teacher; True when anything went.

    A measurement that is complete stays, and the students' calibration with it: they belong together.
    """
    if calibration is None:
        return False
    dropped = []
    for fingerprint, progress in list(session.data["progress"].items()):
        readings = (progress.get("measure") or {}).get("readings") or {}
        if any(item["origin"] != calibration.origin for item in readings.values()) and not measured(session, fingerprint):
            session.update_progress(fingerprint=fingerprint, measure=None)
            dropped += readings
    if renewed(session, calibration) and not (session.fingerprint and measured(session)):
        dropped += _calibration(session)["readings"]
        session.data["calibration"] = _no_calibration()
    if dropped:
        session.event("readings_dropped", why="calibrated again", calibration=calibration.origin, readings=dropped)
    return bool(dropped)


def sensor_checked(session: Session, station: Station, calibration: Optional[Calibration]) -> bool:
    """Zero and self check passed with the calibration in use: the sensor may be used for the measurement."""
    if not _zero_ok(session) or renewed(session, calibration):
        return False
    check = sensor.evaluate_check(_calibration_wrenches(session), *_constants(session, station))
    return check is not None and check.passed


def _group_open(session: Session, station: Station, calibration: Optional[Calibration], group: str) -> str:
    """Why the readings of a group may not be taken yet; empty when they may."""
    if group != "zero" and renewed(session, calibration):
        return RENEWED
    if group == "check" and not _zero_ok(session):
        return "请先清零"
    if group in ("force", "moment") and not sensor_checked(session, station, calibration):
        return "请先完成自检"
    if group == "moment" and not sensor.complete(_calibration_wrenches(session), "force"):
        return "请先完成力的标定"
    return ""


def _group_of(key: str) -> str:
    return "zero" if key == "zero" else sensor.STEPS[key].group


def calibration_ready(session: Session, station: Station, calibration: Optional[Calibration], key: str) -> None:
    """ValueError when the reading ``key`` may not be taken now."""
    if key not in CALIBRATION_KEYS:
        raise ValueError(f"没有标定读数 {key}")
    closed = _group_open(session, station, calibration, _group_of(key))
    readings = _calibration(session)["readings"]
    if not closed and key != "zero" and sensor.ZERO_OF[_group_of(key)] not in readings and key != sensor.FORCE_FIRST:
        closed = "请先取下全部砝码读一次数"
    if closed:
        raise ValueError(closed)


def add_calibration(session: Session, station: Station, key: str, reading: Reading, calibration: Calibration) -> None:
    calibration_ready(session, station, calibration, key)
    stored, taken = _calibration(session), _record(reading, calibration)
    readings = stored["readings"]
    if key == "zero":
        if renewed(session, calibration):
            readings.clear()
        stored.update(hook_g=float(station.get("statics.hook_mass_g")), gravity=float(station.get("statics.g_m_s2")),
                      teacher=calibration.origin,
                      zero_rows=sensor.judge_zero(calibration.fit.zero_change(reading.q_deg, taken["wrench"],
                                                                             float(station.get("statics.g_m_s2")))))
    elif sensor.STEPS[key].grams == 0:
        _refuse_forgotten(session, taken)
    else:
        _refuse_nothing_hung(taken["wrench"], readings[sensor.ZERO_OF[_group_of(key)]]["wrench"])
    if key in _BASE:
        for later in _after(CALIBRATION_KEYS, key, _BASE[key]):
            readings.pop(later, None)
    readings[key] = taken
    stored["answers"] = {}
    session.drop_exports()
    session.event("calibration_reading", step=key, wrench=taken["wrench"])


def clear_calibration(session: Session, group: str) -> None:
    """Take a group again, the self check with its zero; what was measured after it stays when it does not rest on it."""
    if group not in sensor.GROUPS:
        raise ValueError(f"没有标定项目 {group}")
    stored = _calibration(session)
    groups = {"check": ("zero", "check"), "force": ("force", "moment"), "moment": ("moment",)}[group]
    for key in [key for key in stored["readings"] if _group_of(key) in groups]:
        del stored["readings"][key]
    stored["answers"] = {}
    session.drop_exports()
    session.event("calibration_cleared", group=group)


def calibration_remaining(session: Session) -> int:
    return exercises.remaining([question.key for question in sensor.QUESTIONS], _calibration(session)["answers"], sensor.MAX_TRIES)


def _all_measured(session: Session) -> bool:
    wrenches = _calibration_wrenches(session)
    return all(sensor.complete(wrenches, group) for group in sensor.GROUPS)


def calibration_done(session: Session) -> bool:
    return _all_measured(session) and calibration_remaining(session) == 0


def submit_calibration(session: Session, station: Station, values: Mapping[str, object]) -> None:
    if not _all_measured(session):
        raise ValueError("读数还没有测完")
    stored = _calibration(session)
    accepted = exercises.accepted({question.key: 1 for question in sensor.QUESTIONS}, stored["answers"], values, sensor.MAX_TRIES)
    judged = sensor.judge(_calibration_wrenches(session), {key: value[0] for key, value in accepted.items()},
                          *_constants(session, station))
    for key, passed in judged.items():
        exercises.record(stored["answers"], key, accepted[key], passed)
    session.drop_exports()
    session.event("calibration_answers", items={key: {"value": accepted[key][0], "passed": judged[key]} for key in judged})
    if calibration_done(session):
        session.complete_step("calibration")


def _series(result: sensor.Series, reveal: bool) -> Dict[str, object]:
    line = result.line
    return {"load": _list(result.load, 4), "reading": _list(result.reading, 4),
            "line": {"slope": line.slope, "intercept": line.intercept, "residuals": _list(line.residuals, 5)} if reveal else None}


def calibration_payload(session: Session, station: Station, calibration: Optional[Calibration]) -> Dict[str, object]:
    stored, wrenches = _calibration(session), _calibration_wrenches(session)
    times = {key: item["time"] for key, item in stored["readings"].items()}
    constants = _constants(session, station)
    hook_g, gravity = constants
    weights = station.weights_g
    steps = [{"key": "zero", "group": "zero", "hang": _hang([], weights), "loads": [], "load": None, "hint": "",
              "done": "zero" in wrenches, "time": times.get("zero")}]
    for step in sensor.steps():
        change = sensor.change(wrenches, step.key)
        wanted = theory.resultant([step.load(hook_g)], (0.0, 0.0, gravity))
        steps.append({"key": step.key, "group": step.group, "hang": _hang([(step.grams, step.hole)] if step.grams else [], weights),
                      "loads": _loads([step.load(hook_g)], gravity) if step.grams else [], "done": step.key in wrenches,
                      "time": times.get(step.key),
                      "wanted": _list(wanted, 4), "load": None if change is None else _list(change, 4),
                      "hint": "" if change is None else _suspicious(change, wanted)})
    remaining = calibration_remaining(session)
    reveal = _all_measured(session) and remaining == 0
    check, force = sensor.evaluate_check(wrenches, *constants), sensor.evaluate_force(wrenches, *constants)
    moment = sensor.evaluate_moment(wrenches, *constants) if force else None
    answers = sensor.results(wrenches, *constants) if reveal else {}
    drift = {name: sensor.judge_drift(wrenches[first], wrenches[last])
             for name, first, last in (("check", "zero", sensor.FORCE_FIRST), ("force", sensor.FORCE_FIRST, sensor.FORCE_LAST))
             if first in wrenches and last in wrenches}
    if "check" in drift and times[sensor.FORCE_FIRST] < times.get(_LAST_CHECK, ""):
        del drift["check"]          # the self check was done again: that reading is from before it
    return {
        "steps": steps, "next": next((step["key"] for step in steps if not step["done"]), None),
        "titles": GROUP_TITLES, "closed": {group: _group_open(session, station, calibration, group) for group in ("zero", *sensor.GROUPS)},
        "renewed": renewed(session, calibration),
        "zero": None if "zero" not in wrenches else {"rows": stored["zero_rows"], "passed": _zero_ok(session)},
        "check": None if check is None else {"rows": list(check.rows), "point_mm": _point(check.point_mm),
                                             "point_error_mm": check.point_error_mm, "point_limit_mm": sensor.CHECK_POINT_MM,
                                             "wanted_mm": list(sensor.CHECK_HOLE), "passed": check.passed},
        "force": None if force is None else _series(force.series, reveal),
        "moment": None if moment is None else {"mx": _series(moment.mx, reveal), "my": _series(moment.my, reveal)},
        "drift": drift, "measured": _all_measured(session),
        "questions": [{"key": item.key, "label": item.label, "symbol": item.symbol, "unit": item.unit,
                       **exercises.shown(stored["answers"].get(item.key, {}), sensor.MAX_TRIES),
                       "answer": None if not reveal else round(float(answers[item.key]), 4)} for item in sensor.QUESTIONS],
        "remaining": remaining, "findings": sensor.findings(wrenches, *constants) if reveal else None,
        "checked": sensor_checked(session, station, calibration), "done": reveal, "problem": _weights_problem(station),
    }


def _weights_problem(station: Station) -> str:
    missing = sensor.missing_weights(station.weights_g)
    return "" if not missing else "这套砝码配不出标定要用的 " + "、".join(f"{grams} g" for grams in missing) + "，请告诉老师"


# --- step 7: measurement ---------------------------------------------------------------------------

def measure_steps(plan: presets.Plan) -> List[Dict[str, object]]:
    """Unloaded, the cases of S1, unloaded (end of S1 and start of S2), S2, unloaded."""
    def zero(index: int, title: str) -> Dict[str, object]:
        return {"key": f"zero_{index}", "title": title, "loads": (), "grams": []}

    *singles, several = plan.cases()
    return [zero(1, "清零"),
            *({"key": case.key, "title": case.title, "loads": case.loads, "grams": [(plan.single_g, hole)]}
              for case, hole in zip(singles, plan.single_holes)),
            zero(2, "清零"),
            {"key": several.key, "title": several.title, "loads": several.loads, "grams": list(plan.several)},
            zero(3, "复查零点")]


def _base_of(key: str) -> str:
    """The unloaded reading a case is taken against."""
    return "zero_2" if key == "s2" else "zero_1"


def _done(key: str, readings: Mapping[str, object]) -> bool:
    """``zero_2`` ends S1 and begins S2; after S1 was measured again only its end is taken again, as ``end_1``."""
    return key in readings and (key != "zero_2" or "end_1" in readings)


def _measure(session: Session, fingerprint: Optional[str] = None) -> Dict[str, object]:
    return session.progress(fingerprint).get("measure") or {"readings": {}, "scale": [1.0, 1.0, 1.0]}


def measured_load(session: Session, key: str) -> Optional[np.ndarray]:
    """What hung on the plate by the readings, None before they are there."""
    stored = _measure(session)
    readings, base = stored["readings"], _base_of(key)
    if key not in readings or base not in readings:
        return None
    force, mx, my = stored["scale"]
    change = np.array(readings[key]["wrench"]) - np.array(readings[base]["wrench"])
    return change / np.array([force, force, force, mx, my, (mx + my) / 2])


def measured(session: Session, fingerprint: Optional[str] = None) -> bool:
    plan = planned(session, fingerprint)
    return plan is not None and all(_done(step["key"], _measure(session, fingerprint)["readings"]) for step in measure_steps(plan))


def _of(readings: Mapping[str, Dict[str, object]], calibration: Calibration) -> Dict[str, Dict[str, object]]:
    """The readings that go with new ones."""
    return {key: item for key, item in readings.items() if item["origin"] == calibration.origin}


def measure_ready(session: Session, station: Station, calibration: Calibration, key: str) -> None:
    plan = _need_plan(session)
    if key not in {step["key"] for step in measure_steps(plan)}:
        raise ValueError(f"没有工况 {key}")
    if not sensor_checked(session, station, calibration):
        raise ValueError(RENEWED if renewed(session, calibration) else "请先完成传感器的清零和自检")
    if not key.startswith("zero") and _base_of(key) not in _of(_measure(session)["readings"], calibration):
        raise ValueError("请先清零")


def add_measurement(session: Session, station: Station, key: str, reading: Reading, calibration: Calibration) -> None:
    measure_ready(session, station, calibration, key)
    fingerprint, taken = session.fingerprint, _record(reading, calibration)
    readings = _of(_measure(session)["readings"], calibration)
    if key.startswith("zero"):
        _refuse_forgotten(session, taken)
    else:
        _refuse_nothing_hung(taken["wrench"], readings[_base_of(key)]["wrench"])
    if key == "zero_2" and "end_1" not in readings:
        readings["end_1"] = taken
        if "s2" in readings:            # taken against its own unloaded reading, which stays
            key = "end_1"
    else:                               # what was taken against this one, or closed the series before it, goes
        singles = [item for item in readings if item.startswith("s1_")]
        later = {"zero_1": [*singles, "end_1"], "zero_2": ["s2", "zero_3"], "s2": ["zero_3"], "zero_3": []}
        for old in later.get(key, ["end_1"]):
            readings.pop(old, None)
    readings[key] = taken
    session.update_progress(fingerprint=fingerprint, report=None, measure={
        "readings": readings, "scale": list(calibration.scale), "calibration": calibration.name, "changed_at": taken["time"]})
    session.event("measurement", step=key, wrench=taken["wrench"])
    if measured(session, fingerprint):
        session.complete_step("real", fingerprint)


def _drift(readings: Mapping[str, Mapping[str, object]]) -> List[Dict[str, object]]:
    return [{"series": name, **sensor.judge_drift(readings[first]["wrench"], readings[last]["wrench"])}
            for name, first, last in (("S1", "zero_1", "end_1"), ("S2", "zero_2", "zero_3"))
            if first in readings and last in readings]


def measure_payload(session: Session, station: Station) -> Optional[Dict[str, object]]:
    plan = planned(session) if session.fingerprint else None
    if plan is None:
        return None
    readings, steps = _measure(session)["readings"], []
    times = {key: item["time"] for key, item in readings.items()}
    if "end_1" in times:
        times["zero_2"] = max(times["end_1"], times.get("zero_2", ""))
    for step in measure_steps(plan):
        load = measured_load(session, step["key"]) if step["loads"] else None
        wanted = theory.resultant(step["loads"], plan.level)
        steps.append({"key": step["key"], "title": step["title"], "hang": _hang(step["grams"], station.weights_g),
                      "loads": _loads(step["loads"], plan.gravity), "done": _done(step["key"], readings),
                      "time": times.get(step["key"]),
                      "load": None if load is None else _list(load, 4),
                      "point": None if load is None else _point(theory.action_point(load)),
                      "hint": "" if load is None else _suspicious(load, wanted)})
    return {"steps": steps, "next": next((step["key"] for step in steps if not step["done"]), None),
            "drift": _drift(readings), "drift_limits": [sensor.DRIFT_FORCE_N, sensor.DRIFT_MOMENT_NM],
            "complete": measured(session)}


# --- what hangs on the plate now -------------------------------------------------------------------

def last_zero(session: Session, origin: str) -> Optional[Dict[str, object]]:
    """The latest unloaded reading of the session with the teacher's calibration ``origin``."""
    every = [item for key, item in list(_calibration(session)["readings"].items())
             if key == "zero" or sensor.STEPS[key].grams == 0]
    for progress in list(session.data["progress"].values()):
        every += [item for key, item in list((progress.get("measure") or {"readings": {}})["readings"].items())
                  if key.startswith(("zero", "end"))]
    return max((item for item in every if item["origin"] == origin), key=lambda item: item["time"], default=None)


def _refuse_forgotten(session: Session, taken: Mapping[str, object]) -> None:
    zero = last_zero(session, taken["origin"])
    if zero is not None:
        moved = float(np.abs(np.asarray(taken["wrench"][:3]) - np.asarray(zero["wrench"][:3])).max())
        if moved > FORGOTTEN_N:
            raise ValueError(f"空载读数比上一次变了 {moved:.1f} N，请检查砝码是否已全部取下；确实取下了就回到「传感器标定」重新清零")


def load_now(session: Session, calibration: Calibration, live: Mapping[str, np.ndarray], gravity: float) -> Optional[np.ndarray]:
    """The load on the plate from the live raw channel, in any pose; None before the first unloaded reading."""
    zero = last_zero(session, calibration.origin)
    return None if zero is None else calibration.load(live, zero, gravity)


# --- step 8: comparison ----------------------------------------------------------------------------

def compare_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or not session.fingerprint or not measured(session):
        return None
    plan, simulated = planned(session), (simulation_payload(session) or {}).get("cases") or {}
    cases = [compare.compare_case(plan, case.key, (simulated.get(case.key) or {}).get("wrench"), measured_load(session, case.key))
             for case in plan.cases()]
    for case in cases:
        case["point"] = {**case["point"], "theory": _point(case["point"]["theory"]), "measured": _point(case["point"]["measured"])}
    centres = compare.compare_centres(plan, measured_load(session, "s2"))
    return {"cases": cases,
            "centres": [{**centre, "name": CENTRE_NAMES[centre["key"]], "point_mm": _list(centre["point_mm"], 2)} for centre in centres],
            "drift": _drift(_measure(session)["readings"]), "corrected": _measure(session)["scale"] != [1.0, 1.0, 1.0],
            "passed": all(item["passed"] for item in (*cases, *centres))}


# --- for the teacher -------------------------------------------------------------------------------

def student_results(sessions_root: Path, station: Station, limit: int = 20) -> List[Dict[str, object]]:
    """The latest finished calibrations of students, newest first."""
    found = []
    for path in sorted(Path(sessions_root).glob("*/*_e1*/session.json"), reverse=True):
        try:
            session = Session.load(path.parent)
            if session.experiment != "e1" or session.demo != config.demo() or not calibration_done(session):
                continue
            wrenches, constants = _calibration_wrenches(session), _constants(session, station)
            values = sensor.results(wrenches, *constants)
            found.append({"session": session.id, "students": list(session.data["students"]),
                          "date": str(session.data["started_at"])[:16].replace("T", " "),
                          "teacher": _calibration(session).get("teacher"),
                          "scale": {"force": values["force_scale"], "mx": values["mx_scale"], "my": values["my_scale"]},
                          "findings": sensor.findings(wrenches, *constants)})
        except (ValueError, KeyError, TypeError):       # a file of another version is no reason to show none
            continue
        if len(found) >= limit:
            break
    return found
