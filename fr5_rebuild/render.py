"""Render STEP-derived FR5 components using the original assembly transforms."""

import json
from pathlib import Path

import numpy as np
import pybullet as bullet
from PIL import Image

from kinematics import BASE_QUAT, matrix_quaternion, poses, rotation_matrix


ASSET_DIR = Path(__file__).resolve().parent / "assets"


class Renderer:
    def __init__(self):
        self.client = bullet.connect(bullet.DIRECT)
        self.geometry = json.loads((ASSET_DIR / "geometry.json").read_text())
        self.centers = np.array([item["center_m"] for item in self.geometry["children"]])
        self.bodies = []
        entries = [self.geometry["base"], *self.geometry["children"]]
        for index, item in enumerate(entries):
            center = np.array(item["center_m"])
            color = [0.47, 0.51, 0.55, 1.0] if index == 0 else [0.78, 0.8, 0.82, 1.0]
            visual = bullet.createVisualShape(
                shapeType=bullet.GEOM_MESH,
                fileName=str(ASSET_DIR / (item["name"] + ".stl")),
                meshScale=[0.001] * 3,
                visualFramePosition=(-center).tolist(),
                rgbaColor=color,
                physicsClientId=self.client,
            )
            self.bodies.append(bullet.createMultiBody(
                baseMass=0,
                baseVisualShapeIndex=visual,
                physicsClientId=self.client,
            ))

        base_center = np.array(self.geometry["base"]["center_m"])
        base_rotation = rotation_matrix(BASE_QUAT)
        bullet.resetBasePositionAndOrientation(
            self.bodies[0],
            (base_rotation @ base_center).tolist(),
            matrix_quaternion(base_rotation),
            physicsClientId=self.client,
        )

    def set_angles(self, angles):
        for index, transform in enumerate(poses(angles, self.centers)):
            rotation = transform[:3, :3]
            position = rotation @ self.centers[index] + transform[:3, 3]
            bullet.resetBasePositionAndOrientation(
                self.bodies[index + 1],
                position.tolist(),
                matrix_quaternion(rotation),
                physicsClientId=self.client,
            )

    def image(self):
        view = bullet.computeViewMatrixFromYawPitchRoll(
            cameraTargetPosition=[0.02, 0.42, 0.40],
            distance=2.1,
            yaw=42,
            pitch=-20,
            roll=0,
            upAxisIndex=1,
        )
        projection = bullet.computeProjectionMatrixFOV(fov=45, aspect=960 / 540, nearVal=0.02, farVal=10)
        _, _, rgba, _, _ = bullet.getCameraImage(
            960, 540, viewMatrix=view, projectionMatrix=projection,
            renderer=bullet.ER_TINY_RENDERER,
            lightDirection=[-2, 4, 3],
            shadow=1,
            physicsClientId=self.client,
        )
        return Image.fromarray(np.asarray(rgba, dtype=np.uint8).reshape(540, 960, 4)).convert("RGB")

    def close(self):
        bullet.disconnect(physicsClientId=self.client)


if __name__ == "__main__":
    renderer = Renderer()
    renderer.set_angles([0, 0, 0, 0, 0, 0])
    renderer.image().save(ASSET_DIR / "zero_pose.png")
    renderer.close()
