"""Routes only experiment 3 has: to the sand box, pushing, lifting the plate out, readings, and the teacher's settings.

``/api/e3/…`` is for the students; ``/api/maintenance/dynamics/…`` for the teacher in maintenance mode. A push
is one trajectory: down into the sand, through it and out again while the button is held. Released in between,
the plate stays in the sand, and nothing but lifting it out is possible, which also works without the sensor.
"""
from __future__ import annotations

import asyncio
from typing import Optional, Sequence

from aiohttp import web

from fr5desk import calibration, dynamics, pushing
from fr5desk.calibration import PUSH
from fr5desk.desk import (DeskApp, at_arm_step, body_of, desk_of, next_path, not_busy, not_moving, ok, reply, teacher,
                          working_on)
from fr5desk.records import Session
from fr5desk.station import load as load_station
from fr5lab.experiments.dynamics.arm_path import Place
from fr5lab.experiments.statics.presets import AT_POSE_DEG

routes = web.RouteTableDef()
LIFT_MARGIN_DEG = 1.0


def _here(desk: DeskApp) -> Sequence[float]:
    here = desk.status()["q_deg"]
    if here is None:
        raise ValueError("没有实时数据，不能移动机械臂")
    return here


def _idle(desk: DeskApp) -> None:
    """Nothing moves, waits for the button or is being read."""
    not_moving(desk)
    not_busy(desk)
    if desk.status()["armed"]:
        raise ValueError("请先点「取消」")


def _out_of_the_sand(desk: DeskApp) -> None:
    if desk.status()["low"] or desk.plate_left_down():
        raise ValueError(pushing.IN_BOX)


# --- at the arm --------------------------------------------------------------------------------

@routes.post("/api/e3/real/arm")
async def arm(request: web.Request) -> web.Response:
    desk = desk_of(request)
    epoch = desk.motion.arm_epoch       # a disarm or disconnect from here on cancels this arming
    session = working_on(desk, "e3")
    at_arm_step(desk)
    not_moving(desk)
    not_busy(desk)
    phase = str((await body_of(request)).get("phase", ""))
    if phase not in ("start", "push"):
        raise ValueError("phase 只能是 start 或 push")
    desk.may_arm()
    await (_arm_start if phase == "start" else _arm_push)(desk, session, epoch)
    session.event("armed", phase=phase)
    desk.note("准备移到起点" if phase == "start" else "准备推沙")
    return ok(desk)


async def _arm_start(desk: DeskApp, session: Session, epoch: int) -> None:
    case, place = dynamics.active(session), desk.place
    if case is None:
        raise ValueError("请先确定工况")
    push = await asyncio.to_thread(pushing.planned, case, place)
    travel = await asyncio.to_thread(pushing.travel_range_deg, dynamics.chosen(session), place)

    def problem(q_deg: Sequence[float]) -> Optional[str]:
        return pushing.start_problem(q_deg, case, place, travel) or desk.loaded()

    refused = await asyncio.to_thread(problem, _here(desk))
    if refused:
        raise ValueError(refused)
    await asyncio.to_thread(desk.motion.arm, "start", calibration.standing(push.trajectory.q_deg[0]), session.next_start_dir(),
                            desk.run_finished_callback(session, session.fingerprint, "start"), epoch,
                            travel_range_deg=travel, arrive_within_deg=AT_POSE_DEG, may_move=problem)


async def _arm_push(desk: DeskApp, session: Session, epoch: int) -> None:
    (case, zero), place, sensor = dynamics.push_ready(session), desk.place, desk.calibration
    push = await asyncio.to_thread(pushing.planned, case, place)
    if not pushing.at_start(_here(desk), case, place):
        raise ValueError("请先把机械臂移到起点")
    refused = desk.loaded()
    if refused:
        raise ValueError(refused)
    run_dir = session.next_run_dir()

    def begin(q_deg: Sequence[float]) -> Optional[str]:
        """Pressed: the last look, then the push is in the records before the arm moves."""
        problem = desk.loaded()
        if problem is None:
            dynamics.begin_push(session, case, run_dir, place)
            desk.plate_in_sand(True)
            asyncio.run_coroutine_threadsafe(desk.push_state(), desk.loop)      # the page shows the push from here on
        return problem

    watch = pushing.push_watch(sensor, zero["wrench"], float(desk.station.get("dynamics.force_limit_n")))
    await asyncio.to_thread(desk.motion.arm, "trajectory", push.trajectory, run_dir,
                            desk.run_finished_callback(session, session.fingerprint, "push"), epoch,
                            travel_range_deg=pushing.travel_range_deg((case,), place), may_move=begin, watch=watch)


@routes.post("/api/{who:e3|maintenance/dynamics}/lift")
async def lift(request: web.Request) -> web.Response:
    """Slowly up along the plate from where a push was interrupted."""
    desk = desk_of(request)
    epoch = desk.motion.arm_epoch
    if request.match_info["who"] == "e3":
        session = working_on(desk, "e3")
        folder = session.condition_dir() / "lift"
    elif not desk.maintenance:
        raise ValueError("请先进入教师维护")
    else:
        session, folder = None, desk.calibration_root(PUSH) / "lift"
    at_arm_step(desk)
    not_moving(desk)
    not_busy(desk)
    desk.may_arm(lifting=True)
    sensor = desk.calibrations[PUSH.key]
    if sensor is None:
        raise ValueError(pushing.UNKNOWN)
    way = await asyncio.to_thread(pushing.lift, _here(desk), desk.place)
    q_deg = way.trajectory.q_deg
    around = tuple((float(low) - LIFT_MARGIN_DEG, float(high) + LIFT_MARGIN_DEG) for low, high in zip(q_deg.min(axis=0), q_deg.max(axis=0)))
    watch = pushing.lift_watch(sensor, desk.sensor.live(), float(desk.station.get("dynamics.force_limit_n")),
                               float(desk.station.get("statics.g_m_s2")))
    await asyncio.to_thread(desk.motion.arm, "trajectory", way.trajectory, next_path(folder, "lift"),
                            desk.run_finished_callback(session, session.fingerprint if session else None, "lift"), epoch,
                            travel_range_deg=around, watch=watch)
    if session is not None:
        session.event("armed", phase="lift")
    desk.note("准备抬出推板")
    return ok(desk)


@routes.post("/api/e3/reading")
async def reading(request: web.Request) -> web.Response:
    """The reading that comes next for the case the group is at."""
    desk = desk_of(request)
    session = working_on(desk, "e3")
    at_arm_step(desk)
    key, sensor, station = dynamics.reading_ready(session), desk.calibration, desk.station
    desk.start_reading(key, next_path(session.condition_dir() / "readings", f"{dynamics.active(session).name}_{key}.csv"),
                       lambda taken: dynamics.add_reading(session, station, key, taken, sensor))
    return ok(desk, status=202)


@routes.post("/api/e3/levelled")
async def levelled(request: web.Request) -> web.Response:
    desk = desk_of(request)
    session = working_on(desk, "e3", "real")
    _idle(desk)
    _here(desk)         # nobody levels the sand without knowing where the plate is
    _out_of_the_sand(desk)
    dynamics.confirm_level(session)
    return ok(desk)


@routes.post("/api/e3/check/clear")
async def clear_check(request: web.Request) -> web.Response:
    desk = desk_of(request)
    session = working_on(desk, "e3", "real")
    _idle(desk)
    _out_of_the_sand(desk)
    dynamics.check_again(session)
    return ok(desk)


@routes.post("/api/e3/runs/discard")
async def discard(request: web.Request) -> web.Response:
    desk = desk_of(request)
    session = working_on(desk, "e3", "real")
    _idle(desk)
    _out_of_the_sand(desk)
    body = await body_of(request)
    dynamics.discard(session, str(body.get("case", "")), int(body.get("number") or 0), desk.calibration)
    return ok(desk)


@routes.get("/api/e3/sand/{name}")
async def sand(request: web.Request) -> web.StreamResponse:
    """Positions and speeds of the simulated sand along a push, for the 3D view."""
    path = dynamics.sand_file(desk_of(request).station, request.match_info["name"])
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Content-Type": "application/octet-stream", "Cache-Control": "no-cache"})


# --- the teacher -------------------------------------------------------------------------------

@routes.get("/api/maintenance/dynamics")
async def overview(request: web.Request) -> web.Response:
    """What experiment 3 rests on: the simulations, and whether the arm reaches every push where the box stands."""
    desk = teacher(request)
    station = load_station(desk.station.path)
    place = pushing.place_of(station, desk.calibrations[PUSH.key])
    library = await asyncio.to_thread(dynamics.library_summary, station)
    blocked = await asyncio.to_thread(dynamics.blocked_cases, place)
    return reply({"library": library, "blocked": blocked, "sand_measured": bool(station.get("dynamics.sand_measured"))})


@routes.post("/api/maintenance/dynamics/place")
async def place_from_arm(request: web.Request) -> web.Response:
    """The place of the box, read off the arm that holds the vertical plate on the sand where a push begins."""
    desk = teacher(request)
    if desk.calibrations[PUSH.key] is None:         # nobody knows yet which way its front looks
        raise ValueError("请先用推板标定传感器，再由推板的位置求沙箱的位置")
    here, current = _here(desk), desk.place
    values = pushing.taught(here, current.psi0_deg, current.thickness_mm)
    taught = Place((values["dynamics.start_x_mm"], values["dynamics.start_y_mm"], values["dynamics.sand_level_mm"]),
                   values["dynamics.push_deg"], current.psi0_deg, current.thickness_mm)
    return reply({"values": values, "blocked": await asyncio.to_thread(dynamics.blocked_cases, taught)})
