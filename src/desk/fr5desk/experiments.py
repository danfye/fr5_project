"""The experiments behind one interface: what the routes and the snapshot need of the module of each.

``Statics`` is experiment 1, ``Kinematics`` experiment 2, ``Dynamics`` experiment 3. They hold the station and
the calibration of the force sensor for the plate they use; the session is an argument everywhere.
"""
from __future__ import annotations

from functools import partial
from typing import Callable, Dict, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5desk import (calibration, compare, dynamics, dynamics_results, kinematics, kinematics_results, pushing, results, statics,
                     statics_results)
from fr5desk.calibration import Attachment, Calibration
from fr5desk.records import Session
from fr5desk.station import Station
from fr5lab.experiments.statics.presets import MEASURE_POSE_DEG

Progress = Callable[[Dict[str, object]], None]


def _done_elsewhere(session: Session, real_done: Callable[[Mapping[str, object], str], bool]) -> Tuple[str, ...]:
    """Steps finished for another condition than the current one."""
    done = set()
    for fingerprint, other in list(session.data["progress"].items()):
        if fingerprint == session.fingerprint:
            continue
        done.update(key for key, stored in (("handcalc", "handcalc"), ("theory", "theory"), ("compare", "compared"), ("report", "report"))
                    if other.get(stored))
        if (other.get("simulation") or {}).get("state") == "done":
            done.add("simulation")
        if real_done(other, fingerprint):
            done.add("real")
    return tuple(done)


class _WithResults:
    """The last step: ``parts`` of the experiment's own module as a page and as files."""

    station: Station
    parts: Callable[[Session, Station], Sequence[results.Part]]

    @staticmethod
    def condition_name(session: Session) -> str:
        """For the names of the files; empty where the condition has no short name."""
        return ""

    def render(self, session: Session) -> str:
        return results.render(session, self.station, self.parts(session, self.station))

    def export(self, session: Session, printed: bool) -> Dict[str, object]:
        return results.export(session, self.station, self.parts(session, self.station), self.condition_name(session), printed)


class _WithSensor(_WithResults):
    """What an experiment with a plate on the force sensor adds."""

    attachment: Attachment

    def __init__(self, station: Station, sensor: Optional[Calibration] = None):
        self.station = station
        self.sensor = sensor

    @property
    def gravity(self) -> float:
        return float(self.station.get("statics.g_m_s2"))


class Kinematics(_WithResults):
    key = "e2"
    parts = staticmethod(kinematics_results.parts)
    condition_name = staticmethod(kinematics_results.condition_name)
    attachment: Optional[Attachment] = None
    goal = "起点"           # where the arm is moved to before anything is measured
    series = {"condition": kinematics.condition_series, "theory": kinematics.theory_series,
              "simulation": kinematics.simulation_series, "compare": compare.series}
    submit_quiz = staticmethod(kinematics.submit_quiz)
    submit_handcalc = staticmethod(kinematics.submit_handcalc)
    run_theory = staticmethod(kinematics.run_theory)
    run_simulation = staticmethod(kinematics.run_simulation)
    outdated = staticmethod(compare.outdated)

    def __init__(self, station: Station, sensor: Optional[Calibration] = None):
        self.station = station

    @property
    def _allow_slow(self) -> bool:
        return bool(self.station.get("motion.allow_slow"))

    def page(self, session: Optional[Session]) -> Dict[str, object]:
        """This experiment's part of the snapshot."""
        return {
            "prepare": kinematics.prepare_payload(session),
            **kinematics.presets_payload(self._allow_slow),
            "condition": kinematics.condition_payload(session),
            "handcalc": kinematics.handcalc_payload(session) if session and session.fingerprint else None,
            "theory": kinematics.theory_payload(session),
            "simulation": kinematics.simulation_payload(session),
            "compare": compare.payload(session),
        }

    def gate(self, session: Session) -> Dict[str, object]:
        progress = session.progress() if session.fingerprint else {}
        collision = (progress.get("simulation") or {}).get("collision") or {}
        return {
            "handcalc_remaining": kinematics.handcalc_remaining(session) if session.fingerprint else None,
            "simulation_collision": None if collision.get("ok", True) else collision.get("message"),
            "completed_runs": kinematics.completed_runs(session) if session.fingerprint else 0,
            "done_elsewhere": _done_elsewhere(session, lambda other, _: any(
                run.get("outcome") == "completed" for run in other.get("runs", []))),
        }

    def set_condition(self, session: Session, payload: Dict[str, object]) -> Tuple[bool, bool, str]:
        """Whether it changed, whether it can be used, and what to tell the student."""
        changed = kinematics.set_condition(session, payload, self._allow_slow)
        stored = kinematics.condition_payload(session)
        return changed, bool(stored["ok"]), (f"已确定工况 {stored['preset']}" if stored["ok"]
                                             else f"工况 {stored['preset']} 的参数不能用")

    def recheck_condition(self, session: Session) -> None:
        kinematics.recheck_condition(session, self._allow_slow)

    def reopen(self, session: Session) -> None:
        kinematics.reopen(session, self._allow_slow)

    @staticmethod
    def finish_run(session: Session, fingerprint: str, record) -> Tuple[str, str]:
        """Put a finished trajectory into the records; what to tell the student and how."""
        summary = kinematics.finish_run(session, fingerprint, record)
        if summary["outcome"] == "completed":
            return f"第 {summary['index']} 次运行完成", "info"
        return f"第 {summary['index']} 次运行中断：{summary['reason']}", "warn"

    def refresh(self, session: Session) -> None:
        """Bring the comparison to the latest complete run."""
        compare.build(session, compare.default_run(session))


class Statics(_WithSensor):
    key = "e1"
    parts = staticmethod(statics_results.parts)
    attachment = calibration.HOLES
    goal = "测量位形"
    series = {"simulation": statics.simulation_series}
    submit_quiz = staticmethod(statics.submit_quiz)
    submit_handcalc = staticmethod(statics.submit_handcalc)
    run_theory = staticmethod(statics.run_theory)

    def page(self, session: Optional[Session]) -> Dict[str, object]:
        return {
            "prepare": statics.prepare_payload(session),
            "form": statics.form(self.station),
            "condition": statics.condition_payload(session),
            "handcalc": statics.handcalc_payload(session),
            "theory": statics.theory_payload(session),
            "simulation": statics.simulation_payload(session),
            "calibration": statics.calibration_payload(session, self.station, self.sensor) if session else None,
            "measure": statics.measure_payload(session, self.station) if session else None,
            "compare": statics.compare_payload(session),
        }

    def gate(self, session: Session) -> Dict[str, object]:
        chosen = session.fingerprint
        return {
            "handcalc_remaining": statics.handcalc_remaining(session) if chosen else None,
            # What is measured stays open after the teacher calibrated again; new readings are refused one by one.
            "sensor_checked": statics.sensor_checked(session, self.station, self.sensor)
            or bool(chosen) and statics.measured(session),
            "calibration_done": statics.calibration_done(session),
            "completed_runs": int(bool(chosen) and statics.measured(session)),
            "done_elsewhere": _done_elsewhere(session, lambda _, fingerprint: statics.measured(session, fingerprint)),
        }

    def set_condition(self, session: Session, payload: Dict[str, object]) -> Tuple[bool, bool, str]:
        changed = statics.set_condition(session, payload, self.station, self.sensor.frame.psi0_deg if self.sensor else 0.0)
        ok = bool(statics.condition_payload(session)["ok"])
        return changed, ok, "已确定工况" if ok else "这组挂法不能用"

    def recheck_condition(self, session: Session) -> None:
        statics.renew(session, self.sensor)
        statics.recheck_condition(session, self.station, self.sensor)

    def reopen(self, session: Session) -> None:
        statics.reopen(session, self.station, self.sensor)

    @staticmethod
    def where(session: Session, q_deg: Sequence[float]) -> Dict[str, bool]:
        """Whether a reading may be taken where the arm stands."""
        return {"at_pose": calibration.at_pose(q_deg, MEASURE_POSE_DEG)}

    def load_now(self, session: Session, live: Mapping[str, np.ndarray]) -> Optional[np.ndarray]:
        """What pulls on the plate now, None before the first unloaded reading."""
        return statics.load_now(session, self.sensor, live, self.gravity)

    def has_zero(self, session: Session) -> bool:
        """Whether readings began on this plate: from then on weights may hang on it."""
        return self.sensor is not None and statics.last_zero(session, self.sensor.origin) is not None

    def run_simulation(self, session: Session, fingerprint: str, progress: Progress) -> None:
        statics.run_simulation(session, fingerprint, progress, self.sensor)

    @staticmethod
    def outdated(session: Session) -> bool:
        return False        # the comparison is computed from the readings whenever it is shown


class Dynamics(_WithSensor):
    key = "e3"
    parts = staticmethod(dynamics_results.parts)
    attachment = calibration.PUSH
    goal = "起点"
    submit_quiz = staticmethod(dynamics.submit_quiz)
    submit_handcalc = staticmethod(dynamics.submit_handcalc)
    run_theory = staticmethod(dynamics.run_theory)

    @property
    def series(self) -> Dict[str, Callable[[Session], Dict[str, object]]]:
        return {"theory": dynamics.theory_series, "measure": dynamics.measure_series,
                "simulation": partial(dynamics.simulation_series, station=self.station, sensor=self.sensor),
                "compare": partial(dynamics.compare_series, station=self.station)}

    @property
    def place(self) -> pushing.Place:
        return pushing.place_of(self.station, self.sensor)

    def page(self, session: Optional[Session]) -> Dict[str, object]:
        return {
            "prepare": dynamics.prepare_payload(session),
            "form": dynamics.form(self.station),
            "condition": dynamics.condition_payload(session),
            "handcalc": dynamics.handcalc_payload(session),
            "theory": dynamics.theory_payload(session),
            "simulation": dynamics.simulation_payload(session),
            "measure": dynamics.measure_payload(session, self.station) if session else None,
            "compare": dynamics.compare_payload(session),
        }

    def gate(self, session: Session) -> Dict[str, object]:
        chosen = session.fingerprint
        way = (dynamics.simulation_payload(session) or {}).get("collision") or {}
        return {
            "handcalc_remaining": dynamics.handcalc_remaining(session) if chosen else None,
            "simulation_collision": None if way.get("ok", True) else way.get("message"),
            "completed_runs": int(bool(chosen) and dynamics.complete(session)),
            "done_elsewhere": _done_elsewhere(session, lambda _, fingerprint: dynamics.complete(session, fingerprint)),
        }

    def set_condition(self, session: Session, payload: Dict[str, object]) -> Tuple[bool, bool, str]:
        changed = dynamics.set_condition(session, payload, self.station)
        ok = bool(dynamics.condition_payload(session)["ok"])
        return changed, ok, "已确定工况" if ok else "这两个工况不能用"

    def recheck_condition(self, session: Session) -> None:
        dynamics.recheck_condition(session, self.station, self.sensor)

    def reopen(self, session: Session) -> None:
        dynamics.reopen(session, self.station, self.sensor)

    def run_simulation(self, session: Session, fingerprint: str, progress: Progress) -> None:
        dynamics.run_simulation(session, fingerprint, progress, self.station, self.sensor)

    @staticmethod
    def outdated(session: Session) -> bool:
        return False        # as in experiment 1

    def where(self, session: Session, q_deg: Sequence[float]) -> Dict[str, bool]:
        return dynamics.where(q_deg, session, self.place)

    def load_now(self, session: Session, live: Mapping[str, np.ndarray]) -> Optional[np.ndarray]:
        return dynamics.loaded_now(session, self.sensor, live, self.gravity)

    def finish_run(self, session: Session, fingerprint: str, record) -> Tuple[str, str]:
        try:
            return dynamics.finish_push(session, fingerprint, record, self.sensor)
        except Exception:           # the next push must not wait for this one
            dynamics.end_unfinished(session, fingerprint, "这次的数据没有保存好")
            raise


EXPERIMENTS = {item.key: item for item in (Statics, Kinematics, Dynamics)}
