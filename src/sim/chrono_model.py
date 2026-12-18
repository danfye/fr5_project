"""Chrono rigid bodies and joints for the original STEP assembly.

``ChronoModel(geometry)`` joins the links with revolute joints and places them at given
joint angles (the renderer's pose). With ``driven=True`` each joint is a rotation motor
whose angle follows a :class:`JointMotion`, and ``chrono_solve`` solves the assembly.

Frames: the fr5lab base frame (mm) maps to the CAD assembly frame (m) with the base
origin at the arm mount ``ARM_ORIGIN`` and base x, y, z along CAD -z, -x, +y. The
confirmed joint centres then lie on the CAD joint axes to within 3e-5 mm.
"""

import math

import numpy as np
import pychrono as chrono

from kinematics import ARM_ORIGIN, BASE_QUAT, CAD_POINTS, matrix_quaternion, poses, rotation_matrix


HALF = math.sqrt(0.5)
# Joint frames whose z axis is the CAD joint axis (CAD_AXES).
JOINT_FRAMES = [
    (HALF, -HALF, 0.0, 0.0),
    (HALF, 0.0, HALF, 0.0),
    (HALF, 0.0, -HALF, 0.0),
    (HALF, 0.0, HALF, 0.0),
    (HALF, HALF, 0.0, 0.0),
    (HALF, 0.0, HALF, 0.0),
]
# fr5lab joint angle -> rotation about the joint frame's z axis: the CAD J3 axis points the other way.
JOINT_SIGNS = (1.0, 1.0, -1.0, 1.0, 1.0, 1.0)


def vector(values):
    return chrono.ChVectorD(*(float(value) for value in values))


def orientation(rotation):
    x, y, z, w = matrix_quaternion(rotation)
    return chrono.ChQuaternionD(w, x, y, z)


def base_point_to_cad(point_mm):
    """A base-frame point (mm) in the CAD frame (m)."""
    x, y, z = np.asarray(point_mm, dtype=float) / 1000.0
    return np.array([ARM_ORIGIN[0] - y, ARM_ORIGIN[1] + z, ARM_ORIGIN[2] - x])


def cad_point_to_base(point_m):
    """A CAD-frame point (m, ChVectorD or sequence) in the base frame (mm)."""
    x, y, z = _components(point_m)
    return 1000.0 * np.array([ARM_ORIGIN[2] - z, ARM_ORIGIN[0] - x, y - ARM_ORIGIN[1]])


def cad_vector_to_base(vector_cad):
    """A CAD-frame vector in base-frame axes, same units."""
    x, y, z = _components(vector_cad)
    return np.array([-z, -x, y])


def _components(value):
    if isinstance(value, chrono.ChVectorD):
        return value.x, value.y, value.z
    return tuple(float(item) for item in value)


class JointMotion(chrono.ChFunction):
    """Motor angle (rad) q + q̇ τ + q̈ τ²/2 with τ = t - t0, in fr5lab's sign convention times ``sign``.

    The solver sets it at each trajectory sample, so the motor follows the trajectory's
    local motion around t0 and its rates there are the trajectory's rates.
    """

    def __init__(self, sign=1.0):
        chrono.ChFunction.__init__(self)
        self.sign = float(sign)
        self.t0 = self.q = self.qd = self.qdd = 0.0

    def set(self, t0, q, qd, qdd):
        self.t0, self.q, self.qd, self.qdd = float(t0), float(q), float(qd), float(qdd)

    def Get_y(self, x):
        tau = x - self.t0
        return self.sign * (self.q + self.qd * tau + 0.5 * self.qdd * tau * tau)

    def Get_y_dx(self, x):
        return self.sign * (self.qd + self.qdd * (x - self.t0))

    def Get_y_dxdx(self, x):
        return self.sign * self.qdd

    def Clone(self):
        copy = JointMotion(self.sign)
        copy.set(self.t0, self.q, self.qd, self.qdd)
        return copy


class ChronoModel:
    def __init__(self, geometry, driven=False):
        self.system = chrono.ChSystemNSC()
        self.centers = np.array([item["center_m"] for item in geometry["children"]])
        self.bodies = []
        for index, item in enumerate([geometry["base"], *geometry["children"]]):
            body = chrono.ChBody()
            body.SetName(item["name"])
            body.SetMass(max(item["volume_m3"] * 1000, 1e-6))
            body.SetInertiaXX(vector([1.0, 1.0, 1.0]))
            body.SetBodyFixed(index < 2)
            self.system.Add(body)
            self.bodies.append(body)
        base_rotation = rotation_matrix(BASE_QUAT)
        self.bodies[0].SetPos(vector(base_rotation @ geometry["base"]["center_m"]))
        self.bodies[0].SetRot(orientation(base_rotation))
        self._place([0.0] * 6)  # the assembly's start pose; driven models move only through the motors
        self.joints = []
        # The motors hold their functions through C++ pointers; this list keeps the Python
        # objects alive, or SWIG fails on the next call into them.
        self.motions = []
        for index, (point, frame) in enumerate(zip(CAD_POINTS, JOINT_FRAMES)):
            parent, child = self.bodies[index + 1], self.bodies[index + 2]
            if driven:
                motion = JointMotion(JOINT_SIGNS[index])
                link = chrono.ChLinkMotorRotationAngle()
                link.Initialize(child, parent, chrono.ChFrameD(vector(point), chrono.ChQuaternionD(*frame)))
                link.SetAngleFunction(motion)
                self.motions.append(motion)
            else:
                link = chrono.ChLinkLockRevolute()
                link.Initialize(parent, child, chrono.ChCoordsysD(vector(point), chrono.ChQuaternionD(*frame)))
            self.system.AddLink(link)
            self.joints.append(link)
        if driven:
            # The default iterative solver leaves velocities about 0.1 % off; a direct solver is exact.
            self.system.SetSolver(chrono.ChSolverSparseQR())

    def set_angles(self, angles):
        if self.motions:
            # Placing driven bodies directly can flip the sign of motor rates (quaternion -q).
            raise RuntimeError("driven ChronoModel moves only through its motors; use chrono_solve")
        self._place(angles)

    def _place(self, angles):
        for body, center, transform in zip(self.bodies[1:], self.centers, poses(angles, self.centers)):
            rotation = transform[:3, :3]
            body.SetPos(vector(rotation @ center + transform[:3, 3]))
            body.SetRot(orientation(rotation))
