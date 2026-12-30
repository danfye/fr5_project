"""Experiment 3 at the arm: where the sand box stands, which way the plate may go, and what a push measured.

Nothing here knows a session. Poses are joint angles in degrees; the box frame B and the plate are those of
:mod:`fr5lab.experiments.dynamics`. The arm is ``low`` while the tip of the plate is below the start height
over the box: from there it may only go up along the plate (:func:`lift`), never straight to another pose.
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5desk import calibration, kinematics
from fr5desk.calibration import PUSH, Box, Calibration
from fr5desk.station import Station
from fr5lab import frames, ft, ik
from fr5lab.experiments.dynamics import arm_path, measured, motion
from fr5lab.experiments.dynamics.arm_path import ArmPush, Place
from fr5lab.experiments.dynamics.presets import CASES, RAKES_DEG, PushCase, Sand, SandBox
from fr5lab.trajectory import SAMPLE_PERIOD_S

FORCES_CSV = "forces.csv"
COLUMNS = ("stroke_mm", "H_N", "V_N", "M_Nm")
LOW_MARGIN_M = 0.005            # below the start height by more than this counts as down in the box
AROUND_BOX_M = 0.020            # and this far beside it
LEAN_DEG = 0.1                  # the plate is held as in the push
HELD_DEG = 2.0                  # it is meant to be, when it is to be lifted out
TRAVEL_MARGIN_DEG = 3.0
CHECK_EVERY = 12                # points of the path between two collision checks, about 0.1 s
VERTICAL_DEG = 1.0
SHOWN_M = 0.040                 # the push distance the theory is worked out at
TOUCHED_M = 0.005               # the tip came this close to the sand: it may not be level any more
MORE_N = 10.0                   # on the way out the force may grow by this over what it was in the sand

HITS = "推沙时机械臂会碰到沙箱或自身"
IN_BOX = "推板还在沙箱里，请先抬出推板"
NOT_IN_BOX = "推板已经在沙箱上方，不用抬出"
ASKEW = "推板的方向与推沙时不同，不能沿板面抬出，请老师用示教器移出"
UNKNOWN = "推板还没有标定，不知道它的方向，不能沿板面抬出，请老师用示教器移出"
NO_FORCE = "力传感器没有数据"
TELL = "，请告诉老师"


# --- the box and the plate -------------------------------------------------------------------------

def sand_of(station: Station) -> Sand:
    return Sand(1e3 * float(station.get("dynamics.unit_weight_kn_m3")), float(station.get("dynamics.friction_deg")),
                float(station.get("dynamics.wall_friction_deg")))


def place_of(station: Station, sensor: Optional[Calibration]) -> Place:
    start = tuple(float(station.get(f"dynamics.{key}")) for key in ("start_x_mm", "start_y_mm", "sand_level_mm"))
    return Place(start, float(station.get("dynamics.push_deg")), sensor.frame.psi0_deg if sensor else 0.0,
                 float(station.get("ft_sensor.thickness_mm")))


def taught(q_deg: Sequence[float], psi0_deg: float, thickness_mm: float) -> Dict[str, float]:
    """The box's place in the station's settings, from the arm holding the vertical plate where a push begins, tip on the sand."""
    rotation = ft.sensor_rotation(q_deg, psi0_deg)
    if ft.tilt_deg(q_deg) > VERTICAL_DEG:
        raise ValueError(f"推板要竖直，现在倾斜了 {ft.tilt_deg(q_deg):.1f}°")
    points, _, _ = ik.flange(np.asarray(q_deg, dtype=float))
    tip = points[0] + (1e3 * CASES["d50_a90_v30"].plate.tip_to_sensor + thickness_mm) * rotation[:, 2]
    front = rotation[:, 0]
    return {"dynamics.start_x_mm": round(float(tip[0]), 1), "dynamics.start_y_mm": round(float(tip[1]), 1),
            "dynamics.sand_level_mm": round(float(tip[2]), 1),
            "dynamics.push_deg": round(float(np.degrees(np.arctan2(front[1], front[0]))), 2) + 0.0}


def _box(place: Place, low_m: Sequence[float], high_m: Sequence[float]) -> Box:
    low, high = np.asarray(low_m, dtype=float), np.asarray(high_m, dtype=float)
    return (frames.base_point_to_cad(place.to_base((low + high) / 2.0)), frames.BASE_TO_CAD @ place.axes, (high - low) / 2.0)


def _outline(box: SandBox) -> Tuple[np.ndarray, np.ndarray]:
    """Low and high corner of the box with its walls, in B."""
    wall = arm_path.WALL_THICKNESS_M
    return (np.array([-box.start - wall, -box.width / 2.0 - wall, -box.sand_depth - wall]),
            np.array([box.length - box.start + wall, box.width / 2.0 + wall, box.height - box.sand_depth]))


def block(place: Place, box: SandBox = SandBox()) -> Tuple[Box, ...]:
    """The box as one solid piece, for everything but the push itself."""
    return (_box(place, *_outline(box)),)


def _walls(place: Place, box: SandBox) -> Tuple[Box, ...]:
    (x0, y0, z0), (x1, y1, z1) = _outline(box)
    wall = arm_path.WALL_THICKNESS_M
    return (_box(place, (x0, y0, z0), (x0 + wall, y1, z1)), _box(place, (x1 - wall, y0, z0), (x1, y1, z1)),
            _box(place, (x0, y0, z0), (x1, y0 + wall, z1)), _box(place, (x0, y1 - wall, z0), (x1, y1, z1)))


# --- where the arm is ------------------------------------------------------------------------------

def low(q_deg: Sequence[float], place: Place, box: SandBox = SandBox()) -> bool:
    """The tip of the plate is in the box, or just over its walls, however the plate is held."""
    tip = arm_path.tips(CASES["d50_a90_v30"], place, np.asarray(q_deg, dtype=float))[0]
    corner, opposite = _outline(box)
    top = box.height - box.sand_depth + motion.ABOVE_WALL_M
    return bool((tip[:2] > corner[:2] - AROUND_BOX_M).all() and (tip[:2] < opposite[:2] + AROUND_BOX_M).all()
                and corner[2] < tip[2] < top - LOW_MARGIN_M)


def ready_to_read(q_deg: Sequence[float], case: PushCase, place: Place) -> bool:
    """The plate is held as in the push and is out of the box: its weight pulls as it will during the push."""
    return arm_path.lean_error_deg(case, place, q_deg) <= LEAN_DEG and not low(q_deg, place, case.box)


@lru_cache(maxsize=24)
def _start_pose(case: PushCase, place: Place) -> Optional[Tuple[float, ...]]:
    try:
        return tuple(arm_path.start_pose(case, place))
    except ValueError:
        return None


def at_start(q_deg: Sequence[float], case: PushCase, place: Place) -> bool:
    """The arm stands where the push begins. Asked for every status, so it must not work out the whole push."""
    start = _start_pose(case, place)
    return start is not None and calibration.at_pose(q_deg, start)


def left_the_sand_level(record_frames: Sequence[object], case: PushCase, place: Place) -> bool:
    """An interrupted push never got down to the sand; without data on the way it may have."""
    if not record_frames:
        return False
    tips = arm_path.tips(case, place, np.array([frame.value("jt_cur_pos") for frame in record_frames]))
    return bool(tips[:, 2].min() > TOUCHED_M)


# --- the push --------------------------------------------------------------------------------------

@lru_cache(maxsize=24)
def _planned(case: PushCase, place: Place) -> Tuple[Optional[ArmPush], str]:
    try:
        push = arm_path.push(case, place)
    except ValueError as error:
        return None, str(error)
    walls = _walls(place, case.box)
    poses = np.vstack([push.trajectory.q_deg[::CHECK_EVERY], push.trajectory.q_deg[-1:]])
    hit = any(calibration.touching(PUSH, q, place.psi0_deg, place.thickness_mm, walls) for q in poses)
    return push, HITS if hit else ""


def problem(case: PushCase, place: Place) -> str:
    """Why the arm cannot or must not do a push where the box stands; empty when it can."""
    return _planned(case, place)[1]


def planned(case: PushCase, place: Place) -> ArmPush:
    """The way of one push, checked; ValueError, for the students, when there is none."""
    push, why = _planned(case, place)
    if why or push is None:
        raise ValueError(why + TELL)
    return push


def travel_range_deg(cases: Sequence[PushCase], place: Place) -> Tuple[Tuple[float, float], ...]:
    """Joint angles of the pushes (of those that can be done), of the calibration and of experiment 2: where the arm may come from."""
    limits = calibration.travel_range_deg()
    ways = [push.trajectory.q_deg for push, why in (_planned(case, place) for case in cases) if push is not None and not why]
    if not ways:
        return limits
    return tuple((min(low_deg, float(column.min()) - TRAVEL_MARGIN_DEG), max(high_deg, float(column.max()) + TRAVEL_MARGIN_DEG))
                 for (low_deg, high_deg), column in zip(limits, np.vstack(ways).T))


def start_problem(q_deg: Sequence[float], case: PushCase, place: Place, travel_deg: Tuple[Tuple[float, float], ...]) -> Optional[str]:
    """Why the arm may not go to the start of a push from here."""
    if low(q_deg, place, case.box):
        return IN_BOX
    return calibration.path_problem(q_deg, planned(case, place).trajectory.q_deg[0], place.psi0_deg, place.thickness_mm,
                                    PUSH, block(place, case.box), travel_deg)


def held_case(q_deg: Sequence[float], place: Place) -> Optional[PushCase]:
    """A case with the rake the plate is held at now, None when it is held in another way."""
    by_rake = {case.rake_deg: case for case in CASES.values()}
    errors = {rake: arm_path.lean_error_deg(by_rake[rake], place, q_deg) for rake in RAKES_DEG}
    rake = min(errors, key=errors.get)
    return by_rake[rake] if errors[rake] <= HELD_DEG else None


def lift(q_deg: Sequence[float], place: Place) -> ArmPush:
    """Up along the plate from where the arm stands; ValueError when that is not the way out."""
    if not low(q_deg, place):
        raise ValueError(NOT_IN_BOX)
    case = held_case(q_deg, place)
    if case is None:
        raise ValueError(ASKEW)
    push = arm_path.lift(case, place, q_deg)
    walls = _walls(place, case.box)
    if any(calibration.touching(PUSH, q, place.psi0_deg, place.thickness_mm, walls) for q in push.trajectory.q_deg[::CHECK_EVERY]):
        raise ValueError(HITS + TELL)
    return push


Watch = Callable[[object], Optional[str]]


def _too_much(force_n: float, limit_n: float) -> Optional[str]:
    return f"推板受到的力超过了 {limit_n:g} N" if force_n > limit_n else None


def push_watch(sensor: Calibration, unloaded: Sequence[float], limit_n: float) -> Watch:
    """Looks at every frame of a push; the reason to stop once the force is over the limit or cannot be told.

    ``unloaded`` is the wrench in S the force is counted from.
    """
    zero = np.asarray(unloaded, dtype=float)

    def watch(frame: object) -> Optional[str]:
        if not frame.value("ft_sensor_active"):
            return NO_FORCE
        return _too_much(float(np.linalg.norm((sensor.wrench(frame.value("ft_sensor_raw_data")) - zero)[:3])), limit_n)

    return watch


def lift_watch(sensor: Calibration, live: Optional[Mapping[str, np.ndarray]], limit_n: float, gravity: float) -> Watch:
    """The same for the way out, which has to work with a sensor that has failed: then nothing is looked at.

    The force is counted from the teacher's unloaded plate, the zero of the push may be lost. Where the push was
    stopped for its force it is over the limit already: then only a force that grows further stops the arm.
    """
    def force(q_deg: Sequence[float], raw: Sequence[float]) -> float:
        return float(np.linalg.norm(sensor.fit.zero_change(q_deg, sensor.wrench(raw), gravity)[:3]))

    if live is not None:
        limit_n = max(limit_n, round(force(live["q_deg"], live["raw"]) + MORE_N))

    def watch(frame: object) -> Optional[str]:
        if not frame.value("ft_sensor_active"):
            return None
        return _too_much(force(frame.value("jt_cur_pos"), frame.value("ft_sensor_raw_data")), limit_n)

    return watch


# --- what a push measured --------------------------------------------------------------------------

def forces(sensor: Calibration, raw: np.ndarray, unloaded: Sequence[float], rake_deg: float) -> np.ndarray:
    """H, V, M (N, 3) of raw readings against the unloaded wrench in S."""
    wrenches = np.array([sensor.wrench(row) for row in np.atleast_2d(raw)])
    return measured.push_forces(wrenches - np.asarray(unloaded, dtype=float), rake_deg)


def strokes_mm(q_deg: np.ndarray, case: PushCase, place: Place) -> np.ndarray:
    """How far the tip has gone in the push direction, NaN while it is not at depth."""
    tips = arm_path.tips(case, place, np.atleast_2d(q_deg))
    return np.where(tips[:, 2] < -case.depth + measured.AT_DEPTH_M, 1e3 * tips[:, 0], np.nan)


def evaluate(record_frames: Sequence[object], case: PushCase, place: Place, sensor: Calibration,
             unloaded: Sequence[float]) -> measured.MeasuredPush:
    """The result of a finished push from the frames recorded on the way; ValueError when they do not hold one."""
    if not record_frames or not all(frame.value("ft_sensor_active") for frame in record_frames):
        raise ValueError("推沙时" + NO_FORCE)
    first = record_frames[0].controller_time
    times = np.array([(frame.controller_time - first).total_seconds() for frame in record_frames])
    q = np.array([frame.value("jt_cur_pos") for frame in record_frames])
    wrenches = np.array([sensor.wrench(frame.value("ft_sensor_raw_data")) for frame in record_frames])
    return measured.evaluate(case, place, times, q, wrenches - np.asarray(unloaded, dtype=float))


def save_forces(path: Path, push: measured.MeasuredPush) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for index, stroke in enumerate(push.stroke):
            writer.writerow([f"{1e3 * stroke:.1f}", *(f"{push.curves[key][index]:.4f}" for key in measured.QUANTITIES)])


def read_forces(path: Path) -> Dict[str, np.ndarray]:
    table = np.loadtxt(path, delimiter=",", skiprows=1, ndmin=2)
    return {"stroke_mm": table[:, 0], **{key: table[:, k + 1] for k, key in enumerate(measured.QUANTITIES)}}


# --- the 3D view -----------------------------------------------------------------------------------

def _pose_matrix(rotation: np.ndarray, point_mm: Sequence[float]) -> np.ndarray:
    placed = np.eye(4)
    placed[:3, :3], placed[:3, 3] = frames.BASE_TO_CAD @ rotation, frames.base_point_to_cad(point_mm)
    return placed


def scene(place: Place) -> Dict[str, object]:
    """The box, its sand and the push plate for the 3D view: sizes in m, matrices column by column (CAD)."""
    case, zero = CASES["d50_a90_v30"], [0.0] * 6
    rotation = ft.sensor_rotation(zero, place.psi0_deg)
    points, _, _ = ik.flange(np.zeros(6))
    sensor_frame = _pose_matrix(rotation, points[0] + place.thickness_mm * rotation[:, 2])
    carrier = np.array(kinematics.pose_matrices(zero)[-1]).reshape(4, 4).T
    plate, box = case.plate, case.box
    return {
        "poses": _poses(place), "matrix": _columns(np.linalg.inv(carrier) @ sensor_frame),
        "plate": {"width": plate.width, "length": plate.tip_to_sensor, "thickness": plate.thickness, "fold": plate.fold},
        "box": {"matrix": _columns(_pose_matrix(place.axes, place.start_mm)), "length": box.length, "width": box.width,
                "height": box.height, "sand_depth": box.sand_depth, "start": box.start, "wall": arm_path.WALL_THICKNESS_M},
    }


@lru_cache(maxsize=4)
def _poses(place: Place) -> Dict[str, Dict[str, object]]:
    """For every depth and rake the arm where a push begins and SHOWN_M along it; none where it cannot get."""
    result = {}
    for case in CASES.values():
        key = f"{round(1e3 * case.depth)} {round(case.rake_deg)}"
        if key in result:
            continue
        try:
            above = arm_path.start_pose(case, place)
            point = arm_path.flange_points(case, place, np.array([SHOWN_M]), np.array([-case.depth]))[0]
            inside = ik.solve(point, arm_path.flange_axes(case, place), above)
        except ValueError:
            continue
        result[key] = {"above": kinematics.pose_matrices(above), "inside": kinematics.pose_matrices(inside)}
    return result


def _columns(matrix: np.ndarray) -> List[float]:
    return [round(float(value), 9) + 0.0 for value in matrix.T.reshape(-1)]


def push_poses(case: PushCase, place: Place, at_mm: Sequence[float]) -> np.ndarray:
    """Joint angles (N, 6) at given push distances."""
    push = planned(case, place)
    pushing = push.path.phase == motion.PUSH
    x, q = 1e3 * push.path.x[pushing], push.trajectory.q_deg[pushing]
    keep = np.concatenate([[True], np.diff(x) > 1e-9])
    return np.column_stack([np.interp(at_mm, x[keep], q[keep, joint]) for joint in range(q.shape[1])])


@lru_cache(maxsize=8)
def duration_s(depth: float, rake_deg: float, speed: float) -> float:
    """How long a push takes with the way down and out; the sand makes no difference to it."""
    case = next(case for case in CASES.values() if (case.depth, case.rake_deg, case.speed) == (depth, rake_deg, speed))
    return SAMPLE_PERIOD_S * (len(motion.arm_tip_path(case).x) - 1)


def as_place(data: Mapping[str, object]) -> Place:
    """The place a run was made at, as it was stored with it."""
    return Place(tuple(float(value) for value in data["start_mm"]), float(data["push_deg"]), float(data["psi0_deg"]),
                 float(data["thickness_mm"]))
