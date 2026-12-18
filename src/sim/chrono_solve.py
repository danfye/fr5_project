"""Joint-centre kinematics of an 8 ms trajectory, solved by Chrono 8.

    python3 src/sim/chrono_solve.py --trajectory trajectory.txt [--rates trajectory_rates.csv] --out chrono.csv

Each joint of the CAD assembly is a rotation motor (``ChronoModel(driven=True)``). At
every trajectory sample t_k the motors follow the sample's local motion
q + q̇ τ + q̈ τ²/2 and Chrono solves the constraint equations: Newton iterations at the
position level, then the velocity level, with a sparse QR solver. Joint-centre positions
and velocities and the links' angular velocities are read from the solved bodies.

Chrono 8's assembly has no acceleration level, and dynamic stepping diverges with the
model's placeholder masses and inertias, so the acceleration is the four-point difference of
the velocities solved at t_k ± 2 ms and t_k ± 4 ms along the same local motion. Against the
base-point theory, for joint rates up to 180 deg/s, positions agree to 1e-4 mm, velocities to
2e-4 mm/s and accelerations to 1e-3 mm/s^2. ``DoAssembly`` reports success even when Newton
has not converged, so every assembly is checked against the constraint residual.

The output is fr5lab's joint-centre CSV in the base frame (109 columns), so it compares
directly with the theory and measured CSVs (``python3 -m fr5lab.experiments.kinematics.compare``).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from chrono_env import load_failure, use_vendored_chrono

use_vendored_chrono()

try:
    from chrono_model import ChronoModel, base_point_to_cad, cad_point_to_base, cad_vector_to_base, vector
except ImportError as error:
    raise ImportError(load_failure(error)) from error
from fr5lab.data import KinematicsTable, write_kinematics_csv  # noqa: E402
from fr5lab.model import NUM_JOINTS, ZERO_CENTERS_MM  # noqa: E402
from fr5lab.trajectory import JointTrajectory, from_angles, load_angles, load_rates  # noqa: E402

GEOMETRY_PATH = Path(__file__).resolve().parent / "assets" / "geometry.json"
CSV_NAME = "chrono_joint_centers.csv"
# Fourth-order difference: a = (v(-2h) - 8 v(-h) + 8 v(h) - v(2h)) / 12h. With 2 ms the
# truncation stays below the solver noise (~4e-7 mm/s in v) up to 180 deg/s and 600 deg/s^2.
ACCELERATION_STEP_S = 2e-3
ACCELERATION_STENCIL = ((-2, 1.0), (-1, -8.0), (1, 8.0), (2, -1.0))
# Largest accepted constraint residual of any joint after an assembly (m and rad).
ASSEMBLY_TOLERANCE = 1e-9
# Newton from far away can land a turn off; larger moves between solves are approached in steps.
MAX_ANGLE_STEP_DEG = 30.0
FULL_ASSEMBLY = 0xFFFF  # AssemblyLevel::FULL; Chrono 8 solves the position and velocity levels


class ChronoKinematics:
    """The driven CAD assembly, solved one sample at a time."""

    def __init__(self, geometry=None):
        if geometry is None:
            geometry = json.loads(GEOMETRY_PATH.read_text(encoding="utf-8"))
        self.model = ChronoModel(geometry, driven=True)
        bodies = self.model.bodies
        # Joint i's centre is fixed on the link before it (bodies[i + 1]); taken at q = 0.
        self.centre_bodies = bodies[1:1 + NUM_JOINTS]
        self.local_centres = [
            body.TransformPointParentToLocal(vector(base_point_to_cad(centre)))
            for body, centre in zip(self.centre_bodies, ZERO_CENTERS_MM)
        ]
        self.link_bodies = bodies[2:2 + NUM_JOINTS]  # the link turned by each joint
        # The assembly starts at q = 0. Placing the bodies with ChronoModel.set_angles instead
        # flips the sign of some motor rates (its quaternions may come out as -q).
        self._last_q_deg = np.zeros(NUM_JOINTS)

    def solve(self, time_s, q_deg, qd_deg_s, qdd_deg_s2):
        """Positions (mm), velocities (mm/s), accelerations (mm/s^2), link angular velocities (rad/s), motor angles and rates (deg, deg/s)."""
        q_deg = np.asarray(q_deg, dtype=float)
        self._approach(time_s, q_deg)
        for motion, q, qd, qdd in zip(self.model.motions, np.radians(q_deg), np.radians(qd_deg_s),
                                      np.radians(qdd_deg_s2)):
            motion.set(time_s, q, qd, qdd)
        accelerations = sum(weight * self._assemble(time_s + offset * ACCELERATION_STEP_S)[1]
                            for offset, weight in ACCELERATION_STENCIL) / (12.0 * ACCELERATION_STEP_S)
        centres, velocities, omegas = self._assemble(time_s)
        signs = np.array([motion.sign for motion in self.model.motions])
        angles = signs * np.degrees([joint.GetMotorRot() for joint in self.model.joints])
        rates = signs * np.degrees([joint.GetMotorRot_dt() for joint in self.model.joints])
        return centres, velocities, accelerations, omegas, angles, rates

    def _approach(self, time_s, q_deg):
        """Assemble at rest poses between the last solved angles and ``q_deg``, at most MAX_ANGLE_STEP_DEG apart."""
        steps = int(np.ceil(np.abs(q_deg - self._last_q_deg).max() / MAX_ANGLE_STEP_DEG))
        for fraction in np.arange(1, steps) / steps:
            pose = self._last_q_deg + fraction * (q_deg - self._last_q_deg)
            for motion, q in zip(self.model.motions, np.radians(pose)):
                motion.set(time_s, q, 0.0, 0.0)
            self._assemble(time_s)
        self._last_q_deg = q_deg

    def _assemble(self, time_s):
        system = self.model.system
        system.SetChTime(float(time_s))
        system.DoAssembly(FULL_ASSEMBLY)  # returns True even when Newton stops short
        residual = max(np.abs(np.array(joint.GetConstraintViolation().GetVect(), dtype=float)).max()
                       for joint in self.model.joints)
        if residual > ASSEMBLY_TOLERANCE:
            raise RuntimeError(f"Chrono 装配在 t = {time_s:.6f} s 没有收敛（约束残差 {residual:.3g}）")
        centres = np.array([cad_point_to_base(body.TransformPointLocalToParent(local))
                            for body, local in zip(self.centre_bodies, self.local_centres)])
        velocities = np.array([1000.0 * cad_vector_to_base(body.PointSpeedLocalToParent(local))
                               for body, local in zip(self.centre_bodies, self.local_centres)])
        omegas = np.array([cad_vector_to_base(body.GetWvel_par()) for body in self.link_bodies])
        return centres, velocities, omegas


def solve_trajectory(trajectory: JointTrajectory, geometry=None) -> KinematicsTable:
    """Solve every sample of ``trajectory``; the table has the same time base."""
    solver = ChronoKinematics(geometry)
    count = len(trajectory.q_deg)
    blocks = {name: np.empty((count, NUM_JOINTS, 3)) for name in ("centres", "velocities", "accelerations", "omegas")}
    angles = np.empty((count, NUM_JOINTS))
    rates = np.empty((count, NUM_JOINTS))
    for row, (time_s, q, qd, qdd) in enumerate(zip(trajectory.time_s, trajectory.q_deg, trajectory.qd_deg_s,
                                                   trajectory.qdd_deg_s2)):
        (blocks["centres"][row], blocks["velocities"][row], blocks["accelerations"][row], blocks["omegas"][row],
         angles[row], rates[row]) = solver.solve(time_s, q, qd, qdd)
    return KinematicsTable(
        time_s=trajectory.time_s,
        q_deg=angles,
        qd_deg_s=rates,
        centers_mm=blocks["centres"],
        velocities_mm_s=blocks["velocities"],
        omegas_rad_s=blocks["omegas"],
        qdd_deg_s2=np.asarray(trajectory.qdd_deg_s2, dtype=float),
        accelerations_mm_s2=blocks["accelerations"],
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="用 Chrono 8 求解 8 ms 轨迹的关节中心运动学，输出基坐标系下的关节中心 CSV。")
    parser.add_argument("--trajectory", type=Path, required=True, help="8 ms 轨迹 .txt")
    parser.add_argument("--rates", type=Path, default=None,
                        help="解析角速度 CSV（运行脚本输出的 trajectory_rates.csv）；不给时由关节角中心差分得到")
    parser.add_argument("--out", type=Path, default=None, help=f"输出 CSV，默认与轨迹同目录的 {CSV_NAME}")
    args = parser.parse_args(argv)

    q_deg = load_angles(args.trajectory)
    trajectory = load_rates(args.rates, q_deg) if args.rates else from_angles(q_deg)
    out = args.out or args.trajectory.with_name(CSV_NAME)
    started = time.perf_counter()
    table = solve_trajectory(trajectory)
    partial = out.with_name(out.name + ".partial")
    write_kinematics_csv(partial, table)
    partial.replace(out)  # a killed run leaves no complete-looking CSV
    print(f"Chrono 求解 {len(table.time_s)} 个采样点，用时 {time.perf_counter() - started:.1f} s")
    print("输出:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
