"""Experiment 3 (dynamics): what each step does, in terms of fr5lab calls.

Like :mod:`fr5desk.statics` for experiment 1. A group chooses two pushes that differ in one factor; their
results are in the session's per-condition progress. The condition keeps the sand it was chosen with; where
the box stands is always read from the station. At the arm (``progress["measure"]["cases"][name]``) every
case goes through: zero, self check with a weight, then three times sand levelled – zero – push – reading
without load. Wrenches are kept in the sensor frame S with ``origin``, the teacher's calibration behind them.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5desk import config, exercises, kinematics, pushing, words
from fr5desk.calibration import Calibration
from fr5desk.motion import RELEASED
from fr5desk.records import Session, write_json
from fr5desk.sensing import Reading
from fr5desk.station import Station
from fr5lab import ft
from fr5lab.experiments.dynamics import hand, handcalc, measured, wedge
from fr5lab.experiments.dynamics import library as sph_library
from fr5lab.experiments.dynamics.arm_path import Place
from fr5lab.experiments.dynamics.compare import THEORY_LIMIT_PERCENT
from fr5lab.experiments.dynamics.presets import CASES, PushCase, Sand
from fr5lab.experiments.dynamics.sph_result import STEADY_WINDOW_M
from fr5lab.experiments.statics.calibration import ZERO_FORCE_N

EXPERIMENT = "dynamics"
LIBRARY_DIR = config.REPO_ROOT / "work" / "verified" / "sph_lib_v1"
THEORY_JSON = "theory.json"
REPEATS = 3
SIMULATION_LIMIT_PERCENT = 30.0
CHECK_G = 1000
FORGOTTEN_N, NOTHING_HANGS_N = 0.5, 0.3
STROKES_M = tuple(round(0.002 * index, 3) for index in range(51))
QUANTITIES = ("H", "V", "M")
UNITS = {"H": "N", "V": "N", "M": "N·m", "W": "J"}
NAMES = {"H": "水平阻力", "V": "竖直力", "M": "力矩", "W": "阻力功"}
FACTORS = {"depth": "深度", "rake": "倾角", "speed": "速度"}
SLOW_M_S = 0.010        # the simulation is 5 to 14 % too low at this speed (docs/experiments/推板推沙SPH方案.md, V5)

# Symbols and terms are those of the textbook (docs/experiments/教材符号对照.md); the sand has its own.
INTRO = [
    "机械臂带着推板在沙中水平推进，六维力传感器测出沙对推板的作用力和力矩。推板前方被推动的沙近似为一个沿平面滑动的楔体，楔体连同堆沙的重力为",
    r"$$G=\gamma wd^2\left(\frac{\cot\alpha+\cot\beta}{2}+\frac{s}{d}\right)$$",
    r"沙沿阻力最小的面滑动，由楔体的平衡条件得到推进距离为 $s$ 时的水平力",
    r"$$H_1(s)=\min_\beta\frac{G}{\cot(\alpha+\delta)+\cot(\beta+\varphi_r)}$$",
    r"考虑板宽和滑动面的形状以后，水平阻力 $H$ 和竖直力 $V$（向上为正）为",
    r"$$H=k\,[RH_0+H_1-H_0]$$",
    r"$$V=-H\cot(\alpha+\delta)$$",
    "推板匀速推进时动能不变。由动能定理，机械臂对推板做的功等于克服沙的阻力所做的功",
    r"$$W=\int_0^{s_m}H\,\mathrm ds$$",
    r"推板起步时有加速度，它的惯性力为 $\vec F^*=-m\vec a_C$，$\vec a_C$ 是质心的加速度。起步很平缓，惯性力比沙的阻力小得多。",
]
QUIZ = [
    {"key": "q1", "text": "推板在沙中匀速水平推进，机械臂对推板做的功等于",
     "options": [{"key": "a", "text": "推板动能的增加"}, {"key": "b", "text": "克服沙的阻力所做的功"},
                 {"key": "c", "text": "推板重力势能的增加"}], "answer": "b"},
    {"key": "q2", "text": "推板作匀速平移时，作用在推板上的所有外力的主矢",
     "options": [{"key": "a", "text": "为零"}, {"key": "b", "text": "沿推进方向"}, {"key": "c", "text": "与推进方向相反"}], "answer": "a"},
    {"key": "q3", "text": r"推板起步时作平移，质量为 $m$，质心的加速度为 $\vec a_C$。它的惯性力",
     "options": [{"key": "a", "text": r"大小为 $ma_C$，与加速度方向相同"}, {"key": "b", "text": "为零"},
                 {"key": "c", "text": r"大小为 $ma_C$，与加速度方向相反"}], "answer": "c"},
    {"key": "q4", "text": "沙沿板面滑动时，沙对推板的合力与板面法线的夹角等于",
     "options": [{"key": "a", "text": r"推板的倾角 $\alpha$"}, {"key": "b", "text": r"板与沙的摩擦角 $\delta$"},
                 {"key": "c", "text": r"滑动面的倾角 $\beta$"}], "answer": "b"},
    {"key": "q5", "text": r"推板竖直（$\alpha=90^\circ$）向前推沙，沙沿板面上升，沙对推板的竖直分力",
     "options": [{"key": "a", "text": "向上"}, {"key": "b", "text": "向下"}, {"key": "c", "text": "为零"}], "answer": "a"},
    {"key": "q6", "text": "还没有堆沙时，沙对推板的压力从沙面到板尖按三角形分布，合力作用点到板尖的高度是插入深度的",
     "options": [{"key": "a", "text": r"$\dfrac12$"}, {"key": "b", "text": r"$\dfrac23$"}, {"key": "c", "text": r"$\dfrac13$"}],
     "answer": "c"},
    {"key": "q7", "text": "板的前表面通过传感器原点 $O_s$，沙的作用力作用在前表面上。对 $O_s$ 有力矩的是",
     "options": [{"key": "a", "text": "沿板面的分力"}, {"key": "b", "text": "垂直于板面的分力"},
                 {"key": "c", "text": "沿板面的分力和垂直于板面的分力"}], "answer": "b"},
    {"key": "q8", "text": "还没有堆沙时，插入深度增大到原来的 2 倍，按楔体公式，水平力 $H_0$ 增大到原来的",
     "options": [{"key": "a", "text": "2 倍"}, {"key": "b", "text": "4 倍"}, {"key": "c", "text": "8 倍"}], "answer": "b"},
    {"key": "q9", "text": r"滑动面与水平面的夹角 $\beta$ 事先不知道，按楔体公式计算时取",
     "options": [{"key": "a", "text": "使水平力最小的角度"}, {"key": "b", "text": "使水平力最大的角度"},
                 {"key": "c", "text": r"与推板的倾角 $\alpha$ 相等的角度"}], "answer": "a"},
    {"key": "q10", "text": "每次推沙之前，先在沙面上方清零，是为了",
     "options": [{"key": "a", "text": "扣除沙对推板的作用力"}, {"key": "b", "text": "让推板停止振动"},
                 {"key": "c", "text": "扣除推板的自重和传感器的零点"}], "answer": "c"},
]


def _list(values: Sequence[float], digits: int = 4) -> List[float]:
    return [round(float(value), digits) + 0.0 for value in values]


# --- steps 1 and 2: preparation, the two pushes ----------------------------------------------------

def prepare_payload(session: Optional[Session]) -> Dict[str, object]:
    return exercises.quiz_payload(INTRO, QUIZ, session)


def submit_quiz(session: Session, answers: Dict[str, str]) -> None:
    exercises.submit_quiz(QUIZ, session, answers)


def _sand_payload(sand: Sand) -> Dict[str, float]:
    return {"unit_weight_kn_m3": round(sand.unit_weight / 1e3, 4), "friction_deg": sand.friction_deg,
            "wall_friction_deg": sand.wall_friction_deg}


def _case_payload(case: PushCase) -> Dict[str, object]:
    return {"key": case.name, "depth_mm": round(1e3 * case.depth), "rake_deg": round(case.rake_deg),
            "speed_mm_s": round(1e3 * case.speed)}


def form(station: Station) -> Dict[str, object]:
    """What the students can choose from."""
    return {"cases": [_case_payload(case) for case in CASES.values()], "factors": FACTORS,
            "sand": _sand_payload(pushing.sand_of(station)), "sand_measured": bool(station.get("dynamics.sand_measured")),
            "default": ["d50_a90_v30", "d30_a90_v30"]}


def _differ(first: PushCase, second: PushCase) -> List[str]:
    return [name for name, one, other in (("depth", first.depth, second.depth), ("rake", first.rake_deg, second.rake_deg),
                                          ("speed", first.speed, second.speed)) if one != other]


def set_condition(session: Session, payload: Mapping[str, object], station: Station) -> bool:
    """Check the two pushes; True when they differ from the current ones (later steps are redone)."""
    names = [str(name) for name in payload.get("cases") or []]
    if len(names) != 2 or any(name not in CASES for name in names):
        raise ValueError("请选两个工况")
    factors = _differ(*(CASES[name] for name in names))
    problems = [] if len(factors) == 1 else ["两个工况相同，请改变其中一个的深度、倾角或速度" if not factors
                                             else f"两个工况的{'、'.join(FACTORS[item] for item in factors)}都不同，只能改变一个因素"]
    canonical = {"experiment": EXPERIMENT, "cases": names, "sand": _sand_payload(pushing.sand_of(station))}
    fingerprint = hashlib.sha256(json.dumps(canonical, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    changed = session.set_condition(fingerprint, canonical)
    session.update_progress(fingerprint=fingerprint, condition={**canonical, "factor": factors[0] if len(factors) == 1 else None,
                                                                "ok": not problems, "problems": problems})
    session.event("condition", fingerprint=fingerprint, ok=not problems, problems=problems)
    if not problems:
        session.complete_step("condition")
    return changed


def recheck_condition(session: Session, station: Station, sensor: Optional[Calibration]) -> None:
    """Judge the pushes again with the settings and the calibration of now."""
    stored = session.progress().get("condition")
    if stored and stored["ok"] and stored["sand"] != _sand_payload(pushing.sand_of(station)):
        session.update_progress(condition={**stored, "ok": False, "problems": ["老师改了沙的参数，请重新确定工况"]})
    simulation, place = simulation_payload(session) or {}, pushing.place_of(station, sensor)
    if simulation.get("state") == "done" and simulation["place"] != _place_payload(place) and chosen(session):
        session.update_progress(simulation={**simulation, "place": _place_payload(place), "collision": collision(chosen(session), place)})
    renew(session, sensor)


def reopen(session: Session, station: Station, sensor: Optional[Calibration]) -> None:
    """The software ended in the middle of the session: what was under way then has no result."""
    for fingerprint, progress in list(session.data["progress"].items()):
        if (progress.get("simulation") or {}).get("state") == "running":
            session.update_progress(fingerprint=fingerprint, simulation=None)
        end_unfinished(session, fingerprint, "软件中途关闭")
    recheck_condition(session, station, sensor)


def end_unfinished(session: Session, fingerprint: str, reason: str) -> None:
    """A push that is in the records as under way will not get a result any more."""
    cases = _measure(session, fingerprint)
    lost = [run for item in cases.values() for run in item["runs"] if _under_way(run)]
    for run in lost:
        run.update(outcome="interrupted", reason=reason)
    if lost:
        _save(session, fingerprint, cases)


def _with(case: PushCase, sand: Mapping[str, float]) -> PushCase:
    return case.with_sand(unit_weight=1e3 * float(sand["unit_weight_kn_m3"]), friction_deg=float(sand["friction_deg"]),
                          wall_friction_deg=float(sand["wall_friction_deg"]))


def chosen(session: Session, fingerprint: Optional[str] = None) -> Tuple[PushCase, ...]:
    """The two pushes with their sand, empty while there are none that can be used."""
    stored = session.progress(fingerprint).get("condition") if (fingerprint or session.fingerprint) else None
    return tuple(_with(CASES[name], stored["sand"]) for name in stored["cases"]) if stored and stored["ok"] else ()


def _need_cases(session: Session, fingerprint: Optional[str] = None) -> Tuple[PushCase, ...]:
    cases = chosen(session, fingerprint)
    if not cases:
        raise ValueError("请先确定工况")
    return cases


def condition_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    stored = session.progress().get("condition") if session is not None and session.fingerprint else None
    if stored is None:
        return None
    return {"fingerprint": session.fingerprint, **stored, "cases": [_case_payload(CASES[name]) for name in stored["cases"]]}


# --- step 3: hand calculation ----------------------------------------------------------------------

_SIZES = {item.key: item.size for item in handcalc.ITEMS}


@lru_cache(maxsize=32)
def _answers(case: PushCase) -> Dict[str, np.ndarray]:
    return handcalc.answers(case)


def handcalc_remaining(session: Session, fingerprint: Optional[str] = None) -> Optional[int]:
    if not chosen(session, fingerprint):
        return None
    return exercises.remaining(list(_SIZES), session.progress(fingerprint).get("handcalc", {}), handcalc.MAX_TRIES)


def handcalc_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    pair = chosen(session) if session is not None and session.fingerprint else ()
    if not pair:
        return None
    asked, state, remaining = handcalc.asked_case(pair), session.progress().get("handcalc", {}), handcalc_remaining(session)
    answers = _answers(asked) if remaining == 0 else {}
    plate = asked.plate
    return {
        "case": _case_payload(asked), "own": asked.name in [case.name for case in pair], "sand": _sand_payload(asked.sand),
        "given": {**handcalc.given(asked), "width_mm": 1e3 * plate.width, "length_mm": 1e3 * plate.tip_to_sensor,
                  "stroke_mm": 1e3 * asked.stroke, "ramp_s": asked.ramp_s},
        "items": [{**item.__dict__, "names": list(item.names), "size": item.size,
                   **exercises.shown(state.get(item.key, {}), handcalc.MAX_TRIES),
                   "answer": _list(answers[item.key]) if answers else None} for item in handcalc.ITEMS],
        "remaining": remaining, "unlocked": remaining == 0,
    }


def submit_handcalc(session: Session, values: Mapping[str, object]) -> None:
    fingerprint, asked = session.fingerprint, handcalc.asked_case(_need_cases(session))
    state = session.progress(fingerprint).setdefault("handcalc", {})
    accepted = exercises.accepted(_SIZES, state, values, handcalc.MAX_TRIES)
    judgements = handcalc.judge(asked, accepted)
    for judgement in judgements:
        exercises.record(state, judgement.key, accepted[judgement.key], judgement.passed, judgement.as_dict())
    session.update_progress(fingerprint=fingerprint, handcalc=state)
    session.event("handcalc", items={j.key: {"values": accepted[j.key], "passed": j.passed, "value": j.value} for j in judgements})
    if handcalc_remaining(session, fingerprint) == 0:
        session.complete_step("handcalc", fingerprint)


# --- step 4: theory --------------------------------------------------------------------------------

@lru_cache(maxsize=64)
def _theory(case: PushCase) -> Dict[str, float]:
    """At 40 mm, which stands for the mean over 20 to 60 mm; the work over the whole stroke."""
    result = hand.solve(case)
    return {"H": round(float(result.horizontal), 4), "V": round(float(result.vertical), 4), "M": round(float(result.moment), 4),
            "W": round(float(result.work), 4), "inertia": round(float(hand.inertia_force(case)), 4),
            "height_mm": round(1e3 * float(result.point_height), 2)}


@lru_cache(maxsize=32)
def _theory_curves(case: PushCase) -> Dict[str, List[float]]:
    return {key: _list(values) for key, values in hand.curves(case, STROKES_M).items()}


def run_theory(session: Session) -> None:
    pair, fingerprint = _need_cases(session), session.fingerprint
    result = {"cases": {case.name: _theory(case) for case in pair},
              "table": [{**_case_payload(case), **_theory(_with(case, _sand_payload(pair[0].sand)))} for case in CASES.values()]}
    write_json(session.condition_dir(fingerprint) / "theory" / THEORY_JSON, result)
    session.update_progress(fingerprint=fingerprint, theory=result)
    session.event("theory")
    session.complete_step("theory", fingerprint)


def theory_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    return session.progress().get("theory") if session is not None and session.fingerprint else None


def theory_series(session: Session) -> Dict[str, object]:
    """The forces along the push, and how the rupture plane moves with it."""
    pair = _need_cases(session)
    planes = {}
    for case in pair:
        friction = wedge.davis_friction_deg(case.sand.friction_deg)
        planes[case.name] = _list(np.degrees([wedge.plane_push(case, friction, stroke)[1] for stroke in STROKES_M]), 2)
    return {"stroke_mm": _list(1e3 * np.array(STROKES_M), 1), "cases": {case.name: _theory_curves(case) for case in pair},
            "beta_deg": planes}


# --- step 5: simulation ----------------------------------------------------------------------------

def library_dir(station: Station) -> Path:
    given = str(station.get("dynamics.library") or "").strip()
    return Path(given).expanduser() if given else LIBRARY_DIR


def library_summary(station: Station) -> Dict[str, object]:
    """For the teacher: which cases there are, for which sand."""
    folder = library_dir(station)
    try:
        found = sph_library.load(folder)
    except ValueError as error:
        return {"ok": False, "folder": str(folder), "text": str(error)}
    return {"ok": not sph_library.missing(found), "folder": str(folder), "sand": _sand_payload(found.sand), "spacing_mm": found.spacing_mm,
            "fits": found.fits(pushing.sand_of(station)), "cases": list(found.names), "missing": sph_library.missing(found),
            "animated": [name for name in found.names if found.push(name).sand_file is not None]}


def _place_payload(place: Place) -> Dict[str, object]:
    return {"start_mm": list(place.start_mm), "push_deg": place.push_deg, "psi0_deg": place.psi0_deg, "thickness_mm": place.thickness_mm}


def collision(cases: Sequence[PushCase], place: Place) -> Dict[str, object]:
    """Whether the arm can do the pushes where the box stands now."""
    for case in cases:
        try:
            pushing.planned(case, place)
        except ValueError as error:
            return {"ok": False, "message": str(error)}
    return {"ok": True, "message": ""}


def blocked_cases(place: Place) -> List[Dict[str, object]]:
    """The pushes the arm cannot do with the box at ``place``, and why; for the teacher."""
    result = []
    for case in CASES.values():
        why = pushing.problem(case, place)
        if why:
            result.append({**_case_payload(case), "message": why})
    return result


def run_simulation(session: Session, fingerprint: str, progress: Callable[[Dict[str, object]], None], station: Station,
                   sensor: Optional[Calibration]) -> None:
    """Take the finished SPH results of both pushes and check the way of the arm; raises when there are none."""
    pair = _need_cases(session, fingerprint)
    progress({"task": "simulation", "fraction": None, "message": "正在读取仿真结果…"})
    try:
        found = sph_library.load(library_dir(station))
        pushes = {case.name: found.push(case.name) for case in pair}
    except ValueError as error:
        raise RuntimeError("仿真结果还没有准备好，请告诉老师") from error
    place = pushing.place_of(station, sensor)
    way = collision(pair, place)
    session.update_progress(fingerprint=fingerprint, simulation={
        "state": "done", "message": "仿真完成", "collision": way, "place": _place_payload(place), "spacing_mm": found.spacing_mm, "fits": found.fits(pair[0].sand),
        "cases": {name: {**{key: round(push.means[key], 4) for key in QUANTITIES}, "W": round(push.work, 4),
                         "sand": push.sand_file is not None} for name, push in pushes.items()}})
    session.event("simulation", engine="SPH", collision=way["ok"])
    if way["ok"]:
        session.complete_step("simulation", fingerprint)
    progress({"task": "simulation", "fraction": 1.0, "message": "仿真完成"})


def simulation_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    return session.progress().get("simulation") if session is not None and session.fingerprint else None


def simulation_series(session: Session, station: Station, sensor: Optional[Calibration]) -> Dict[str, object]:
    """Curves of both pushes, the arm at the same push distances, and where the page finds the sand."""
    if (simulation_payload(session) or {}).get("state") != "done":
        raise ValueError("还没有仿真结果")
    found, place = sph_library.load(library_dir(station)), pushing.place_of(station, sensor)
    cases = {}
    for case in _need_cases(session):
        push = found.push(case.name)
        sand = push.sand_file
        strokes = list(sand.strokes_mm) if sand else _list(1e3 * np.array(STROKES_M), 1)
        cases[case.name] = {
            "stroke_mm": _list(push.stroke_mm, 1), **{key: _list(push.curves[key]) for key in QUANTITIES},
            "poses": {"stroke_mm": strokes, "matrices": [kinematics.pose_matrices(q) for q in pushing.push_poses(case, place, strokes)]},
            "sand": None if sand is None else {
                "url": f"/api/e3/sand/{case.name}", "count": sand.count, "strokes_mm": strokes, "speed_m_s": sph_library.FASTEST * case.speed,
                "origin_m": list(sph_library.SAND_ORIGIN_M), "span_m": sph_library.SAND_SPAN_M, "radius_m": 0.5e-3 * found.spacing_mm}}
    return {"cases": cases}


def sand_file(station: Station, name: str) -> Path:
    push = sph_library.load(library_dir(station)).push(name)
    if push.sand_file is None:
        raise ValueError("这个工况没有沙粒数据")
    return push.sand_file.path


# --- step 6: at the arm ----------------------------------------------------------------------------

STAGES = {"check_zero": "清零", "check": "自检", "level": "刮平沙面", "zero": "清零", "push": "推沙", "after": "复查零点"}
READINGS = ("check_zero", "check", "zero", "after")


def _new_case() -> Dict[str, object]:
    return {"origin": None, "check_zero": None, "check": None, "levelled": False, "zero": None, "runs": []}


def _measure(session: Session, fingerprint: Optional[str] = None) -> Dict[str, Dict[str, object]]:
    stored = (session.progress(fingerprint).get("measure") or {}).get("cases") or {}
    return {case.name: json.loads(json.dumps(stored.get(case.name) or _new_case())) for case in chosen(session, fingerprint)}


def _save(session: Session, fingerprint: str, cases: Mapping[str, object], sensor: Optional[Calibration] = None, **more: object) -> None:
    before = session.progress(fingerprint).get("measure") or {}
    session.update_progress(fingerprint=fingerprint, measure={
        **before, "cases": dict(cases), **({"calibration": sensor.name} if sensor else {}), **more})


def valid(run: Mapping[str, object]) -> bool:
    """A complete push whose zero did not move, and that nobody has given up."""
    return bool(run.get("result")) and run.get("drift_n") is not None and run["drift_n"] <= measured.ZERO_DRIFT_N + 1e-6 \
        and not run.get("discarded")


def _valid_runs(item: Mapping[str, object]) -> List[Dict[str, object]]:
    return [run for run in item["runs"] if valid(run)]


def _awaits_reading(run: Mapping[str, object]) -> bool:
    return bool(run.get("result")) and run.get("drift_n") is None and not run.get("discarded")


def _under_way(run: Mapping[str, object]) -> bool:
    return run["outcome"] == "running"


def _need_settled(cases: Mapping[str, Mapping[str, object]]) -> None:
    """The arm has stopped a moment before the result of the push is in the records."""
    if any(_under_way(run) for item in cases.values() for run in item["runs"]):
        raise ValueError("正在处理这次推沙的结果，请稍候")


def stage(item: Mapping[str, object]) -> str:
    """What comes next for a case; "done" once it has all its pushes."""
    if item["runs"] and _awaits_reading(item["runs"][-1]):
        return "after"
    if len(_valid_runs(item)) >= REPEATS:
        return "done"
    if not item["check_zero"]:
        return "check_zero"
    if not (item["check"] or {}).get("passed"):
        return "check"
    if not item["levelled"]:
        return "level"
    return "push" if item["zero"] else "zero"


def active(session: Session) -> Optional[PushCase]:
    """The push the group is at: the first that is not finished, the last when both are."""
    cases = _measure(session)
    pair = chosen(session)
    return next((case for case in pair if stage(cases[case.name]) != "done"), pair[-1] if pair else None)


def complete(session: Session, fingerprint: Optional[str] = None) -> bool:
    cases = _measure(session, fingerprint)
    return bool(cases) and all(len(_valid_runs(item)) >= REPEATS for item in cases.values())


def _active_item(session: Session, wanted: Sequence[str]) -> Tuple[PushCase, Dict[str, Dict[str, object]]]:
    """The active case and all cases, when the next thing to do is one of ``wanted``."""
    case = active(session)
    if case is None:
        raise ValueError("请先确定工况")
    cases = _measure(session)
    _need_settled(cases)
    now = stage(cases[case.name])
    if now not in wanted:
        raise ValueError("两个工况都已测完" if now == "done" else f"现在应该{STAGES[now]}")
    return case, cases


def reading_ready(session: Session) -> str:
    """Which reading comes next; ValueError when none does."""
    case, cases = _active_item(session, READINGS)
    return stage(cases[case.name])


def check_wanted(case: PushCase, station: Station) -> Dict[str, float]:
    mass = (CHECK_G + float(station.get("statics.hook_mass_g"))) / 1e3
    return measured.self_check(case.rake_deg, mass, float(station.get("dynamics.hole_mm")), float(station.get("statics.g_m_s2")))


def _change(taken: Sequence[float], before: Sequence[float]) -> np.ndarray:
    return np.asarray(taken, dtype=float) - np.asarray(before, dtype=float)


def _judge_check(case: PushCase, station: Station, load: np.ndarray) -> List[Dict[str, object]]:
    rows = []
    for name, wanted in check_wanted(case, station).items():
        index, limit = ft.COMPONENTS.index(name), measured.CHECK_LIMITS[name]
        error = float(load[index]) - wanted
        rows.append({"name": name, "unit": ft.UNITS[index], "theory": round(wanted, 4) + 0.0, "measured": round(float(load[index]), 4) + 0.0,
                     "error": round(error, 4) + 0.0, "threshold": limit, "passed": bool(abs(error) <= limit + 1e-6)})
    return rows


def add_reading(session: Session, station: Station, key: str, reading: Reading, sensor: Calibration) -> None:
    case, cases = _active_item(session, (key,))
    item, fingerprint = cases[case.name], session.fingerprint
    taken = {"wrench": _list(sensor.wrench(reading.raw), 6), "q_deg": list(reading.q_deg), "raw": list(reading.raw), "time": reading.time}
    if key == "check_zero":
        moved = float(np.linalg.norm(sensor.fit.zero_change(reading.q_deg, taken["wrench"], float(station.get("statics.g_m_s2")))[:3]))
        if moved > ZERO_FORCE_N:
            raise ValueError(f"空载读数与标定时相差 {moved:.1f} N，请检查推板上有没有挂着东西；没有时请告诉老师")
        item.update(origin=sensor.origin, check_zero=taken, check=None, zero=None)
    elif key == "check":
        load = _change(taken["wrench"], item["check_zero"]["wrench"])
        if float(np.linalg.norm(load[:3])) < NOTHING_HANGS_N:
            raise ValueError("读数与空载时相同，请检查砝码有没有挂上")
        rows = _judge_check(case, station, load)
        item["check"] = {**taken, "rows": rows, "passed": all(row["passed"] for row in rows)}
    elif key == "zero":
        moved = float(np.abs(_change(taken["wrench"], item["check_zero"]["wrench"])[:3]).max())
        if moved > FORGOTTEN_N:
            raise ValueError(f"空载读数比自检时变了 {moved:.1f} N，请检查砝码是否已取下；确实取下了就重新自检")
        item["zero"] = taken
    else:
        run = item["runs"][-1]
        run["after"] = taken
        run["drift_n"] = round(float(np.abs(_change(taken["wrench"], run["zero"])[:3]).max()), 3)
    _save(session, fingerprint, cases, sensor, changed_at=taken["time"])
    session.event("measurement", case=case.name, step=key, wrench=taken["wrench"])
    if key == "after":
        _after_change(session, fingerprint)


def _after_change(session: Session, fingerprint: str) -> None:
    """The results are other ones now: the report has to be made again."""
    session.update_progress(fingerprint=fingerprint, report=None)
    if complete(session, fingerprint):
        session.complete_step("real", fingerprint)


def confirm_level(session: Session) -> None:
    case, cases = _active_item(session, ("level",))
    cases[case.name].update(levelled=True, zero=None)
    _save(session, session.fingerprint, cases)


def check_again(session: Session) -> None:
    """Take zero and self check of the active case again."""
    case, cases = _active_item(session, ("check", "level", "zero", "push"))
    cases[case.name].update(check_zero=None, check=None, zero=None)
    _save(session, session.fingerprint, cases)


def discard(session: Session, name: str, number: int, sensor: Optional[Calibration]) -> None:
    """A push the group gives up, because the sand was not level or somebody touched the box."""
    cases = _measure(session)
    _need_settled(cases)
    run = next((run for run in (cases.get(name) or _new_case())["runs"] if run["number"] == number and run.get("result")), None)
    if run is None:
        raise ValueError("没有这次测量")
    run["discarded"] = True
    _save(session, session.fingerprint, cases, changed_at=f"discarded {name} {number}")
    session.event("run_discarded", case=name, number=number)
    _after_change(session, session.fingerprint)
    renew(session, sensor)      # a case that was finished goes on, perhaps with another calibration


def renew(session: Session, sensor: Optional[Calibration]) -> None:
    """The teacher calibrated the sensor again: zero and self check are taken again, finished pushes stay."""
    if sensor is None:
        return
    for fingerprint in list(session.data["progress"]):
        cases, dropped = _measure(session, fingerprint), []
        for name, item in cases.items():
            if item["origin"] not in (None, sensor.origin) and stage(item) != "done":
                item.update(origin=None, check_zero=None, check=None, zero=None)
                for run in item["runs"]:
                    if _awaits_reading(run):
                        run.update(result=None, problem="老师重新标定了传感器")
                dropped.append(name)
        if dropped:
            _save(session, fingerprint, cases)
            session.event("readings_dropped", why="calibrated again", calibration=sensor.origin, readings=dropped)


def last_zero(session: Session, origin: str) -> Optional[Dict[str, object]]:
    """The latest unloaded reading of the session with the teacher's calibration ``origin``."""
    found = []
    for fingerprint in list(session.data["progress"]):
        for item in _measure(session, fingerprint).values():
            if item["origin"] == origin:
                found += [reading for reading in (item["check_zero"], item["zero"], *(run.get("after") for run in item["runs"])) if reading]
    return max(found, key=lambda reading: reading["time"], default=None)


def push_ready(session: Session) -> Tuple[PushCase, Dict[str, object]]:
    """The push that comes next and its unloaded reading; ValueError when something else comes first."""
    case, cases = _active_item(session, ("push",))
    return case, cases[case.name]["zero"]


def begin_push(session: Session, case: PushCase, run_dir: Path, place: Place) -> None:
    """Keep what a push starts from before the arm moves: the records are complete even when the software ends in it."""
    now, cases = _active_item(session, ("push",))
    item = cases[case.name]
    if now != case:
        raise ValueError("工况已经改变，请重新准备推沙")
    run_dir.mkdir(parents=True)         # taken: the next push gets another one, also when this one has no end
    number = 1 + max((run["number"] for run in item["runs"]), default=0)
    item["runs"].append({"number": number, "dir": session.relative(run_dir), "zero": item["zero"]["wrench"],
                         "place": _place_payload(place), "outcome": "running", "reason": "", "result": None, "drift_n": None})
    item.update(levelled=False, zero=None)
    _save(session, session.fingerprint, cases)


def finish_push(session: Session, fingerprint: str, record, sensor: Calibration) -> Tuple[str, str]:
    """Put the result of a push into the records; what to tell the student and how."""
    cases, relative = _measure(session, fingerprint), session.relative(record.run_dir)
    name, run = next((name, run) for name, item in cases.items() for run in item["runs"] if run["dir"] == relative and _under_way(run))
    case = next(case for case in chosen(session, fingerprint) if case.name == name)
    if not record.moved:            # the sand is as it was
        cases[name]["runs"].remove(run)
        cases[name]["levelled"] = True
        _save(session, fingerprint, cases)
        return f"推沙没有开始：{words.plain(record.reason)}", "warn"
    run.update(outcome=record.outcome, reason=record.reason, started_at=record.started_at)
    level = record.outcome != "completed" and pushing.left_the_sand_level(record.frames, case, pushing.as_place(run["place"]))
    cases[name]["levelled"] = level
    if record.outcome == "completed":
        try:
            result = pushing.evaluate(record.frames, case, pushing.as_place(run["place"]), sensor, run["zero"])
            pushing.save_forces(Path(record.run_dir) / pushing.FORCES_CSV, result)
            run["result"] = {**{key: round(result.means[key], 4) for key in QUANTITIES}, "W": round(result.work, 4),
                             "depth_mm": round(1e3 * result.depth, 2), "speed_mm_s": round(1e3 * result.speed, 2)}
        except ValueError as error:
            run["problem"] = str(error)
        except OSError as error:
            run["problem"] = f"保存运行数据失败：{error}"
    _save(session, fingerprint, cases, sensor)
    session.event("push_finished", case=name, number=run["number"], outcome=run["outcome"], reason=run["reason"], result=run["result"])
    title = f"第 {run['number']} 次推沙"
    if run["result"]:
        return f"{title}完成", "info"
    return f"{title}中断：{words.plain(run.get('problem') or run['reason'])}{'。推板没有碰到沙，不用重新刮平' if level else ''}", "warn"


def _run_payload(run: Mapping[str, object]) -> Dict[str, object]:
    state = ("discarded" if run.get("discarded") else "waiting" if _awaits_reading(run) else "valid" if valid(run)
             else "drifted" if run.get("result") else "running" if run["outcome"] == "running" else "failed")
    text = {"discarded": "已作废", "waiting": "等待复查零点", "valid": "有效", "drifted": "零点变化过大，重做", "running": "正在推沙"}
    why = words.plain(run.get("problem") or run["reason"]).replace(RELEASED, f"中途{RELEASED}")
    return {"number": run["number"], "state": state, "result": run.get("result"), "drift_n": run.get("drift_n"),
            "text": text.get(state) or f"{why}，这一次要重做"}


def _summary(item: Mapping[str, object]) -> Optional[Dict[str, Dict[str, float]]]:
    """Mean of the first pushes that count and half their spread."""
    runs = _valid_runs(item)[:REPEATS]
    if not runs:
        return None
    result = {}
    for key in (*QUANTITIES, "W"):
        mean, half = measured.spread(tuple(run["result"][key] for run in runs))
        result[key] = {"mean": round(mean, 4), "spread": round(half, 4)}
    return result


def measure_payload(session: Session, station: Station) -> Optional[Dict[str, object]]:
    pair = chosen(session) if session.fingerprint else ()
    if not pair:
        return None
    cases, now = _measure(session), active(session)
    return {
        "active": now.name, "repeats": REPEATS, "complete": complete(session), "titles": STAGES,
        "check": {"grams": CHECK_G, "mass_kg": (CHECK_G + float(station.get("statics.hook_mass_g"))) / 1e3,
                  "hole_mm": float(station.get("dynamics.hole_mm")), "plate_mm": round(1e3 * pair[0].plate.thickness, 1)},
        "drift_limit_n": measured.ZERO_DRIFT_N, "force_limit_n": float(station.get("dynamics.force_limit_n")),
        "cases": {case.name: {"stage": stage(cases[case.name]), "check": (cases[case.name]["check"] or {}).get("rows"),
                              "checked": bool((cases[case.name]["check"] or {}).get("passed")),
                              "push_s": round(pushing.duration_s(case.depth, case.rake_deg, case.speed), 1),
                              "runs": [_run_payload(run) for run in cases[case.name]["runs"]],
                              "valid": min(REPEATS, len(_valid_runs(cases[case.name]))), "mean": _summary(cases[case.name])}
                  for case in pair},
    }


def measure_series(session: Session) -> Dict[str, object]:
    """The curves of the pushes that count."""
    result = {}
    for name, item in _measure(session).items():
        runs = []
        for run in item["runs"]:
            path = session.directory / run["dir"] / pushing.FORCES_CSV
            if run.get("result") and not run.get("discarded") and path.is_file():
                table = pushing.read_forces(path)
                runs.append({"number": run["number"], "valid": valid(run), **{key: _list(table[key]) for key in ("stroke_mm", *QUANTITIES)}})
        result[name] = runs
    return {"cases": result}


# --- step 7: comparison ----------------------------------------------------------------------------

def compare_payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or not session.fingerprint or not complete(session):
        return None
    pair, cases = chosen(session), _measure(session)
    simulation = simulation_payload(session) or {}
    simulated, fits = simulation.get("cases") or {}, bool(simulation.get("fits"))
    shown = []
    for case in pair:
        summary, theory, computed = _summary(cases[case.name]), _theory(case), simulated.get(case.name) or {}
        rows = []
        for key in (*QUANTITIES, "W"):
            value = summary[key]["mean"]
            row = {"key": key, "name": NAMES[key], "unit": UNITS[key], "theory": theory[key], "simulation": computed.get(key),
                   "measured": value, "spread": summary[key]["spread"], "simulation_error": _error(computed.get(key), value),
                   "theory_error": _error(theory[key], value), "passed": None}
            if key == "H" and fits and row["simulation_error"] is not None:
                row["passed"] = abs(row["simulation_error"]) <= SIMULATION_LIMIT_PERCENT
            rows.append(row)
        size = rows[0]["theory_error"]
        shown.append({**_case_payload(case), "rows": rows, "inertia": theory["inertia"], "same_order": size is not None and abs(size) <= THEORY_LIMIT_PERCENT})
    judged = [row["passed"] for case in shown for row in case["rows"] if row["passed"] is not None]
    notes = [] if fits else ["仿真用的是另一组沙的参数，与实验测量值的差别不作判定。"]
    if any(case.speed <= SLOW_M_S for case in pair):
        notes.append("推进速度为 10 mm/s 时，仿真计算值因计算误差偏低 5%～14%，不是速度的影响。")
    return {"cases": shown, "factor": session.progress()["condition"]["factor"], "fits": fits, "notes": notes,
            "limits": {"simulation": SIMULATION_LIMIT_PERCENT, "theory": THEORY_LIMIT_PERCENT},
            "window_mm": [1e3 * value for value in STEADY_WINDOW_M],
            "passed": all(judged) if judged else None}


def _error(value: Optional[float], reference: float) -> Optional[float]:
    """By how many percent the size of ``value`` is over that of the measured one; below -100: it points the other way."""
    if value is None or abs(reference) < 1e-9:
        return None
    return round(100.0 * (value / reference - 1.0), 1)


def _library(station: Station) -> Optional[sph_library.Library]:
    """The simulations, or None when they cannot be read: theory and measurement are worth showing without them."""
    try:
        return sph_library.load(library_dir(station))
    except ValueError:
        return None


def compare_series(session: Session, station: Station) -> Dict[str, object]:
    pair, runs = _need_cases(session), measure_series(session)["cases"]
    found, cases = _library(station), {}
    simulated = found is not None and all(case.name in found.names for case in pair)
    for case in pair:
        push = found.push(case.name) if simulated else None
        cases[case.name] = {"theory": {"stroke_mm": _list(1e3 * np.array(STROKES_M), 1), **_theory_curves(case)},
                            "simulation": {} if push is None else {"stroke_mm": _list(push.stroke_mm, 1), **{key: _list(push.curves[key]) for key in QUANTITIES}},
                            "runs": [run for run in runs[case.name] if run["valid"]][:REPEATS]}
    return {"cases": cases, "simulated": simulated, "class": class_table(session, station)}


def class_table(session: Session, station: Station) -> List[Dict[str, object]]:
    """All eight cases with what the groups measured on this computer with the same sand."""
    sand = _sand_payload(_need_cases(session)[0].sand)
    simulated = _library(station)
    values: Dict[str, List[float]] = {name: [] for name in CASES}
    for path in sorted(session.directory.parents[1].glob("*/*_e3*/session.json")):
        try:
            other = session if path.parent == session.directory else Session.load(path.parent)
            if other.experiment != "e3" or other.demo != session.demo:
                continue
            found: Dict[str, List[float]] = {}
            for fingerprint in list(other.data["progress"]):
                stored = other.progress(fingerprint).get("condition") or {}
                if stored.get("ok") and stored.get("sand") == sand:
                    for name, item in _measure(other, fingerprint).items():
                        if len(_valid_runs(item)) >= REPEATS:
                            found.setdefault(name, []).append(_summary(item)["H"]["mean"])
            for name, means in found.items():       # a group counts once, also with a case in two of its pairs
                values[name].append(float(np.mean(means)))
        except (ValueError, KeyError, TypeError):       # a file of another version is no reason to show none
            continue
    return [{**_case_payload(case), "theory": _theory(_with(case, sand))["H"],
             "simulation": round(simulated.push(name).means["H"], 3) if simulated is not None and name in simulated.names else None,
             "measured": round(float(np.mean(values[name])), 3) if values[name] else None, "groups": len(values[name])}
            for name, case in CASES.items()]


# --- the arm, for the status bar and for arming ----------------------------------------------------

def loaded_now(session: Session, sensor: Calibration, live: Mapping[str, np.ndarray], gravity: float) -> Optional[np.ndarray]:
    """The load on the plate from the live raw channel; None before the first unloaded reading."""
    zero = last_zero(session, sensor.origin)
    return None if zero is None else sensor.load(live, zero, gravity)


def live_forces(session: Session, sensor: Calibration, q_deg: np.ndarray, raw: np.ndarray) -> Optional[Dict[str, List[Optional[float]]]]:
    """H and V over the push distance while the arm pushes, for the curve that grows on the page."""
    cases = _measure(session)
    running = next(((name, run) for name, item in cases.items() for run in item["runs"] if _under_way(run)), None)
    if running is None:
        return None
    case, run = next(case for case in chosen(session) if case.name == running[0]), running[1]
    strokes = pushing.strokes_mm(q_deg, case, pushing.as_place(run["place"]))
    values = pushing.forces(sensor, raw, run["zero"], case.rake_deg)
    return {"stroke_mm": [None if np.isnan(value) else round(float(value), 2) for value in strokes],
            "H": _list(values[:, 0], 3), "V": _list(values[:, 1], 3)}


def where(q_deg: Sequence[float], session: Session, place: Place) -> Dict[str, bool]:
    """Whether a reading may be taken where the arm stands, and whether the push begins here."""
    case = active(session)
    ready = case is not None and pushing.ready_to_read(q_deg, case, place)
    return {"at_pose": ready, "at_start": ready and pushing.at_start(q_deg, case, place)}
