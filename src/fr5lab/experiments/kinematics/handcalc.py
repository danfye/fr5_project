"""Hand calculation of experiment 2: the instant each group works on, the items and their judgement.

Following tables 4.2-1 to 4.2-7 of the guide, at one instant t_k a group computes for the
target point (default J4 centre):

- its position r (table 4.2-1);
- the velocity contribution v_i = q̇_i k_i × ρ_i of every moving joint and their sum v
  (tables 4.2-3, 4.2-4);
- the magnitudes of the tangential term q̈_i k_i × ρ_i and the centripetal term
  q̇_i² k_i × (k_i × ρ_i) of every moving joint (table 4.2-6), and the complete acceleration
  a = J q̈ + J̇ q̇ (table 4.2-7, eq. 4.2-9; with several joints it is not the sum of the
  single-joint terms).

The instant is drawn per group from a few fixed fractions of the motion, so neighbouring
groups do not share answers; the fractions avoid the start and end (all rates zero) and the
middle of the cycloid (q̈ = 0, so the tangential term vanishes). The software gives t_k and, at
t_k, q, q̇, q̈ of the joints that move the point, their centres and their axes, and the vector from
the last of these centres to the point at zero joint angles: for J4 the forearm vector J3→J4,
(−395, 138, 0) mm. The group turns it with the forearm's direction cosine matrix
A = R_z(q1)·R_(0,−1,0)(q2 + q3) to find r = r_J3 + A·(−395, 138, 0)ᵀ. The page gives A as a formula
in the joint angles only; neither its numbers nor the position of J4 are handed out. The theory
values become visible once the items are passed or the tries are used up. Each item is judged by
:func:`fr5lab.tolerance.judge_handcalc`.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Sequence

import numpy as np

from fr5lab.model import JOINT_NAMES, NUM_JOINTS, ZERO_CENTERS_MM, forward_kinematics, moving_joint_count
from fr5lab.rigid_body import point_motion, single_joint_terms
from fr5lab.tolerance import Judgement, judge_handcalc
from fr5lab.trajectory import JointTrajectory

TIME_FRACTIONS = (0.22, 0.28, 0.34, 0.66, 0.72, 0.78)
MAX_TRIES = 3


@dataclass(frozen=True)
class Item:
    key: str
    label: str
    unit: str
    size: int          # 3 for a vector, 1 for a magnitude
    table: str


@dataclass
class Question:
    """What a group is given at its instant; the rows of ``centers_mm`` and ``axes`` are J1, J2, …"""

    index: int
    time_s: float
    point: str
    q_deg: List[float]
    qd_deg_s: List[float]
    qdd_deg_s2: List[float]
    centers_mm: List[List[float]]
    axes: List[List[float]]
    link_zero_mm: List[float]       # from the last of these centres to the point, at zero joint angles
    items: List[Item] = field(default_factory=list)

    def public(self) -> Dict[str, object]:
        return {
            "index": self.index,
            "time_s": self.time_s,
            "point": self.point,
            "q_deg": self.q_deg,
            "qd_deg_s": self.qd_deg_s,
            "qdd_deg_s2": self.qdd_deg_s2,
            "centers_mm": self.centers_mm,
            "axes": self.axes,
            "link_zero_mm": self.link_zero_mm,
            "items": [item.__dict__ for item in self.items],
        }


def instant_index(trajectory: JointTrajectory, group: str) -> int:
    """The sample a group works on: one of TIME_FRACTIONS, chosen by a hash of the group id."""
    digest = int(hashlib.sha256(str(group).encode("utf-8")).hexdigest(), 16)
    fraction = TIME_FRACTIONS[digest % len(TIME_FRACTIONS)]
    last = len(trajectory.q_deg) - 1
    return int(round(fraction * last))


def moving_sources(trajectory: JointTrajectory, index: int, point: str = "J4") -> List[int]:
    """Joints that carry the point and move at the instant."""
    qd, qdd = trajectory.qd_deg_s[index], trajectory.qdd_deg_s2[index]
    return [joint for joint in range(moving_joint_count(point)) if abs(qd[joint]) > 1e-9 or abs(qdd[joint]) > 1e-9]


def items_for(sources: Sequence[int], point: str = "J4") -> List[Item]:
    items = [Item("position", f"{point} 位置 r", "mm", 3, "4.2-1")]
    items += [Item(f"velocity_{JOINT_NAMES[j]}", f"{JOINT_NAMES[j]} 的速度贡献 v_{j + 1}", "mm/s", 3, "4.2-3")
              for j in sources]
    items.append(Item("velocity", f"{point} 速度 v", "mm/s", 3, "4.2-4"))
    for j in sources:
        items.append(Item(f"tangential_{JOINT_NAMES[j]}", f"{JOINT_NAMES[j]} 切向加速度 a_α{j + 1}", "mm/s²", 1, "4.2-6"))
        items.append(Item(f"normal_{JOINT_NAMES[j]}", f"{JOINT_NAMES[j]} 向心加速度 a_ω{j + 1}", "mm/s²", 1, "4.2-6"))
    items.append(Item("acceleration", f"{point} 加速度 a", "mm/s²", 3, "4.2-7"))
    return items


def question(trajectory: JointTrajectory, group: str, point: str = "J4") -> Question:
    index = instant_index(trajectory, group)
    sources = moving_sources(trajectory, index, point)
    carriers = moving_joint_count(point)
    pose = forward_kinematics(trajectory.q_deg[index])
    zero = forward_kinematics([0.0] * NUM_JOINTS).point(point)
    return Question(
        index=index,
        time_s=round(index * trajectory.sample_period, 6),
        point=point,
        q_deg=[float(value) for value in trajectory.q_deg[index]],
        qd_deg_s=[float(value) for value in trajectory.qd_deg_s[index]],
        qdd_deg_s2=[float(value) for value in trajectory.qdd_deg_s2[index]],
        centers_mm=pose.centers[:carriers].tolist(),
        axes=pose.axes[:carriers].tolist(),
        link_zero_mm=(zero - ZERO_CENTERS_MM[carriers - 1]).tolist(),
        items=items_for(sources, point),
    )


def answers(trajectory: JointTrajectory, index: int, point: str = "J4") -> Dict[str, np.ndarray]:
    """Theory value of every item at sample ``index``."""
    pose = forward_kinematics(trajectory.q_deg[index])
    qd, qdd = trajectory.qd_deg_s[index], trajectory.qdd_deg_s2[index]
    motion = point_motion(pose, qd, qdd, point)
    values: Dict[str, np.ndarray] = {"position": motion.position, "velocity": motion.velocity,
                                     "acceleration": motion.acceleration}
    for joint in moving_sources(trajectory, index, point):
        name = JOINT_NAMES[joint]
        values[f"velocity_{name}"] = motion.velocity_terms[joint]
        terms = single_joint_terms(pose, joint, qd[joint], qdd[joint], point)
        values[f"tangential_{name}"] = np.array([np.linalg.norm(terms.tangential)])
        values[f"normal_{name}"] = np.array([np.linalg.norm(terms.normal)])
    return values


def judge(trajectory: JointTrajectory, index: int, submitted: Mapping[str, Sequence[float]],
          point: str = "J4") -> List[Judgement]:
    """Judge the submitted items (keys as in :func:`items_for`); missing items are not judged."""
    expected = answers(trajectory, index, point)
    labels = {item.key: item for item in items_for(moving_sources(trajectory, index, point), point)}
    results = []
    for key, values in submitted.items():
        if key not in expected:
            raise ValueError(f"没有手算项 {key!r}。")
        item = labels[key]
        results.append(judge_handcalc(key, item.label, values, expected[key], item.unit))
    return results
