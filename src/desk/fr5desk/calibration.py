"""The teacher's calibration of the force sensor, and which calibration is in use.

What a teacher does once a term in maintenance mode (docs/hardware/六维力传感器标定规程.md section 3), for
each of the two plates (:data:`ATTACHMENTS`): with the plate mounted and no weights the arm goes through
ten poses (:data:`POSES`), one reading in each; back in the measuring pose one kilogram hangs in the hole.
From these come the axes and sign of the raw channel, the zero, and the mass and centroid of the plate
(:meth:`Procedure.evaluate`). Results live in ``<work>/<folder of the plate>/<YYYYMMDD-HHMMSS>/calibration.json``;
``current.json`` beside them names the one in use. The scale factors students found with the perforated plate
are added to its calibration when the teacher accepts them.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5desk import config, kinematics
from fr5desk.records import write_json
from fr5desk.sensing import Reading
from fr5lab import frames, ft
from fr5lab.experiments.kinematics import presets as kinematics_presets
from fr5lab.experiments.dynamics.presets import Plate
from fr5lab.experiments.statics.calibration import ZERO_FORCE_N
from fr5lab.experiments.statics.presets import AT_POSE_DEG, MEASURE_POSE_DEG, PLATE_EDGE_MM
from fr5lab.model import forward_kinematics
from fr5lab.tolerance import within
from fr5lab.trajectory import JointTrajectory

SCHEMA = "fr5desk.calibration/1"
CURRENT = "current.json"
TOO_FAR = "机械臂离要去的位置太远，请老师先用示教器把它移到附近"
BLOCKED = "从现在的位置直接移过去会发生碰撞，请老师先用示教器调整机械臂的位置"
STILL_LOADED_N = 0.6    # no motion with more than this on the plate; the lightest weight is 0.98 N
LOADED = "板上可能还挂着砝码，请全部取下再移动"
NO_SENSOR_DATA = "传感器没有数据，不能确认砝码已取下"

SIGN_KEY, SIGN_G = "weight", 1000
CLEARANCE_M = 0.010             # each of plate and arm grows by this; plate and arm by half of it against what stands around
PATH_STEP_DEG = 2.0
CARRIES_PLATE = "child7"        # the last part of the arm, on whose end face the sensor sits

# Acceptance limits (section 3.7).
TURN_DEG, TURN_ERROR_DEG = 90.0, 10.0
FLANGE_ERROR_DEG = 0.1
LOAD_ERROR_N, CROSSTALK_N = 0.15, 0.1
DRIFT_N, DRIFT_NM = 0.1, 0.01
FORCE_STD_N, MOMENT_STD_NM = 0.1, 0.01
RESIDUAL_N, RESIDUAL_NM = 0.2, 0.02
MASS_STD_G, CENTROID_STD_MM, MASS_RATIO = 5.0, 1.0, 0.01
CONDITION = 5.0
# A scale factor further from 1 than this is a fault, not something to correct.
SCALE_LIMIT = 0.05


# A box in space: its centre and its axes (columns) in the CAD frame, and half its size, m.
Box = Tuple[np.ndarray, np.ndarray, np.ndarray]


@dataclass(frozen=True)
class Attachment:
    """A plate on the sensor; a sensor calibration holds for the one it was made with."""

    key: str
    name: str
    folder: str                     # of its calibrations
    room_mm: Tuple[Tuple[Tuple[float, float, float], Tuple[float, float, float]], ...]    # boxes it fits in: low and high corner in S
    hole: str                       # where the weight hangs that shows the sign
    level: str                      # what it looks like in the measuring pose
    missing: str


_HALF_EDGE_MM, _PUSH = PLATE_EDGE_MM / 2.0, Plate()
HOLES = Attachment("holes", "开孔板", "calibration",
                   (((-_HALF_EDGE_MM, -_HALF_EDGE_MM, 0.0), (_HALF_EDGE_MM, _HALF_EDGE_MM, 42.0)),),
                   "中心孔", "板面水平", "传感器还没有标定，请联系教师")
# The front face goes through the sensor axis; the end that is screwed on is bent back from it.
_HALF_WIDTH_MM, _THICK_MM = 500.0 * _PUSH.width, 1e3 * _PUSH.thickness
PUSH = Attachment("push", "推板", "calibration_push",
                  (((-_THICK_MM, -_HALF_WIDTH_MM, 0.0), (0.0, _HALF_WIDTH_MM, 1e3 * _PUSH.tip_to_sensor)),
                   ((-1e3 * _PUSH.fold, -_HALF_WIDTH_MM, 0.0), (5.0, _HALF_WIDTH_MM, 15.0))),
                  "挂孔", "推板竖直", "装上推板后传感器还没有标定，请联系教师")
ATTACHMENTS = {item.key: item for item in (HOLES, PUSH)}


@dataclass(frozen=True)
class Pose:
    key: str
    q_deg: Tuple[float, ...]
    tilt: str                       # empty for the measuring pose

    def title(self, attachment: Attachment) -> str:
        return self.tilt or attachment.level + ("，复查" if self.key == "P10" else "")


def _poses() -> Tuple[Pose, ...]:
    """The measuring pose; J6 at four angles with the plate tilted by 45° and by 90°; the measuring pose again."""
    level = MEASURE_POSE_DEG

    def turned(q5: float, q6: float) -> Tuple[float, ...]:
        return (*level[:4], level[4] + q5, q6)

    tilted = [Pose(f"P{index}", turned(45.0, q6), f"倾斜 45°，J6 = {q6:g}°".replace("-", "−"))
              for index, q6 in enumerate((-135.0, -45.0, 45.0, 135.0), start=2)]
    upright = [Pose(f"P{index}", turned(90.0, q6), f"倾斜 90°，J6 = {q6:g}°".replace("-", "−"))
               for index, q6 in enumerate((135.0, 45.0, -45.0, -135.0), start=6)]
    return (Pose("P1", level, ""), *tilted, *upright, Pose("P10", level, ""))


POSES = _poses()
POSE = {pose.key: pose for pose in POSES}
UPRIGHT = ("P9", "P8", "P7", "P6")      # by increasing angle of J6
KEYS = (*POSE, SIGN_KEY)


# --- moving with the plate on ----------------------------------------------------------------------

def travel_range_deg() -> Tuple[Tuple[float, float], ...]:
    """Joint angles of every pose here and of every condition of experiment 2, where the arm may come from."""
    margin = 0.5
    angles = np.array([pose.q_deg for pose in POSES])
    return tuple((min(low, float(column.min()) - margin), max(high, float(column.max()) + margin))
                 for (low, high), column in zip(kinematics_presets.travel_range_deg(), angles.T))


def at_pose(q_deg: Sequence[float], pose_deg: Sequence[float]) -> bool:
    return bool(np.abs(np.asarray(q_deg, dtype=float) - np.asarray(pose_deg)).max() <= AT_POSE_DEG)


def standing(pose_deg: Sequence[float]) -> JointTrajectory:
    """The pose as the one-point trajectory the motion layer moves to."""
    zeros = np.zeros((1, 6))
    return JointTrajectory(np.array([pose_deg], dtype=float), zeros, zeros)


def _plate_boxes(attachment: Attachment, q_deg: Sequence[float], psi0_deg: Optional[float], thickness_mm: float) -> List[Box]:
    rotation = ft.sensor_rotation(q_deg, psi0_deg or 0.0)
    origin = forward_kinematics(q_deg).point("flange") + rotation[:, 2] * thickness_mm
    boxes = []
    for corners in attachment.room_mm:
        low, high = np.array(corners)
        if psi0_deg is None:
            reach = float(np.hypot(*np.maximum(np.abs(low), np.abs(high))[:2]))
            low[:2], high[:2] = -reach, reach
        boxes.append((frames.base_point_to_cad(origin + rotation @ (low + high) / 2.0), frames.BASE_TO_CAD @ rotation,
                      (high - low) / 2000.0))
    return boxes


def touching(attachment: Attachment, q_deg: Sequence[float], psi0_deg: Optional[float] = None,
             thickness_mm: float = ft.THICKNESS_MM, around: Sequence[Box] = ()) -> bool:
    """Whether arm, plate and the boxes ``around`` them come too close to each other in a pose.

    ``psi0_deg`` is how the plate is turned on the flange; without it there has to be room for any angle.
    """
    checker, overlap = kinematics.collision_checker(), kinematics.sim_kinematics.obb_overlaps
    plate, links = _plate_boxes(attachment, q_deg, psi0_deg, thickness_mm), checker.boxes(list(q_deg))
    return any(item["name"] != CARRIES_PLATE and overlap(part, link, CLEARANCE_M)
               for item, link in zip(checker.items, links) for part in plate) \
        or any(overlap(part, box, CLEARANCE_M / 2.0) for box in around for part in (*plate, *links)) \
        or bool(checker.check(list(q_deg)))


def path_problem(start_deg: Sequence[float], target_deg: Sequence[float], psi0_deg: Optional[float] = None,
                 thickness_mm: float = ft.THICKNESS_MM, attachment: Attachment = HOLES, around: Sequence[Box] = (),
                 travel_deg: Optional[Tuple[Tuple[float, float], ...]] = None) -> Optional[str]:
    """Why the arm may not go straight (joint by joint, all at once) from one pose to the other, with the plate on."""
    start, target = np.asarray(start_deg, dtype=float), np.asarray(target_deg, dtype=float)
    if not all(low <= value <= high for value, (low, high) in zip(start, travel_deg or travel_range_deg())):
        return TOO_FAR
    count = int(np.abs(target - start).max() / PATH_STEP_DEG) + 2
    if any(touching(attachment, q, psi0_deg, thickness_mm, around) for q in np.linspace(start, target, count)):
        return BLOCKED
    return None


# --- the calibration in use ------------------------------------------------------------------------

@dataclass(frozen=True)
class Calibration:
    """One stored calibration; ``scale`` divides the load read from the sensor (1 until students' values are accepted)."""

    name: str
    created_at: str
    frame: ft.SensorFrame
    fit: ft.PlateFit
    scale: Tuple[float, float, float]           # force, Mx, My
    data: Mapping[str, object]

    @property
    def attachment(self) -> Attachment:
        return ATTACHMENTS[str(self.data.get("attachment", HOLES.key))]

    def wrench(self, raw: Sequence[float]) -> np.ndarray:
        """A raw reading in S, zero and plate included, without the scale factors."""
        return self.frame.to_sensor(np.asarray(raw, dtype=float))

    @property
    def origin(self) -> str:
        """The teacher's calibration this one is, or got its scale factors on top of."""
        return str(self.data.get("based_on") or self.name)

    @property
    def corrected(self) -> bool:
        return self.scale != (1.0, 1.0, 1.0)

    def load(self, live: Mapping[str, np.ndarray], zero: Mapping[str, object], gravity: float) -> np.ndarray:
        """What pulls on the plate now, in S: the live reading against the unloaded one, taken in any pose."""
        change = self.fit.weight(live["q_deg"], gravity) - self.fit.weight(zero["q_deg"], gravity)
        return self.wrench(live["raw"]) - np.asarray(zero["wrench"], dtype=float) - change

    def days(self, now: Optional[datetime] = None) -> int:
        return ((now or datetime.now()) - datetime.fromisoformat(self.created_at)).days


def _load(directory: Path) -> Calibration:
    data = json.loads((directory / "calibration.json").read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise ValueError(f"{directory.name}/calibration.json 不是传感器标定文件")
    if bool(data.get("demo")) != config.demo():
        raise ValueError(f"{directory.name} 是演示用的标定" if data.get("demo") else "演示不能使用真实的标定")
    scale = data.get("scale") or {}
    return Calibration(directory.name, data["created_at"], ft.SensorFrame(**data["frame"]), ft.PlateFit.from_dict(data["fit"]),
                       tuple(float(scale.get(key, 1.0)) for key in ("force", "mx", "my")), data)


def current(root: Path) -> Optional[Calibration]:
    """The calibration in use, None before the first; ValueError when its file cannot be used."""
    try:
        name = str(json.loads((root / CURRENT).read_text(encoding="utf-8"))["name"])
        return _load(root / name)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(f"传感器的标定文件读不出来：{error}") from error


def problem(calibration: Optional[Calibration], valid_days: float, sensor_config: Optional[Sequence[int]] = None,
            attachment: Attachment = HOLES) -> Optional[str]:
    """Why students may not measure with it; ``sensor_config`` is what the controller has now, None before it was asked."""
    if calibration is None:
        return attachment.missing
    if sensor_config is not None and list(sensor_config) != list(calibration.data["sensor_config"]):
        return "控制器中的传感器设置与标定时不同，请联系教师" if sensor_config else "读不出控制器中的传感器设置，请联系教师"
    if calibration.days() > valid_days:
        return "传感器的标定已经过期，请联系教师"
    return None


def _store(root: Path, data: Dict[str, object]) -> Calibration:
    """A new calibration directory, made the current one; earlier ones stay."""
    stamp = datetime.now()
    directory = root / f"{stamp:%Y%m%d-%H%M%S}"
    suffix = 1
    while directory.exists():
        suffix += 1
        directory = root / f"{stamp:%Y%m%d-%H%M%S}-{suffix}"
    write_json(directory / "calibration.json", {**data, "demo": config.demo()})
    write_json(root / CURRENT, {"name": directory.name, "set_at": stamp.isoformat(timespec="seconds")})
    return _load(directory)


# --- the teacher's procedure -----------------------------------------------------------------------

def _row(label: str, value: float, limit: float, unit: str, nominal: float = 0.0) -> Dict[str, object]:
    return {"label": label, "value": float(value), "nominal": nominal, "threshold": float(limit), "unit": unit,
            "passed": within(value - nominal, limit)}


class Procedure:
    """One run through the poses; kept in memory until it is stored."""

    def __init__(self, station, commit: str, sensor_config: Sequence[int], previous: Optional[Calibration] = None,
                 attachment: Attachment = HOLES):
        self.attachment = attachment
        self.gravity = float(station.get("statics.g_m_s2"))
        self.thickness_mm = float(station.get("ft_sensor.thickness_mm"))
        self.weight_kg = (SIGN_G + float(station.get("statics.hook_mass_g"))) / 1000.0
        self.station_id, self.commit, self.sensor_config = station.id, commit, list(sensor_config)
        self.previous = previous
        self.started = f"{datetime.now():%Y%m%d-%H%M%S}"
        self.readings: Dict[str, Reading] = {}
        self.result: Optional[Dict[str, object]] = None
        self.error = ""

    @property
    def next_key(self) -> Optional[str]:
        return next((key for key in KEYS if key not in self.readings), None)

    @staticmethod
    def pose_of(key: str) -> Pose:
        if key not in KEYS:
            raise ValueError(f"没有标定位形 {key}")
        return POSE["P10" if key == SIGN_KEY else key]

    def add(self, key: str, reading: Reading) -> None:
        self.pose_of(key)
        self.readings[key] = reading
        if key == "P10":
            self.readings.pop(SIGN_KEY, None)       # it was compared with the old one
        self.result, self.error = None, ""
        if self.next_key is None:
            try:
                self.result = self._evaluate()
            except ValueError as error:
                self.error = str(error)

    def still_loaded(self, live: Optional[Mapping[str, np.ndarray]]) -> Optional[str]:
        """Why the arm may not leave the pose it stands in: the load is not that of the reading without weights there."""
        if live is None:
            return NO_SENSOR_DATA
        for key, reading in list(self.readings.items()):
            if key != SIGN_KEY and at_pose(live["q_deg"], POSE[key].q_deg) \
                    and float(np.linalg.norm((live["raw"] - np.array(reading.raw))[:3])) > STILL_LOADED_N:
                return LOADED
        return None

    def _doubt(self) -> str:
        """A hint when the first reading is far from what the calibration before would give without weights."""
        first = self.readings.get("P1")
        if first is None or self.previous is None:
            return ""
        change = self.previous.fit.zero_change(first.q_deg, self.previous.wrench(first.raw), self.gravity)
        moved = float(np.linalg.norm(change[:3]))
        return "" if moved <= ZERO_FORCE_N else f"第一个读数与上次的标定相差 {moved:.1f} N"

    def drop_last(self) -> None:
        """Forget the latest reading, to take it again."""
        if self.readings:
            self.readings.popitem()
        self.result, self.error = None, ""

    def _evaluate(self) -> Dict[str, object]:
        raw = {key: np.array(reading.raw) for key, reading in self.readings.items()}
        steps = ft.turning_steps_deg([raw[key] for key in UPRIGHT])
        flipped = float(np.mean(steps)) > 0
        turning = max(abs(abs(step) - TURN_DEG) if (step > 0) == flipped else 180.0 for step in steps)
        frame = ft.SensorFrame(flipped=flipped, sign=1, thickness_mm=self.thickness_mm)
        if frame.to_sensor(raw[SIGN_KEY] - raw["P10"])[2] < 0:
            frame = replace(frame, sign=-1)
        load = frame.to_sensor(raw[SIGN_KEY] - raw["P10"])
        fitted = [pose for pose in POSES if pose.key != "P10"]
        angles = [self.readings[pose.key].q_deg for pose in fitted]
        fit = ft.fit_plate(angles, [frame.to_sensor(raw[pose.key]) for pose in fitted], self.gravity)
        if self.attachment is PUSH and fit.centroid_mm[0] > 0:
            raise ValueError("推板装反了：贴着沙推的一面应朝向传感器的 +x 方向")
        frame = replace(frame, psi0_deg=fit.psi0_deg)
        flange = max(ft.angle_between_deg(ft.rotation_from_rpy(*self.readings[pose.key].flange[3:]),
                                          ft.flange_rotation(self.readings[pose.key].q_deg)) for pose in POSES)
        drift = np.abs(raw["P10"] - raw["P1"])
        residuals = np.abs(np.array(fit.residuals))
        weight = self.weight_kg * self.gravity
        rows = [
            {"label": "控制器中的传感器型号", "value": "、".join(map(str, self.sensor_config[:2])), "nominal": None, "threshold": None,
             "unit": "", "passed": len(self.sensor_config) > 1 and self.sensor_config[0] in ft.VENDOR_CODES
             and self.sensor_config[1] == 0},
            _row("J6 每转 90°，水平力转过的角度与 90° 之差", turning, TURN_ERROR_DEG, "°"),
            _row("法兰姿态的计算值与控制器给出的值之差", flange, FLANGE_ERROR_DEG, "°"),
            _row(f"{self.attachment.hole}挂 {self.weight_kg:g} kg 时的 Fz", load[2], max(LOAD_ERROR_N, 0.01 * weight), "N", weight),
            _row("同时 Fx、Fy 的最大读数", np.abs(load[:2]).max(), max(CROSSTALK_N, 0.01 * weight), "N"),
            _row(f"两次{self.attachment.level}时读数之差（力）", drift[:3].max(), DRIFT_N, "N"),
            _row(f"两次{self.attachment.level}时读数之差（力矩）", drift[3:].max(), DRIFT_NM, "N·m"),
            _row("拟合后剩余误差的标准差（力）", fit.force_std, FORCE_STD_N, "N"),
            _row("拟合后剩余误差的标准差（力矩）", fit.moment_std, MOMENT_STD_NM, "N·m"),
            _row("单个读数的最大剩余误差（力）", residuals[:, :3].max(), RESIDUAL_N, "N"),
            _row("单个读数的最大剩余误差（力矩）", residuals[:, 3:].max(), RESIDUAL_NM, "N·m"),
            _row("板质量的标准差", 1000 * fit.mass_std_kg, MASS_STD_G, "g"),
            _row("板质心坐标的标准差", max(fit.centroid_std_mm), CENTROID_STD_MM, "mm"),
            _row("由水平力与竖直力求得的板质量之比", fit.horizontal_mass_kg / fit.mass_kg, MASS_RATIO, "", 1.0),
            _row("方程组的条件数", fit.moment_condition, CONDITION, ""),
        ]
        return {"frame": frame, "fit": fit, "rows": rows, "passed": all(row["passed"] for row in rows)}

    def store(self, root: Path) -> Calibration:
        if self.result is None:
            raise ValueError(self.error or "读数还没有测完")
        if not self.result["passed"]:
            raise ValueError("有不合格的项目，不能采用；请查明原因后重测")
        return _store(root, {
            "schema": SCHEMA, "attachment": self.attachment.key, "created_at": datetime.now().isoformat(timespec="seconds"),
            "software_commit": self.commit, "station": self.station_id, "gravity": self.gravity, "weight_kg": self.weight_kg, "sensor_config": self.sensor_config,
            "frame": self.result["frame"].as_dict(), "fit": self.result["fit"].as_dict(), "scale": None,
            "checks": self.result["rows"], "readings": {key: reading.as_dict() for key, reading in self.readings.items()},
        })

    def payload(self) -> Dict[str, object]:
        fit = self.result["fit"] if self.result else None
        return {
            "attachment": self.attachment.key, "name": self.attachment.name,
            "sensor_config": self.sensor_config, "next": self.next_key, "error": self.error, "doubt": self._doubt(),
            "steps": [{"key": key, "title": POSE[key].title(self.attachment) if key in POSE
                       else f"{self.attachment.level}，{self.attachment.hole}挂 {SIGN_G / 1000:g} kg",
                       "raw": list(self.readings[key].raw) if key in self.readings else None} for key in KEYS],
            "rows": self.result["rows"] if self.result else None,
            "passed": self.result["passed"] if self.result else None,
            "plate": None if fit is None else {"mass_g": 1000 * fit.mass_kg, "centroid_mm": list(fit.centroid_mm),
                                               "psi0_deg": fit.psi0_deg, "force_zero": list(fit.force_zero),
                                               "moment_zero": list(fit.moment_zero)},
        }


# --- the students' scale factors -------------------------------------------------------------------

def acceptable(findings: Sequence[Mapping[str, object]]) -> bool:
    """Everything is within its limit except perhaps the scale factors themselves, and those are near 1."""
    scales = [row for row in findings if str(row["key"]).endswith("_scale")]
    return len(scales) == 3 and all(abs(float(row["value"]) - 1) <= SCALE_LIMIT for row in scales) \
        and all(row["passed"] for row in findings if row not in scales)


def with_scale(root: Path, base: Calibration, scale: Mapping[str, float], source: Mapping[str, object]) -> Calibration:
    """The calibration in use with scale factors students measured; its age stays that of the teacher's readings."""
    if not all(math.isfinite(float(value)) and abs(float(value) - 1) <= SCALE_LIMIT for value in scale.values()):
        raise ValueError("比例系数与 1 相差太大，请检查传感器和砝码")
    return _store(root, {**base.data, "scale": {**{key: float(scale[key]) for key in ("force", "mx", "my")}, **source},
                         "based_on": base.origin})


def summary(calibration: Optional[Calibration], valid_days: float) -> Optional[Dict[str, object]]:
    if calibration is None:
        return None
    return {"name": calibration.name, "date": calibration.created_at[:10], "days_left": int(valid_days) - calibration.days(),
            "mass_g": 1000 * calibration.fit.mass_kg, "corrected": calibration.corrected,
            "scale": dict(zip(("force", "mx", "my"), calibration.scale)),
            "source": (calibration.data.get("scale") or {}).get("students")}
