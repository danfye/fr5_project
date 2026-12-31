"""Experiment 2 (kinematics): what each step of the experiment does, in terms of fr5lab calls.

The API calls these functions from worker threads; results are stored in the session's
per-condition progress (``records.Session.progress``) and in the condition folder, so a
reloaded page or a later report sees the same numbers. Also produces the 3D scene data
(STL placement, joint axes, poses along a trajectory) for the frontend.
"""
from __future__ import annotations

import importlib
import json
import logging
import re
import subprocess
import sys
import time
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from fr5desk import config, exercises, words
from fr5desk.records import Session
from fr5lab import frames, tolerance
from fr5lab.data import KinematicsTable, read_kinematics_csv
from fr5lab.experiments.kinematics import handcalc, presets
from fr5lab.experiments.kinematics.compare import FILTERED_KINEMATICS_CSV
from fr5lab.experiments.kinematics.tables import TABLES_MARKDOWN, build_tables, write_kinematics_tables
from fr5lab.experiments.kinematics.theory import THEORY_CSV, joint_center_table, write_theory_outputs
from fr5lab.model import J6_TO_FLANGE_MM, JOINT_NAMES, ZERO_AXES, ZERO_CENTERS_MM, forward_kinematics
from fr5lab.plotting import kinematics as three_way_plots
from fr5lab.trajectory import JointTrajectory, save_angles, save_rates

log = logging.getLogger(__name__)

if str(config.SIM_DIR) not in sys.path:
    sys.path.insert(0, str(config.SIM_DIR))
sim_kinematics = importlib.import_module("kinematics")      # src/sim/kinematics.py (CAD poses)
sim_collision = importlib.import_module("collision")

CHRONO_SOLVER = config.SIM_DIR / "chrono_solve.py"
CHRONO_CSV = "chrono_joint_centers.csv"
CHRONO_SUMMARY_PREFIX = "Chrono 求解"
CHRONO_TIMEOUT_S = 600.0
RATES_FILE = "trajectory_rates.csv"
MEASURED_CSV = "actual_joint_centers_and_velocities.csv"
COLLISION_CLEARANCE_M = 0.0015      # parts closer than this count as touching
COLLISION_STRIDE = 5                # screen every 5th sample (40 ms)
# child5 and child7 are joined through child6; only J5 moves one against the other, and its limits keep them
# apart. Like the neighbours the checker leaves out itself, their boxes meet although the parts do not.
WRIST_PAIR = {"child5", "child7"}
MAX_POINTS = 400
POSE_STRIDE = 4
POINT = "J4"
_MINUS = re.compile(r"(?<![\w.])-(?=\d)")    # hyphen before a number -> U+2212 for display
BLANK = {"", "—", "-"}               # empty cells of the guide tables
MESH_COLORS = {"base": "#7d8794", "child7": "#9aa3ad"}
MESH_COLOR = "#c9ced5"

# Shown on step 1. $…$ is an inline LaTeX formula, a paragraph in $$…$$ a formula on its own line.
# Symbols and terms are those of the textbook (docs/experiments/教材符号对照.md); k_i is the unit vector
# of joint axis i.
INTRO = [
    "机械臂上的给定点 J4 是第 4 关节的中心。J1、J2、J3 转动时 J4 随之运动，它的速度和加速度可以用基点法求出。",
    r"第 $i$ 个关节绕转轴转动的角速度为 $\vec\omega_i=\dot q_i\vec k_i$，$\vec k_i$ 是沿转轴的单位矢量。以关节中心 $J_i$ 为基点，J4 由此获得速度",
    r"$$\vec v_i=\vec\omega_i\times\vec\rho_i,\qquad \vec\rho_i=\vec r_{J_4}-\vec r_{J_i}$$",
    "J4 的速度等于各关节产生的速度的矢量和。只有一个关节转动时，加速度等于切向加速度与向心加速度之和：",
    r"$$\vec a=\vec\alpha\times\vec\rho+\vec\omega\times(\vec\omega\times\vec\rho)$$",
    r"$\vec\alpha$ 是角加速度。几个关节同时转动时，还要加上各关节相互影响产生的加速度，例如科氏加速度。",
]
QUIZ = [
    {"key": "q1", "text": r"小臂连体基相对基坐标系的方向余弦阵为 $\boldsymbol A$，从 J3 指向 J4 的矢量在小臂连体基中的坐标阵为 $\boldsymbol\rho'$。"
                          r"在基坐标系中，J4 的坐标阵是",
     "options": [{"key": "a", "text": r"$\boldsymbol r_{J_3}+\boldsymbol\rho'$"},
                 {"key": "b", "text": r"$\boldsymbol r_{J_3}+\boldsymbol A\boldsymbol\rho'$"},
                 {"key": "c", "text": r"$\boldsymbol A(\boldsymbol r_{J_3}+\boldsymbol\rho')$"}], "answer": "b"},
    {"key": "q2", "text": r"关节 $i$ 以角速度 $\dot q_i\vec k_i$ 转动，$\vec\rho_i$ 从 $J_i$ 指向 J4。J4 因此获得的速度是",
     "options": [{"key": "a", "text": r"$\dot q_i\,\vec k_i\times\vec\rho_i$"},
                 {"key": "b", "text": r"$\dot q_i\,\vec\rho_i\times\vec k_i$"},
                 {"key": "c", "text": r"$\dot q_i\,\rho_i\,\vec k_i$"}], "answer": "a"},
    {"key": "q3", "text": "计算小臂上 J4 的速度时，把基点由 J3 换成小臂上的另一点，则",
     "options": [{"key": "a", "text": "小臂的角速度和基点的速度都不变"}, {"key": "b", "text": "小臂的角速度改变，基点的速度不变"},
                 {"key": "c", "text": "小臂的角速度不变，基点的速度一般要改变"}], "answer": "c"},
    {"key": "q4", "text": r"J1 不动，J2、J3 同时转动，两轴平行，$\vec k_2=\vec k_3$。小臂的角速度是",
     "options": [{"key": "a", "text": r"$\dot q_3\vec k_3$"}, {"key": "b", "text": r"$(\dot q_2+\dot q_3)\vec k_3$"},
                 {"key": "c", "text": r"$(\dot q_3-\dot q_2)\vec k_3$"}], "answer": "b"},
    {"key": "q5", "text": "只有 J1 匀速转动时，J4 的加速度",
     "options": [{"key": "a", "text": "为零"}, {"key": "b", "text": "只有切向加速度"},
                 {"key": "c", "text": "只有向心加速度，指向转轴"}], "answer": "c"},
    {"key": "q6", "text": "只有 J1 转动，角速度增大到原来的 2 倍，J4 的向心加速度增大到原来的",
     "options": [{"key": "a", "text": "2 倍"}, {"key": "b", "text": "4 倍"}, {"key": "c", "text": "8 倍"}], "answer": "b"},
    {"key": "q7", "text": r"J1、J2、J3 同时转动，取随 J1 转动的动基，J1 的角速度为 $\vec\omega_1$，J4 的相对速度为 $\vec v^{\,\mathrm r}$。J4 的科氏加速度是",
     "options": [{"key": "a", "text": r"$2\vec\omega_1\times\vec v^{\,\mathrm r}$"},
                 {"key": "b", "text": r"$\vec\omega_1\times\vec v^{\,\mathrm r}$"},
                 {"key": "c", "text": r"$2\vec v^{\,\mathrm r}\times\vec\omega_1$"}], "answer": "a"},
    {"key": "q8", "text": r"转动铰 J2 连接转台 $\alpha$ 和大臂 $\beta$，限制 5 个自由度，只留下绕轴的转动。用 $\boldsymbol r$、$\boldsymbol k$、$\boldsymbol A$ "
                          r"表示由两个刚体分别算出的 J2 中心坐标、转轴方向和方向余弦阵，约束方程是",
     "options": [{"key": "a", "text": r"$\boldsymbol r_\alpha-\boldsymbol r_\beta=\boldsymbol 0$（3 个方程）"},
                 {"key": "b", "text": r"$\boldsymbol r_\alpha-\boldsymbol r_\beta=\boldsymbol 0$（3 个方程）和 "
                                      r"$\boldsymbol A_\alpha-\boldsymbol A_\beta=\boldsymbol 0$（3 个独立方程）"},
                 {"key": "c", "text": r"$\boldsymbol r_\alpha-\boldsymbol r_\beta=\boldsymbol 0$（3 个方程）和 "
                                      r"$\boldsymbol k_\alpha-\boldsymbol k_\beta=\boldsymbol 0$（2 个独立方程）"}],
     "answer": "c"},
    {"key": "q9", "text": "实测的加速度由关节角对时间求导得到。求导之前先对数据作局部拟合，是因为",
     "options": [{"key": "a", "text": "拟合后加速度的最大值更大"}, {"key": "b", "text": "直接求导会放大测量噪声"},
                 {"key": "c", "text": "关节角的单位需要换算"}], "answer": "b"},
    {"key": "q10", "text": "测量曲线比理论曲线晚一小段时间，计算误差之前应当",
     "options": [{"key": "a", "text": "先按滞后时间把两条曲线对齐"}, {"key": "b", "text": "把测量曲线放大到与理论曲线峰值相同"},
                 {"key": "c", "text": "不作处理，直接相减"}], "answer": "a"},
]


# --- small helpers -----------------------------------------------------------------------------

def _stride(count: int, limit: int = MAX_POINTS) -> np.ndarray:
    return np.unique(np.linspace(0, count - 1, min(count, limit)).round().astype(int))


def _list(values: np.ndarray, digits: int = 6) -> list:
    """JSON-safe nested list: NaN becomes None, floats rounded."""
    array = np.round(np.asarray(values, dtype=float), digits)
    return [None if not np.isfinite(v) else float(v) for v in array] if array.ndim == 1 else \
        [_list(row, digits) for row in array]


def _matrix(transform: np.ndarray) -> list:
    """4x4 transform as the column-major list three.js Matrix4.fromArray expects."""
    return [round(float(v), 9) for v in np.asarray(transform).T.reshape(-1)]


@lru_cache(maxsize=1)
def _geometry() -> Dict[str, object]:
    return json.loads((config.STL_DIR / "geometry.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def collision_checker():
    checker = sim_collision.CollisionChecker(_geometry(), COLLISION_CLEARANCE_M)
    wrist = [pair for pair in checker.pairs if {checker.items[index]["name"] for index in pair} == WRIST_PAIR]
    checker.pairs = [pair for pair in checker.pairs if pair not in wrist]
    checker.ignored.extend(wrist)
    return checker


def pose_matrices(q_deg: Sequence[float]) -> List[list]:
    """child1..child7 transforms (CAD, metres) at one set of joint angles."""
    return [_matrix(item) for item in sim_kinematics.poses(list(q_deg))]


def j4_cad(q_rows: np.ndarray) -> list:
    points = np.array([forward_kinematics(row).point(POINT) for row in q_rows])
    return _list(frames.base_point_to_cad(points), 5)


def scene() -> Dict[str, object]:
    """Mesh list, fixed base placement, zero pose, frames and joint axes for the 3D view."""
    base = np.eye(4)
    base[:3, :3] = sim_kinematics.rotation_matrix(sim_kinematics.BASE_QUAT)
    names = ["base"] + [item["name"] for item in _geometry()["children"]]
    origin = frames.base_point_to_cad(np.zeros(3))
    axes = [frames.base_vector_to_cad(np.eye(3)[i]) for i in range(3)]
    flange = ZERO_CENTERS_MM[5] + J6_TO_FLANGE_MM * ZERO_AXES[5]
    return {
        "meshes": [{"name": name, "url": f"/assets/stl/{name}.stl", "scale": 0.001,
                    "color": MESH_COLORS.get(name, MESH_COLOR)} for name in names],
        "base_matrix": _matrix(base),
        "zero_pose": pose_matrices([0.0] * 6),
        "frames": {"base": {"origin": _list(origin), "axes": [_list(axis) for axis in axes]}},
        "joint_axes": [{"joint": name, "origin": _list(frames.base_point_to_cad(ZERO_CENTERS_MM[i]), 6),
                        "direction": _list(frames.base_vector_to_cad(ZERO_AXES[i]), 6)}
                       for i, name in enumerate(JOINT_NAMES)],
        "sensor": {"diameter_m": 0.082, "thickness_m": 0.028,
                   "origin": _list(frames.base_point_to_cad(flange), 6),
                   "direction": _list(frames.base_vector_to_cad(ZERO_AXES[5]), 6)},
        "point": POINT,
    }


def trajectory_series(trajectory: JointTrajectory) -> Dict[str, object]:
    """Joint angles, J4 trace and poses along a trajectory (condition preview and 3D playback)."""
    index = _stride(len(trajectory.time_s))
    pose_index = np.arange(0, len(trajectory.time_s), POSE_STRIDE)
    if pose_index[-1] != len(trajectory.time_s) - 1:
        pose_index = np.append(pose_index, len(trajectory.time_s) - 1)
    return {
        "time_s": _list(trajectory.time_s[index]),
        "q_deg": _list(trajectory.q_deg[index]),
        "j4_cad": j4_cad(trajectory.q_deg[index]),
        "poses": {"time_s": _list(trajectory.time_s[pose_index]),
                  "matrices": [pose_matrices(trajectory.q_deg[i]) for i in pose_index]},
    }


def presets_payload(allow_slow: bool = False) -> Dict[str, object]:
    return {
        "presets": [{"key": item.key, "name": item.name, "summary": item.summary, "start_deg": list(item.start_deg),
                     "delta_deg": list(item.delta_deg), "duration_s": item.duration_s,
                     "start_range_deg": [list(limits) for limits in presets.start_range_deg(item)],
                     "amplitude_range_deg": [list(presets.amplitude_range_deg(joint)) for joint in item.moving_joints],
                     "moving_joints": list(item.moving_joints)} for item in presets.PRESETS.values()],
        "ranges": {"duration_s": list(presets.duration_range_s(allow_slow))},
    }


# --- step 1: prepare ---------------------------------------------------------------------------

def prepare_payload(session: Optional[Session]) -> Dict[str, object]:
    return exercises.quiz_payload(INTRO, QUIZ, session)


def submit_quiz(session: Session, answers: Dict[str, str]) -> None:
    exercises.submit_quiz(QUIZ, session, answers)


# --- step 2: condition -------------------------------------------------------------------------

_PLANNED: Dict[str, presets.Planned] = {}


def collision_screen(trajectory: JointTrajectory) -> Dict[str, object]:
    checker = collision_checker()
    for index in range(0, len(trajectory.q_deg), COLLISION_STRIDE):
        hit = checker.check(list(trajectory.q_deg[index]))
        if hit:
            return {"ok": False, "message": f"运动到 {trajectory.time_s[index]:.2f} s 时机械臂会发生碰撞",
                    "time_s": float(trajectory.time_s[index]), "parts": [str(hit[0]), str(hit[1])]}
    return {"ok": True, "message": "没有碰撞"}


def planned(session: Session, fingerprint: Optional[str] = None) -> Optional[presets.Planned]:
    """The checked condition (default the current one), rebuilt from session.json when not cached."""
    fingerprint = fingerprint or session.fingerprint
    if fingerprint is None:
        return None
    if fingerprint not in _PLANNED:
        stored = session.progress(fingerprint).get("condition")
        if stored is None:
            return None
        item = presets.condition(stored["preset"], stored["amplitudes_deg"], stored["duration_s"], stored["start_deg"])
        _PLANNED[fingerprint] = presets.check(item, bool(stored.get("allow_slow")))
    return _PLANNED[fingerprint]


def set_condition(session: Session, payload: Dict[str, object], allow_slow: bool = False) -> bool:
    """Check the student's condition; returns True when the fingerprint changed (later steps redo)."""
    item = presets.condition(str(payload.get("preset", "A")), payload.get("amplitudes_deg"),
                             payload.get("duration_s"), payload.get("start_deg"))
    stored = _judged_condition(item, item.fingerprint, allow_slow)
    changed = session.set_condition(item.fingerprint, item.canonical())
    session.update_progress(fingerprint=item.fingerprint, condition=stored)
    session.event("condition", fingerprint=item.fingerprint, ok=stored["ok"], preset=item.preset,
                  amplitudes_deg=stored["amplitudes_deg"], duration_s=item.duration_s,
                  failed=[check["name"] for check in stored["checks"] if not check["ok"]])
    if stored["ok"]:
        session.complete_step("condition")
    return changed


def recheck_condition(session: Session, allow_slow: bool) -> None:
    """Judge the current condition again by the limits that hold now."""
    stored = session.progress().get("condition")
    if stored:
        item = presets.condition(stored["preset"], stored["amplitudes_deg"], stored["duration_s"], stored["start_deg"])
        session.update_progress(condition=_judged_condition(item, session.fingerprint, allow_slow))


def _judged_condition(item: presets.Condition, fingerprint: str, allow_slow: bool) -> Dict[str, object]:
    result = presets.check(item, allow_slow)
    collision = collision_screen(result.trajectory) if result.trajectory is not None else None
    ok = result.ok and (collision is None or collision["ok"])
    _PLANNED[fingerprint] = result
    base = presets.PRESETS[item.preset]
    return {
        "preset": item.preset,
        "amplitudes_deg": [abs(item.delta_deg[j]) for j in base.moving_joints],
        "duration_s": item.duration_s,
        "start_deg": list(item.start_deg),
        "end_deg": list(item.end_deg),
        "delta_deg": list(item.delta_deg),
        "allow_slow": allow_slow,
        "ok": ok,
        "checks": [check.__dict__ for check in result.checks],
        "collision": collision,
    }


def reopen(session: Session, allow_slow: bool = False) -> None:
    """Make what an earlier program left in the session true again: a solve that was still running is
    not done, and the condition is checked against the limits that hold now."""
    for fingerprint, progress in session.data["progress"].items():
        simulation = progress.get("simulation") or {}
        if simulation.get("state") == "running" or simulation.get("preview"):   # preview: sessions before 2026-12-25
            session.update_progress(fingerprint=fingerprint, simulation=None)
    recheck_condition(session, allow_slow)


def condition_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or session.fingerprint is None:
        return None
    stored = session.progress().get("condition")
    return None if stored is None else {"fingerprint": session.fingerprint, **stored}


# --- step 3: hand calculation ------------------------------------------------------------------

def _question(session: Session, fingerprint: Optional[str] = None) -> Optional[handcalc.Question]:
    item = planned(session, fingerprint)
    if item is None or not item.ok:
        return None
    return handcalc.question(item.trajectory, session.seed, POINT)


def handcalc_remaining(session: Session, fingerprint: Optional[str] = None) -> Optional[int]:
    question = _question(session, fingerprint)
    if question is None:
        return None
    return exercises.remaining([entry.key for entry in question.items], session.progress(fingerprint).get("handcalc", {}),
                               handcalc.MAX_TRIES)


def handcalc_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None:
        return None
    question = _question(session)
    if question is None:
        return None
    state = session.progress().get("handcalc", {})
    remaining = handcalc_remaining(session)
    reveal = remaining == 0
    given = question.public()
    # The same numbers as the page shows; they are exact enough for 0.1 % of the answers.
    given["centers_mm"] = _list(np.array(given["centers_mm"]), 2)
    given["axes"] = _list(np.array(given["axes"]), 4)
    answers = handcalc.answers(planned(session).trajectory, question.index, POINT) if reveal else {}
    items = [{**entry.__dict__, **exercises.shown(state.get(entry.key, {}), handcalc.MAX_TRIES),
              "answer": _list(answers[entry.key], 4) if reveal else None} for entry in question.items]
    return {**given, "items": items, "remaining": remaining, "unlocked": reveal}


def submit_handcalc(session: Session, values: Dict[str, Sequence[float]]) -> None:
    fingerprint = session.fingerprint
    question = _question(session, fingerprint)
    if question is None:
        raise ValueError("请先确定工况")
    state = session.progress(fingerprint).setdefault("handcalc", {})
    accepted = exercises.accepted({entry.key: entry.size for entry in question.items}, state, values, handcalc.MAX_TRIES)
    judgements = handcalc.judge(planned(session, fingerprint).trajectory, question.index, accepted, POINT)
    for judgement in judgements:
        exercises.record(state, judgement.key, accepted[judgement.key], judgement.passed, judgement.as_dict())
    session.update_progress(fingerprint=fingerprint, handcalc=state)
    session.event("handcalc", items={j.key: {"values": accepted[j.key], "passed": j.passed, "value": j.value}
                                     for j in judgements})
    if handcalc_remaining(session, fingerprint) == 0:
        session.complete_step("handcalc", fingerprint)


# --- step 4: theory ----------------------------------------------------------------------------

def theory_dir(session: Session, fingerprint: Optional[str] = None) -> Path:
    return session.condition_dir(fingerprint) / "theory"


def run_theory(session: Session) -> None:
    fingerprint = session.fingerprint
    item = planned(session, fingerprint)
    if item is None or not item.ok:
        raise ValueError("请先确定工况")
    trajectory = item.trajectory
    directory = theory_dir(session, fingerprint)
    directory.mkdir(parents=True, exist_ok=True)
    save_angles(directory / "trajectory.txt", trajectory.q_deg)
    save_rates(directory / RATES_FILE, trajectory)
    write_theory_outputs(directory, trajectory)
    question = _question(session, fingerprint)
    write_kinematics_tables(directory, trajectory, POINT, question.time_s if question else None)
    table = joint_center_table(trajectory)
    joint = JOINT_NAMES.index(POINT)
    peaks = {
        "position_mm": float(np.max(np.linalg.norm(table.centers_mm[:, joint] - table.centers_mm[0, joint], axis=1))),
        "speed_mm_s": float(np.max(np.linalg.norm(table.velocities_mm_s[:, joint], axis=1))),
        "accel_mm_s2": float(np.max(np.linalg.norm(table.accelerations_mm_s2[:, joint], axis=1))),
    }
    session.update_progress(fingerprint=fingerprint, theory={"done": True, "peaks": peaks,
                                                             "table_time_s": question.time_s if question else None})
    session.event("theory", peaks=peaks)
    session.complete_step("theory", fingerprint)


# Rows and notes of the guide tables that only say something once platform values stand beside the theory.
PLATFORM_ROW = "坐标系与单位核对"
PLATFORM_NOTE = "误差 = 平台值"


def _filled(columns: List[str], rows: List[List[str]]) -> Tuple[List[str], List[List[str]]]:
    """Drop the guide-table columns the platform leaves empty, and rows with nothing but a label
    (and unit); a lone "-" becomes "—"."""
    rows = [["—" if str(cell).strip() == "-" else str(cell) for cell in row] for row in rows]
    keep = [index for index in range(len(columns))
            if index == 0 or any(row[index].strip() not in BLANK for row in rows)]
    label_columns = {0} | {index for index in keep if columns[index] == "单位"}
    rows = [[row[index] for index in keep] for row in rows]
    columns = [columns[index] for index in keep]
    rows = [row for row in rows if any(cell.strip() not in BLANK
                                       for position, cell in enumerate(row) if keep[position] not in label_columns)]
    return columns, rows


def theory_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or session.fingerprint is None:
        return None
    stored = session.progress().get("theory")
    if not stored:
        return None
    item = planned(session)
    question = _question(session)
    index = question.index if question else None
    tables = build_tables(item.trajectory, index if index is not None else 0, POINT) if item and item.ok else []
    markdown = theory_dir(session) / TABLES_MARKDOWN
    shown = []
    for table in tables:
        columns, rows = _filled(table.header, [row for row in table.rows if row[0] != PLATFORM_ROW])
        shown.append({"title": f"表 {table.number} {table.title}", "columns": columns,
                      "rows": [[_MINUS.sub("−", cell) for cell in row] for row in rows],
                      "notes": [note for note in table.notes if not note.startswith(PLATFORM_NOTE)]})
    return {**stored, "tables": shown, "tables_time_s": question.time_s if question else None,
            "tables_md": markdown.read_text(encoding="utf-8") if markdown.is_file() else ""}


def theory_table(session: Session, fingerprint: Optional[str] = None) -> KinematicsTable:
    return read_kinematics_csv(theory_dir(session, fingerprint) / THEORY_CSV)


# --- step 5: simulation ------------------------------------------------------------------------

def simulation_dir(session: Session, fingerprint: Optional[str] = None) -> Path:
    return session.condition_dir(fingerprint) / "simulation"


def run_simulation(session: Session, fingerprint: str, progress: Callable[[Dict[str, object]], None]) -> None:
    """Chrono solve of condition ``fingerprint`` (subprocess); raises when there is no result."""
    item = planned(session, fingerprint)
    directory = simulation_dir(session, fingerprint)
    directory.mkdir(parents=True, exist_ok=True)
    out = directory / CHRONO_CSV
    out.unlink(missing_ok=True)         # nothing later may take an earlier solve for this one
    started = time.monotonic()
    progress({"task": "simulation", "fraction": None, "message": "仿真计算中…"})
    theory = theory_dir(session, fingerprint)
    command = [sys.executable, str(CHRONO_SOLVER), "--trajectory", str(theory / "trajectory.txt"),
               "--rates", str(theory / RATES_FILE), "--out", str(out)]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=CHRONO_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"计算超过 {CHRONO_TIMEOUT_S:g} s 没有结束")
    if completed.returncode != 0 or not out.is_file():
        tail = (completed.stderr or completed.stdout).strip().splitlines()
        raise RuntimeError(tail[-1] if tail else f"退出码 {completed.returncode}")
    for line in completed.stdout.splitlines():
        if line.startswith(CHRONO_SUMMARY_PREFIX):
            log.info("%s", line)
    simulation = read_kinematics_csv(out)
    theory = theory_table(session, fingerprint)
    judgements = []
    for quantity in ("position", "velocity", "acceleration"):
        data = three_way_plots.three_way(theory, quantity, POINT, simulation)
        if data is not None and data.simulation is not None:
            judgements.append(data.judgements()["simulation"].as_dict())
    collision = collision_screen(item.trajectory)
    elapsed = time.monotonic() - started
    session.update_progress(fingerprint=fingerprint,
                            simulation={"state": "done", "engine": "Chrono 8", "progress": 1.0, "elapsed_s": elapsed,
                                        "message": "仿真完成", "judgements": judgements, "collision": collision})
    session.event("simulation", engine="Chrono 8", elapsed_s=round(elapsed, 2), collision=collision["ok"],
                  passed=all(j["passed"] for j in judgements))
    if collision["ok"]:
        session.complete_step("simulation", fingerprint)
    progress({"task": "simulation", "fraction": 1.0, "message": "仿真完成"})


def simulation_table(session: Session, fingerprint: Optional[str] = None) -> Optional[KinematicsTable]:
    path = simulation_dir(session, fingerprint) / CHRONO_CSV
    return read_kinematics_csv(path) if path.is_file() else None


def simulation_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or session.fingerprint is None:
        return None
    return session.progress().get("simulation")


# --- series for the charts ---------------------------------------------------------------------

def curves(theory: KinematicsTable, simulation: Optional[KinematicsTable] = None,
           measured: Sequence[KinematicsTable] = (), others: Sequence[KinematicsTable] = ()) -> Dict[str, object]:
    """Magnitudes, errors and thresholds of J4 position, velocity and acceleration at the theory times."""
    index = _stride(len(theory.time_s))
    by_quantity = {}
    for quantity in ("position", "velocity", "acceleration"):
        data = three_way_plots.three_way(theory, quantity, POINT, simulation, measured)
        if data is None:
            continue
        peak = data.theory_peak
        entry = {"unit": data.quantity.unit, "label": f"{POINT} {data.quantity.name} {data.quantity.symbol}",
                 "theory": _list(data.magnitude(data.theory)[index]),
                 "simulation": None, "measured": None, "error_sim": None, "error_meas": None,
                 "threshold_sim": None, "threshold_meas": None, "statistic_meas": None, "others": []}
        if data.simulation is not None:
            entry["simulation"] = _list(data.magnitude(data.simulation)[index])
            entry["error_sim"] = _list(data.error(data.simulation)[index], 9)
            entry["threshold_sim"] = tolerance.simulation_threshold(quantity, peak).value
        if data.measured:
            entry["measured"] = _list(data.magnitude(data.measured[0])[index])
            entry["error_meas"] = _list(data.error(data.measured[0])[index], 9)
            threshold = tolerance.measured_threshold(quantity, peak)
            entry["statistic_meas"] = threshold.statistic
            if data.lags_s[0] is not None and tolerance.measured_is_judged(quantity, peak):
                entry["threshold_meas"] = threshold.value
        if others:
            extra = three_way_plots.three_way(theory, quantity, POINT, None, others)
            entry["others"] = [_list(extra.magnitude(run)[index]) for run in extra.measured]
        by_quantity[quantity] = entry
    return {"time_s": _list(theory.time_s[index]), "curves": by_quantity}


def condition_series(session: Session) -> Dict[str, object]:
    item = planned(session)
    if item is None or item.trajectory is None:
        raise ValueError("请先确定工况")
    return trajectory_series(item.trajectory)


def theory_series(session: Session) -> Dict[str, object]:
    item = planned(session)
    theory = theory_table(session)
    result = {**trajectory_series(item.trajectory), **curves(theory)}
    index = _stride(len(item.trajectory.time_s))
    result["joint_rates"] = {"qd_deg_s": _list(item.trajectory.qd_deg_s[index]),
                             "qdd_deg_s2": _list(item.trajectory.qdd_deg_s2[index])}
    return result


def simulation_series(session: Session) -> Dict[str, object]:
    item = planned(session)
    simulation = simulation_table(session)
    if simulation is None:
        raise ValueError("还没有仿真结果")
    return {**trajectory_series(item.trajectory), **curves(theory_table(session), simulation)}


def measured_table(run_dir: Path) -> Optional[KinematicsTable]:
    """The run's local-fit table (as the comparison uses), else its plain measured table."""
    for name in (FILTERED_KINEMATICS_CSV, MEASURED_CSV):
        if (run_dir / name).is_file():
            return read_kinematics_csv(run_dir / name)
    return None


# --- step 6: real-arm runs ---------------------------------------------------------------------

def finish_run(session: Session, fingerprint: str, record) -> Dict[str, object]:
    """Measured tables of a finished trajectory run of condition ``fingerprint`` and its summary.

    The motion thread already wrote the raw 20004 CSV; here come the measured table and its
    local fit (±144 ms), which the comparison uses.
    """
    from fr5lab.data import FILTER_HALF_WINDOW_S, estimate_lag, filtered_kinematics, write_kinematics_csv
    from fr5lab.experiments.kinematics.measured import measured_table as measured_kinematics

    run_dir = Path(record.run_dir)
    lag_ms, message = None, ""
    if record.frames and record.origin is not None:
        try:
            table = measured_kinematics(record.frames, record.origin)
            write_kinematics_csv(run_dir / MEASURED_CSV, table)
            write_kinematics_csv(run_dir / FILTERED_KINEMATICS_CSV, filtered_kinematics(table, FILTER_HALF_WINDOW_S))
            theory = theory_table(session, fingerprint)
            lag = estimate_lag(theory.time_s, theory.q_deg, table.time_s, table.q_deg)
            lag_ms = None if lag is None else round(lag * 1000, 1)
        except (OSError, ValueError, RuntimeError) as error:
            message = f"测量数据处理失败：{error}"
    elif record.outcome == "completed":
        message = "没有收到测量数据"
    stop = record.stop or {}
    duration = None
    if len(record.send_times) > 1:
        duration = round(record.send_times[-1] - record.send_times[0], 3)
    summary = {
        "index": len(session.real_runs(fingerprint)) + 1,
        "dir": session.relative(run_dir),
        "outcome": record.outcome if not message else "failed",
        "reason": words.plain(record.reason + (f"；{message}" if message else "")),
        "started_at": stop.get("started_at") or time.strftime("%H:%M:%S"),
        "duration_s": duration,
        "points": len(record.send_times),
        "lag_ms": lag_ms,
        "stop": record.stop,
    }
    session.add_run(summary, fingerprint)
    session.event("run_finished", condition=fingerprint, index=summary["index"], outcome=summary["outcome"],
                  reason=record.reason + (f"；{message}" if message else ""), lag_ms=lag_ms)
    if summary["outcome"] == "completed":
        session.update_progress(fingerprint=fingerprint, report=None)       # an exported one is about an earlier run
    if completed_runs(session, fingerprint) >= 1:
        session.complete_step("real", fingerprint)
    return summary


def completed_runs(session: Session, fingerprint: Optional[str] = None) -> int:
    return sum(1 for run in session.real_runs(fingerprint) if run["outcome"] == "completed")
