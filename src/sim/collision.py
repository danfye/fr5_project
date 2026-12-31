"""Conservative oriented-box collision screening for the restored CAD model."""

import itertools

import numpy as np

from kinematics import BASE_QUAT, axis_rotation, obb_overlaps, poses, rotation_matrix

DISC_TURNS_DEG = (30.0, 60.0)


class CollisionChecker:
    def __init__(self, geometry, clearance):
        self.items = [geometry["base"], *geometry["children"]]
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
        transforms = [base_transform, *poses(angles)]
        boxes = []
        for item, transform in zip(self.items, transforms):
            rotation = transform[:3, :3]
            center = rotation @ np.array(item["obb_center_m"]) + transform[:3, 3]
            axes = rotation @ np.array(item["obb_axes"])
            half = np.array(item["obb_half_m"])
            boxes.append((center, axes, half))
        return boxes

    def _shapes(self, index, box):
        """Boxes that each hold the whole part. A disc fits any box turned about its axis; the corners are air."""
        yield box
        radius = self.items[index].get("disc_radius_m")
        if radius:
            center, axes, half = box
            for turn in DISC_TURNS_DEG:
                yield center, axis_rotation(axes[:, 2], np.radians(turn)) @ axes, np.array([radius, radius, half[2]])

    def _touch(self, boxes, first, second):
        """Two parts are apart as soon as one box around the first is apart from one box around the second."""
        return all(obb_overlaps(one, other, self.clearance)
                   for one in self._shapes(first, boxes[first]) for other in self._shapes(second, boxes[second]))

    def check(self, angles):
        boxes = self.boxes(angles)
        for first, second in self.pairs:
            if self._touch(boxes, first, second):
                return self.items[first]["name"], self.items[second]["name"]
        return None
