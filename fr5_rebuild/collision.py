"""Conservative oriented-box collision screening for the restored CAD model."""

import itertools

import numpy as np

from kinematics import BASE_QUAT, obb_overlaps, poses, rotation_matrix


class CollisionChecker:
    def __init__(self, geometry, clearance):
        self.items = [geometry["base"], *geometry["children"]]
        self.centers = np.array([item["center_m"] for item in geometry["children"]])
        self.clearance = clearance
        resting = self.boxes([0.0] * 6)
        self.pairs = []
        self.ignored = []
        for first, second in itertools.combinations(range(8), 2):
            touching_assembly = first == 0 and second == 1
            adjacent = first > 0 and second == first + 1
            resting_overlap = obb_overlaps(resting[first], resting[second], clearance)
            if touching_assembly or adjacent or resting_overlap:
                self.ignored.append((first, second))
            else:
                self.pairs.append((first, second))

    def boxes(self, angles):
        base_transform = np.eye(4)
        base_transform[:3, :3] = rotation_matrix(BASE_QUAT)
        transforms = [base_transform, *poses(angles, self.centers)]
        boxes = []
        for item, transform in zip(self.items, transforms):
            rotation = transform[:3, :3]
            center = rotation @ np.array(item["obb_center_m"]) + transform[:3, 3]
            axes = rotation @ np.array(item["obb_axes"])
            half = np.array(item["obb_half_m"])
            boxes.append((center, axes, half))
        return boxes

    def check(self, angles):
        boxes = self.boxes(angles)
        for first, second in self.pairs:
            if obb_overlaps(boxes[first], boxes[second], self.clearance):
                return self.items[first]["name"], self.items[second]["name"]
        return None
