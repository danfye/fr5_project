"""FR5 CAD assembly transforms and the original web-control joint convention."""

import math

import numpy as np


ARM_ORIGIN = np.array([0.017017112, 0.622, 0.039200295])
BASE_QUAT = (0.5, -0.5, 0.5, 0.5)
ARM_QUAT = (math.sqrt(0.5), 0.0, math.sqrt(0.5), 0.0)
SENSOR_QUAT = (0.5, 0.5, 0.5, -0.5)
CAD_POINTS = np.array([
    [0.017017112, 0.722390424, 0.039200295],
    [0.078017127, 0.773999994, 0.039200295],
    [0.216017127, 0.773999994, 0.464200325],
    [0.070017131, 0.773999994, 0.859200327],
    [0.119017132, 0.827000000, 0.859200323],
    [0.066017136, 0.672000002, 0.859200323],
])
CAD_AXES = np.array([
    [0.0, 1.0, 0.0],
    [1.0, 0.0, 0.0],
    [-1.0, 0.0, 0.0],
    [1.0, 0.0, 0.0],
    [0.0, -1.0, 0.0],
    [1.0, 0.0, 0.0],
])


def rotation_matrix(quaternion):
    w, x, y, z = quaternion
    return np.array([
        [1 - 2 * (y*y + z*z), 2 * (x*y - z*w), 2 * (x*z + y*w)],
        [2 * (x*y + z*w), 1 - 2 * (x*x + z*z), 2 * (y*z - x*w)],
        [2 * (x*z - y*w), 2 * (y*z + x*w), 1 - 2 * (x*x + y*y)],
    ])


def matrix_quaternion(matrix):
    """Convert a rotation matrix to an x, y, z, w quaternion."""
    eigenvalues, eigenvectors = np.linalg.eigh(np.array([
        [matrix[0, 0] - matrix[1, 1] - matrix[2, 2], matrix[1, 0] + matrix[0, 1], matrix[2, 0] + matrix[0, 2], matrix[2, 1] - matrix[1, 2]],
        [matrix[1, 0] + matrix[0, 1], matrix[1, 1] - matrix[0, 0] - matrix[2, 2], matrix[2, 1] + matrix[1, 2], matrix[0, 2] - matrix[2, 0]],
        [matrix[2, 0] + matrix[0, 2], matrix[2, 1] + matrix[1, 2], matrix[2, 2] - matrix[0, 0] - matrix[1, 1], matrix[1, 0] - matrix[0, 1]],
        [matrix[2, 1] - matrix[1, 2], matrix[0, 2] - matrix[2, 0], matrix[1, 0] - matrix[0, 1], matrix.trace()],
    ]) / 3.0)
    return eigenvectors[:, np.argmax(eigenvalues)].tolist()


def axis_rotation(axis, angle):
    half = angle / 2.0
    return rotation_matrix((math.cos(half), *(axis * math.sin(half))))


def motion_angle(speed_rad_s, start, end, ramp, time_s):
    local_time = max(0.0, min(time_s, end) - start)
    if ramp <= 1e-12:
        return speed_rad_s * local_time
    if local_time < ramp:
        fraction = local_time / ramp
        return speed_rad_s * ramp * (fraction**3 - 0.5 * fraction**4)
    return speed_rad_s * (local_time - 0.5 * ramp)


def obb_overlaps(first, second, clearance=0.0):
    center_a, axes_a, half_a = first
    center_b, axes_b, half_b = second
    half_a = half_a + clearance
    half_b = half_b + clearance
    difference = center_b - center_a
    directions = [axes_a[:, i] for i in range(3)]
    directions.extend(axes_b[:, i] for i in range(3))
    directions.extend(np.cross(axes_a[:, i], axes_b[:, j]) for i in range(3) for j in range(3))
    for direction in directions:
        if np.linalg.norm(direction) < 1e-10:
            continue
        distance = abs(np.dot(difference, direction))
        radius_a = np.dot(half_a, np.abs(axes_a.T @ direction))
        radius_b = np.dot(half_b, np.abs(axes_b.T @ direction))
        if distance > radius_a + radius_b + 1e-12:
            return False
    return True


def poses(joint_angles_deg, centers):
    if len(joint_angles_deg) != 6 or len(centers) != 7:
        raise ValueError("Expected six joint angles and seven CAD centers")
    arm_rotation = rotation_matrix(ARM_QUAT)
    sensor_rotation = rotation_matrix(SENSOR_QUAT)
    transforms = []
    for index in range(7):
        transform = np.eye(4)
        transform[:3, :3] = arm_rotation if index < 6 else sensor_rotation
        transform[:3, 3] = ARM_ORIGIN
        if index == 6:
            transform[:3, 3] += (arm_rotation - sensor_rotation) @ centers[index]
        transforms.append(transform)

    points = CAD_POINTS.copy()
    axes = CAD_AXES.copy()
    for index, angle_deg in enumerate(joint_angles_deg):
        angle = math.radians(float(angle_deg)) * (-1.0 if index == 2 else 1.0)
        rotation = axis_rotation(axes[index], angle)
        pivot = points[index]
        motion = np.eye(4)
        motion[:3, :3] = rotation
        motion[:3, 3] = pivot - rotation @ pivot
        for child in range(index + 1, 7):
            transforms[child] = motion @ transforms[child]
        for downstream in range(index + 1, 6):
            points[downstream] = pivot + rotation @ (points[downstream] - pivot)
            axes[downstream] = rotation @ axes[downstream]
    return transforms
