"""Chrono rigid bodies and revolute joints for the original STEP assembly."""

import math

import numpy as np
import pychrono as chrono

from kinematics import BASE_QUAT, CAD_POINTS, matrix_quaternion, poses, rotation_matrix


HALF = math.sqrt(0.5)
JOINT_FRAMES = [
    (HALF, -HALF, 0.0, 0.0),
    (HALF, 0.0, HALF, 0.0),
    (HALF, 0.0, -HALF, 0.0),
    (HALF, 0.0, HALF, 0.0),
    (HALF, HALF, 0.0, 0.0),
    (HALF, 0.0, HALF, 0.0),
]


def vector(values):
    return chrono.ChVectorD(*(float(value) for value in values))


def orientation(rotation):
    x, y, z, w = matrix_quaternion(rotation)
    return chrono.ChQuaternionD(w, x, y, z)


class ChronoModel:
    def __init__(self, geometry):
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
        self.set_angles([0.0] * 6)
        self.joints = []
        for index, (point, frame) in enumerate(zip(CAD_POINTS, JOINT_FRAMES)):
            link = chrono.ChLinkLockRevolute()
            link.Initialize(
                self.bodies[index + 1], self.bodies[index + 2],
                chrono.ChCoordsysD(vector(point), chrono.ChQuaternionD(*frame)),
            )
            self.system.AddLink(link)
            self.joints.append(link)

    def set_angles(self, angles):
        for body, center, transform in zip(self.bodies[1:], self.centers, poses(angles, self.centers)):
            rotation = transform[:3, :3]
            body.SetPos(vector(rotation @ center + transform[:3, 3]))
            body.SetRot(orientation(rotation))
