"""Analytic velocity and acceleration of the calibrated joint-center chain."""

import numpy as np


def recursive_motion(points_mm, axes, speeds_rad_s, accelerations_rad_s2):
    velocity = np.zeros(3)
    acceleration = np.zeros(3)
    omega = np.zeros(3)
    alpha = np.zeros(3)
    velocities, accelerations, angular_velocities = [], [], []
    previous_point = None
    for point, axis, speed, joint_acceleration in zip(points_mm, axes, speeds_rad_s, accelerations_rad_s2):
        if previous_point is not None:
            displacement = point - previous_point
            velocity = velocity + np.cross(omega, displacement)
            acceleration = acceleration + np.cross(alpha, displacement) + np.cross(omega, np.cross(omega, displacement))
        relative_omega = axis * speed
        alpha = alpha + axis * joint_acceleration + np.cross(omega, relative_omega)
        omega = omega + relative_omega
        velocities.append(velocity.copy())
        accelerations.append(acceleration.copy())
        angular_velocities.append(omega.copy())
        previous_point = point
    return np.array(velocities), np.array(accelerations), np.array(angular_velocities)
