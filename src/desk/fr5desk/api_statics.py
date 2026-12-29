"""Routes only experiment 1 has: the measuring pose, readings of the force sensor and its calibration.

``/api/e1/…`` is for the students; ``/api/maintenance/calibration/…`` for the teacher, who has to be in
maintenance mode. A reading is taken in the background: the route answers 202 and the state that is
pushed at the end has the result.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

from aiohttp import web

from fr5desk import calibration, config, statics
from fr5desk.desk import DeskApp, at_arm_step, body_of, desk_of, need_session, not_moving, ok, reply
from fr5desk.records import Session
from fr5desk.station import load as load_station
from fr5lab.experiments.statics.presets import AT_POSE_DEG, MEASURE_POSE_DEG

routes = web.RouteTableDef()


def _working(desk: DeskApp, step: Optional[str] = None) -> Session:
    session = need_session(desk)
    if session.experiment != "e1":
        raise ValueError(f"现在做的是{config.EXPERIMENT_NAMES[session.experiment]}")
    if step is not None:
        desk.require(step)
        if desk.current_step != step:
            raise ValueError("请先回到这一步")
    return session


async def _arm(desk: DeskApp, pose_deg: Sequence[float], run_dir: Path, session: Optional[Session], epoch: int) -> None:
    """Make the arm ready to move to a pose while the button is held, with the plate on it."""
    at_arm_step(desk)
    not_moving(desk)
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    desk.may_arm()
    here = desk.status()["q_deg"]
    if here is None:
        raise ValueError("没有实时数据，不能移动机械臂")
    # How the plate is turned is what the teacher is about to find.
    placed = desk.plate() if desk.procedure is None else {"psi0_deg": None, "thickness_mm": desk.procedure.thickness_mm}

    def problem(q_deg: Sequence[float]) -> Optional[str]:
        return desk.loaded() or calibration.path_problem(q_deg, pose_deg, **placed)

    refused = await asyncio.to_thread(problem, here)
    if refused:
        raise ValueError(refused)
    # Asked again when the button is pressed: weights may have been hung since, or the arm moved by hand.
    await asyncio.to_thread(desk.motion.arm, "start", calibration.standing(pose_deg), run_dir,
                            desk.run_finished_callback(session, session.fingerprint if session else None), epoch,
                            travel_range_deg=calibration.travel_range_deg(), arrive_within_deg=AT_POSE_DEG, may_move=problem)


def _next(folder: Path, name: str) -> Path:
    """``<folder>/<number>_<name>``, numbered in the order things were taken."""
    count = sum(1 for _ in folder.glob("[0-9]*")) if folder.is_dir() else 0
    return folder / f"{count + 1:03d}_{name}"


# --- students ----------------------------------------------------------------------------------

@routes.post("/api/e1/real/arm")
async def arm(request: web.Request) -> web.Response:
    desk = desk_of(request)
    epoch = desk.motion.arm_epoch    # a disarm or disconnect from here on cancels this arming
    session = _working(desk)
    await _arm(desk, MEASURE_POSE_DEG, _next(session.directory / "calibration" / "moves", "measure"), session, epoch)
    session.event("armed", phase="start")
    desk.note("准备移到测量位形")
    return ok(desk)


@routes.post("/api/e1/reading")
async def reading(request: web.Request) -> web.Response:
    """One reading of the calibration or of the measurement, whichever step the page is on."""
    desk = desk_of(request)
    key = str((await body_of(request)).get("key", ""))
    session = _working(desk)
    at_arm_step(desk)
    used, station = desk.calibration, desk.station
    if desk.current_step == "calibration":
        statics.calibration_ready(session, station, used, key)
        folder = session.directory / "calibration" / "readings"

        def store(taken) -> None:
            statics.add_calibration(session, station, key, taken, used)
    else:
        statics.measure_ready(session, station, used, key)
        folder = session.condition_dir() / "real"

        def store(taken) -> None:
            statics.add_measurement(session, station, key, taken, used)
    desk.start_reading(key, _next(folder, f"{key}.csv"), store)
    return ok(desk, status=202)


@routes.post("/api/{who:e1|maintenance/calibration}/reading/cancel")
async def cancel(request: web.Request) -> web.Response:
    desk = desk_of(request)
    await desk.stop_reading()
    return ok(desk)


@routes.post("/api/e1/calibration/clear")
async def clear(request: web.Request) -> web.Response:
    desk = desk_of(request)
    session = _working(desk, "calibration")
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    statics.clear_calibration(session, str((await body_of(request)).get("group", "")))
    return ok(desk)


@routes.post("/api/e1/calibration/answers")
async def answers(request: web.Request) -> web.Response:
    desk = desk_of(request)
    session = _working(desk, "calibration")
    statics.submit_calibration(session, desk.station, dict((await body_of(request)).get("values") or {}))
    return ok(desk)


# --- the teacher -------------------------------------------------------------------------------

def _teacher(request: web.Request, begun: bool = True) -> DeskApp:
    desk = desk_of(request)
    if not desk.maintenance:
        raise ValueError("请先进入维护模式")
    if begun and desk.procedure is None:
        raise ValueError("请先开始标定")
    return desk


@routes.get("/api/maintenance/calibration")
async def overview(request: web.Request) -> web.Response:
    """The calibration in use and what students measured lately."""
    desk = desk_of(request)
    station = load_station(desk.station.path)
    results = await asyncio.to_thread(statics.student_results, desk.sessions_root, station)
    current = desk.calibration
    for item in results:
        item["acceptable"] = calibration.acceptable(item["findings"])
        item["used"] = bool(current and (current.data.get("scale") or {}).get("session") == item["session"])
        item["current"] = bool(current and item["teacher"] == current.origin)
    return reply({"current": calibration.summary(current, float(station.get("ft_sensor.calibration_valid_days"))),
                  "error": desk.calibration_error, "students": results})


@routes.post("/api/maintenance/calibration/begin")
async def begin(request: web.Request) -> web.Response:
    desk = _teacher(request, begun=False)
    not_moving(desk)
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    if not desk.real.get("connected"):
        raise ValueError("机械臂未连接，请先点「连接机械臂」")
    found = await asyncio.to_thread(desk.motion.sensor_config)
    _teacher(request, begun=False)      # still, after the wait
    desk.procedure = calibration.Procedure(load_station(desk.station.path), desk.commit, found, desk.calibration)
    desk.note("开始标定传感器")
    return ok(desk)


@routes.post("/api/maintenance/calibration/arm")
async def arm_pose(request: web.Request) -> web.Response:
    epoch = desk_of(request).motion.arm_epoch
    desk = _teacher(request)
    pose = desk.procedure.pose_of(desk.procedure.next_key or "P10")
    await _arm(desk, pose.q_deg, _next(desk.calibrations_root / "moves", f"{datetime.now():%Y%m%d-%H%M%S}"), None, epoch)
    desk.note(f"准备移到 {pose.title}")
    return ok(desk)


@routes.post("/api/maintenance/calibration/reading")
async def teacher_reading(request: web.Request) -> web.Response:
    """The next reading of the procedure."""
    desk = _teacher(request)
    procedure, key = desk.procedure, desk.procedure.next_key
    if key is None:
        raise ValueError("读数已经全部测完")
    folder = desk.calibrations_root / "readings" / procedure.started
    desk.start_reading(key, _next(folder, f"{key}.csv"), lambda taken: procedure.add(key, taken))
    return ok(desk, status=202)


@routes.post("/api/maintenance/calibration/back")
async def back(request: web.Request) -> web.Response:
    """Take the last reading again."""
    desk = _teacher(request)
    not_moving(desk)
    if desk.busy:
        raise ValueError(f"正在{desk.busy}，请稍候")
    desk.procedure.drop_last()
    return ok(desk)


@routes.post("/api/maintenance/calibration/store")
async def store_procedure(request: web.Request) -> web.Response:
    desk = _teacher(request)
    await asyncio.to_thread(desk.procedure.store, desk.calibrations_root)
    desk.use_calibration()
    desk.procedure = None
    if desk.session is not None:
        desk.experiment.recheck_condition(desk.session)
    desk.note("传感器的标定已采用")
    return ok(desk)


@routes.post("/api/maintenance/calibration/accept")
async def accept(request: web.Request) -> web.Response:
    """Use the scale factors one group of students measured."""
    desk = _teacher(request, begun=False)
    chosen = str((await body_of(request)).get("session", ""))
    results = await asyncio.to_thread(statics.student_results, desk.sessions_root, desk.station)
    found = next((item for item in results if item["session"] == chosen), None)
    if found is None:
        raise ValueError("没有找到这份标定结果")
    current = desk.calibration
    if current is None or found["teacher"] != current.origin:
        raise ValueError("这份结果是在另一次教师标定下测得的，不能采用")
    if not calibration.acceptable(found["findings"]):
        raise ValueError("这份结果有不合格的项目，不能采用")
    await asyncio.to_thread(calibration.with_scale, desk.calibrations_root, current, found["scale"],
                            {"session": chosen, "students": found["students"], "date": found["date"]})
    desk.use_calibration()
    desk.note("已采用学生测得的比例系数")
    return ok(desk)
