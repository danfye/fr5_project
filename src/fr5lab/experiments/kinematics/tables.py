"""Tables 4.2-1 to 4.2-7 of the guide (实验指导书 v14 §4.2) at one instant t_k.

The theory column comes from the commanded trajectory with the base-point method. The
platform column (measured or simulated joint-centre kinematics) is read at t_k + lag,
the instant the platform reaches the same configuration. Without a platform, the
finite-difference check of table 4.2-7 uses three consecutive theory samples.
Units follow the guide: rad/s, rad/s^2, mm, mm/s, mm/s^2.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence

import numpy as np

from fr5lab.data import KinematicsTable, interpolate
from fr5lab.model import JOINT_NAMES, forward_kinematics, moving_joint_count
from fr5lab.rigid_body import point_motion, single_joint_terms
from fr5lab.trajectory import JointTrajectory

TABLES_MARKDOWN = "tables_4_2.md"
# δ of eq. 4.2-5c: keeps the relative velocity error finite when the platform speed is near zero.
VELOCITY_FLOOR_MM_S = 1.0
UNDEFINED = "不定义"
NO_VALUE = "—"


@dataclass
class Table:
    number: str
    title: str
    header: List[str]
    rows: List[List[str]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    @property
    def csv_name(self) -> str:
        return "table_" + self.number.replace("-", "_").replace(".", "_") + ".csv"


@dataclass(frozen=True)
class PlatformSample:
    """Platform kinematics of the target point at one instant (eq. 4.2-11b for the acceleration).

    ``acceleration`` is None for a joint-centre table without acceleration columns (79-column CSV).
    """

    label: str
    time_s: float
    position: np.ndarray
    velocity: np.ndarray
    acceleration: Optional[np.ndarray]


def _number(value: float, digits: int = 3) -> str:
    text = f"{value:.{digits}f}"
    return text[1:] if text.startswith("-") and float(text) == 0 else text


def _vector(values: Sequence[float], digits: int = 3) -> str:
    return "(" + ", ".join(_number(value, digits) for value in values) + ")"


def _unit(vector: np.ndarray, digits: int = 4) -> str:
    norm = float(np.linalg.norm(vector))
    return UNDEFINED if norm < 1e-9 else _vector(vector / norm, digits)


def main_direction(vector: np.ndarray) -> str:
    """Sign and axis of the largest component, plus the second one if it is at least half as large."""
    magnitudes = np.abs(vector)
    if magnitudes.max() < 1e-9:
        return "零"
    order = np.argsort(-magnitudes)
    parts = [("+" if vector[order[0]] > 0 else "-") + "xyz"[order[0]]]
    if magnitudes[order[1]] >= 0.5 * magnitudes[order[0]]:
        parts.append(("+" if vector[order[1]] > 0 else "-") + "xyz"[order[1]])
    return "主要沿 " + "，其次 ".join(parts)


def default_table_index(traj: JointTrajectory, point: str = "J4") -> int:
    """The sample nearest the middle of the interval where the point moves at >= 20 % of its peak speed."""
    speeds = np.array([
        np.linalg.norm(point_motion(forward_kinematics(q), qd, qdd, point).velocity)
        for q, qd, qdd in zip(traj.q_deg, traj.qd_deg_s, traj.qdd_deg_s2)
    ])
    if speeds.max() < 1e-9:
        return len(speeds) // 2
    moving = np.flatnonzero(speeds >= 0.2 * speeds.max())
    middle = 0.5 * (moving[0] + moving[-1])
    return int(moving[np.argmin(np.abs(moving - middle))])


def platform_sample(table: KinematicsTable, point: str, time_s: float, label: str) -> Optional[PlatformSample]:
    """Interpolate a joint-centre table at ``time_s``; None if out of range or the point is not a joint centre."""
    if point not in JOINT_NAMES:
        return None
    joint = JOINT_NAMES.index(point)
    series = [table.centers_mm, table.velocities_mm_s]
    if table.has_acceleration:
        series.append(table.accelerations_mm_s2)
    values = [interpolate(table.time_s, block[:, joint], time_s)[0] for block in series]
    if any(np.isnan(value).any() for value in values):
        return None
    return PlatformSample(label, time_s, values[0], values[1], values[2] if len(values) > 2 else None)


def theory_difference_acceleration(traj: JointTrajectory, index: int, point: str) -> Optional[np.ndarray]:
    """Eq. 4.2-11b from the theory velocity of the samples before and after ``index``."""
    if not 0 < index < len(traj.q_deg) - 1:
        return None
    before, after = (
        point_motion(forward_kinematics(traj.q_deg[k]), traj.qd_deg_s[k], traj.qdd_deg_s2[k], point).velocity
        for k in (index - 1, index + 1)
    )
    return (after - before) / (2 * traj.sample_period)


def build_tables(
    traj: JointTrajectory,
    index: int,
    point: str = "J4",
    platform: Optional[PlatformSample] = None,
) -> List[Table]:
    pose = forward_kinematics(traj.q_deg[index])
    qd, qdd = traj.qd_deg_s[index], traj.qdd_deg_s2[index]
    motion = point_motion(pose, qd, qdd, point)
    sources = range(moving_joint_count(point))
    position = pose.point(point)
    arms = [position - pose.centers[i] for i in sources]
    axes = [pose.axes[i] for i in sources]
    singles = [single_joint_terms(pose, i, qd[i], qdd[i], point) for i in sources]
    joint_names = [JOINT_NAMES[i] for i in sources]
    p = platform

    position_table = Table("4.2-1", f"目标点 {point} 位置测量与校核",
                           ["项目", "理论/计算值", f"平台{p.label}值" if p else "平台测量值", "误差或结论", "单位"])
    for axis, name in enumerate("xyz"):
        position_table.rows.append([
            f"{name}_{point}", _number(position[axis]),
            _number(p.position[axis]) if p else NO_VALUE,
            _number(p.position[axis] - position[axis]) if p else NO_VALUE, "mm",
        ])
    position_table.rows.append(["Δr", "", "", _number(np.linalg.norm(p.position - position)) if p else NO_VALUE, "mm"])
    position_table.rows.append(["坐标系与单位核对", "控制器基坐标系", "同一基坐标系", "原点在安装基座中心，z 沿 J1 轴向上", "mm"])
    position_table.notes.append("误差 = 平台值 − 理论值；Δr 为三个分量误差合成的大小。")

    velocity_raw = Table("4.2-2", "目标点速度计算原始数据",
                         ["来源关节", "q̇_i / rad·s⁻¹", "ρ_i = (ρ_ix, ρ_iy, ρ_iz) / mm", "关节正轴 k_i", "正方向 e_i⁺"])
    contributions = Table("4.2-3", "各关节对目标点的速度贡献",
                          ["来源关节", "v_i / mm·s⁻¹", "v_ix / mm·s⁻¹", "v_iy / mm·s⁻¹", "v_iz / mm·s⁻¹"])
    for i, name in enumerate(joint_names):
        velocity_raw.rows.append([name, _number(np.radians(qd[i]), 5), _vector(arms[i]), _vector(axes[i], 4),
                                  _unit(np.cross(axes[i], arms[i]))])
        term = motion.velocity_terms[i]
        contributions.rows.append([name, _number(np.linalg.norm(term)), *(_number(v) for v in term)])
    velocity_raw.notes.append("ρ_i 从关节 i 的中心指向目标点（式 4.2-1a）；e_i⁺ = k_i × ρ_i / |k_i × ρ_i|（式 4.2-3a）。")
    contributions.notes.append("v_i = q̇_i k_i × ρ_i（式 4.2-1c）。")

    velocity = motion.velocity
    velocity_sum = Table("4.2-4", "目标点速度合成结果", ["项目", "理论计算值", f"平台{p.label}值" if p else "平台值", "单位", "说明"])
    for axis, name in enumerate("xyz"):
        velocity_sum.rows.append([f"v_{name}", _number(velocity[axis]), _number(p.velocity[axis]) if p else NO_VALUE,
                                  "mm/s", "表 4.2-3 各关节分量之和（式 4.2-4）"])
    velocity_sum.rows.append([f"v_{point}", _number(np.linalg.norm(velocity)),
                              _number(np.linalg.norm(p.velocity)) if p else NO_VALUE, "mm/s", "式 4.2-5"])
    velocity_sum.rows.append(["主要运动方向", main_direction(velocity), main_direction(p.velocity) if p else NO_VALUE,
                              "-", "按分量的正负和大小"])
    if p:
        delta_v = float(np.linalg.norm(velocity - p.velocity))
        relative = delta_v / max(float(np.linalg.norm(p.velocity)), VELOCITY_FLOOR_MM_S) * 100
        velocity_sum.rows.append(["Δv", _number(delta_v), "", "mm/s", "式 4.2-5b"])
        velocity_sum.rows.append(["ε_v", _number(relative, 2), "", "%", f"式 4.2-5c，δ = {VELOCITY_FLOOR_MM_S:g} mm/s"])

    accel_raw = Table("4.2-5", "单关节加速度计算原始数据",
                      ["来源关节", "q̇_i / rad·s⁻¹", "q̈_i / rad·s⁻²", "ρ_i / mm", "h_i / mm", "e_αi", "e_ωi"])
    accel_terms = Table("4.2-6", f"各关节单独运动时对 {point} 的加速度贡献",
                        ["来源关节", "切向加速度 / mm·s⁻²", "向心加速度 / mm·s⁻²", "a_ix / mm·s⁻²", "a_iy / mm·s⁻²", "a_iz / mm·s⁻²"])
    for i, name in enumerate(joint_names):
        terms = singles[i]
        accel_raw.rows.append([name, _number(np.radians(qd[i]), 5), _number(np.radians(qdd[i]), 5), _vector(arms[i]),
                               _number(terms.radius), _unit(terms.tangential), _unit(terms.normal)])
        total = terms.tangential + terms.normal
        accel_terms.rows.append([name, _number(np.linalg.norm(terms.tangential)), _number(np.linalg.norm(terms.normal)),
                                 *(_number(v) for v in total)])
    accel_raw.notes.append("h_i = |k_i × ρ_i|（式 4.2-7a），是目标点到转轴的距离；e_αi、e_ωi 见式 4.2-7b，对应的加速度为零时不定义。")
    accel_terms.notes.append("a_i = q̈_i k_i × ρ_i + q̇_i² k_i × (k_i × ρ_i)（式 4.2-6），只适用于其余关节锁定的单关节运动。")

    acceleration = motion.acceleration
    if p is not None and p.acceleration is not None:
        difference, difference_source = p.acceleration, f"平台{p.label}速度三帧中心差分"
    else:
        difference, difference_source = theory_difference_acceleration(traj, index, point), "理论速度三帧中心差分"
        if p is not None:
            difference_source += f"（平台{p.label}数据没有加速度列）"
    single_sum = np.sum([terms.tangential + terms.normal for terms in singles], axis=0)
    check = Table("4.2-7", f"{point} 加速度校核结果",
                  ["项目", "理论值（式 4.2-9）", "有限差分值（式 4.2-11b）", "单位", "说明"])

    def difference_text(render) -> str:
        return NO_VALUE if difference is None else render(difference)

    for axis, name in enumerate("xyz"):
        check.rows.append([f"a_{name}", _number(acceleration[axis]), difference_text(lambda d: _number(d[axis])),
                           "mm/s²", "理论值与有限差分值分别记录"])
    check.rows.append([f"a_{point}", _number(np.linalg.norm(acceleration)),
                       difference_text(lambda d: _number(np.linalg.norm(d))), "mm/s²", "式 4.2-10"])
    check.rows.append(["主要加速度方向", main_direction(acceleration), difference_text(main_direction),
                       "-", "按分量的正负和大小"])
    check.rows.append(["J q̈", _vector(motion.tangential), "", "mm/s²", "关节角加速度引起的部分"])
    check.rows.append(["J̇ q̇", _vector(motion.bias), "", "mm/s²", "关节角速度引起的部分，含多关节耦合"])
    check.rows.append(["表 4.2-6 之和", _vector(single_sum), "", "mm/s²", "把各关节单独运动的结果直接相加"])
    check.rows.append(["耦合项", _vector(acceleration - single_sum), "", "mm/s²", "式 4.2-9 结果减去表 4.2-6 之和"])
    if difference is not None:
        check.rows.append(["Δa", _number(np.linalg.norm(acceleration - difference)), "", "mm/s²", "式 4.2-11a"])
    check.notes.append(f"有限差分值来源：{difference_source}。")

    active = [name for i, name in enumerate(joint_names) if abs(qd[i]) > 1e-9 or abs(qdd[i]) > 1e-9]
    if len(active) <= 1:
        check.notes.append("单关节模式：表 4.2-6 之和等于完整加速度，耦合项为零。")
    else:
        check.notes.append(f"多关节同步（{'、'.join(active)}）：完整加速度须用式 4.2-9，不能把表 4.2-6 直接相加。")
    return [position_table, velocity_raw, contributions, velocity_sum, accel_raw, accel_terms, check]


def _markdown_table(table: Table) -> List[str]:
    lines = [f"### 表{table.number} {table.title}", "", "| " + " | ".join(table.header) + " |",
             "| " + " | ".join("---" for _ in table.header) + " |"]
    lines += ["| " + " | ".join(row) + " |" for row in table.rows]
    lines += [""] + [f"- {note}" for note in table.notes] + [""]
    return lines


def write_tables(output_dir: Path, tables: Sequence[Table], context: Sequence[str]) -> Path:
    """One CSV per table and a Markdown file with all of them after the ``context`` lines."""
    output_dir.mkdir(parents=True, exist_ok=True)
    for table in tables:
        with (output_dir / table.csv_name).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(table.header)
            writer.writerows(table.rows)
    lines = ["# 实验 4.2 数据记录表", ""] + [f"- {line}" for line in context] + [""]
    for table in tables:
        lines += _markdown_table(table)
    markdown = output_dir / TABLES_MARKDOWN
    markdown.write_text("\n".join(lines), encoding="utf-8")
    return markdown


def write_kinematics_tables(
    output_dir: Path,
    traj: JointTrajectory,
    point: str = "J4",
    table_time_s: Optional[float] = None,
    platform_table: Optional[KinematicsTable] = None,
    platform_label: str = "实测",
    lag_s: Optional[float] = 0.0,
) -> Path:
    """Pick t_k (default: :func:`default_table_index`), build the seven tables and write them.

    The platform value is read at t_k + ``lag_s``; with ``lag_s`` None (not found) at t_k.
    """
    if table_time_s is None:
        index = default_table_index(traj, point)
    else:
        end_s = float(traj.time_s[-1])
        if not 0.0 <= table_time_s <= end_s:
            raise ValueError(f"--table-time {table_time_s} s 超出轨迹时间范围 0–{end_s:.3f} s")
        index = int(round(table_time_s / traj.sample_period))
    time_s = float(traj.time_s[index])
    shift = lag_s if lag_s is not None else 0.0
    platform = (
        platform_sample(platform_table, point, time_s + shift, platform_label) if platform_table is not None else None
    )
    context = [
        f"时刻 t_k = {time_s:.3f} s（第 {index} 个轨迹点，采样周期 {traj.sample_period * 1000:g} ms），目标点 {point}",
        "关节角 q / °: " + _vector(traj.q_deg[index]),
        "关节角速度 q̇ / rad·s⁻¹: " + _vector(np.radians(traj.qd_deg_s[index]), 5),
        "关节角加速度 q̈ / rad·s⁻²: " + _vector(np.radians(traj.qdd_deg_s2[index]), 5),
    ]
    if platform is not None and lag_s is not None:
        context.append(f"平台{platform.label}值取在 t_k + {lag_s:.3f} s = {platform.time_s:.3f} s（滞后已对齐）")
    elif platform is not None:
        context.append(f"平台{platform.label}滞后无法估计，平台值取在 t_k（未对齐）")
    elif platform_table is not None:
        context.append(f"平台{platform_label}数据不覆盖该时刻或目标点不是关节中心，平台列留空")
    return write_tables(output_dir, build_tables(traj, index, point, platform), context)
