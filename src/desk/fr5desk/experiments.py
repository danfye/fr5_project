"""The experiments behind one interface: what the routes and the snapshot need of :mod:`kinematics` and :mod:`statics`.

``Kinematics`` is experiment 2, ``Statics`` experiment 1. Both hold the station and the calibration of the
force sensor in use; the session is an argument everywhere.
"""
from __future__ import annotations

from typing import Callable, Dict, Mapping, Optional, Tuple

from fr5desk import compare, kinematics, report, statics, statics_report
from fr5desk.calibration import Calibration
from fr5desk.records import Session
from fr5desk.station import Station

Progress = Callable[[Dict[str, object]], None]


def _done_elsewhere(session: Session, real_done: Callable[[Mapping[str, object], str], bool]) -> Tuple[str, ...]:
    """Steps finished for another condition than the current one."""
    done = set()
    for fingerprint, other in list(session.data["progress"].items()):
        if fingerprint == session.fingerprint:
            continue
        done.update(key for key in ("handcalc", "theory", "compare", "report") if other.get(key))
        if (other.get("simulation") or {}).get("state") == "done":
            done.add("simulation")
        if real_done(other, fingerprint):
            done.add("real")
    return tuple(done)


class Kinematics:
    key = "e2"
    series = {"condition": kinematics.condition_series, "theory": kinematics.theory_series,
              "simulation": kinematics.simulation_series, "compare": compare.series}
    submit_quiz = staticmethod(kinematics.submit_quiz)
    submit_handcalc = staticmethod(kinematics.submit_handcalc)
    run_theory = staticmethod(kinematics.run_theory)
    run_simulation = staticmethod(kinematics.run_simulation)
    outdated = staticmethod(compare.outdated)
    set_analysis = staticmethod(compare.set_analysis)

    def __init__(self, station: Station, sensor: Optional[Calibration] = None):
        self.station = station

    @property
    def _allow_slow(self) -> bool:
        return bool(self.station.get("motion.allow_slow"))

    def page(self, session: Optional[Session]) -> Dict[str, object]:
        """This experiment's part of the snapshot."""
        page = {
            "prepare": kinematics.prepare_payload(session),
            **kinematics.presets_payload(self._allow_slow),
            "condition": kinematics.condition_payload(session),
            "handcalc": kinematics.handcalc_payload(session) if session and session.fingerprint else None,
            "theory": kinematics.theory_payload(session),
            "simulation": kinematics.simulation_payload(session),
            "compare": compare.payload(session),
        }
        return {**page, "report_outline": report.outline(session, page["condition"], page["handcalc"], page["theory"],
                                                         page["simulation"], page["compare"])}

    def gate(self, session: Session) -> Dict[str, object]:
        progress = session.progress() if session.fingerprint else {}
        collision = (progress.get("simulation") or {}).get("collision") or {}
        return {
            "handcalc_remaining": kinematics.handcalc_remaining(session) if session.fingerprint else None,
            "simulation_collision": None if collision.get("ok", True) else collision.get("message"),
            "completed_runs": kinematics.completed_runs(session) if session.fingerprint else 0,
            "analysis_done": compare.analysis_done(session) if session.fingerprint else False,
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

    def refresh(self, session: Session) -> None:
        """Bring the comparison to the latest complete run."""
        compare.build(session, compare.default_run(session))

    def render(self, session: Session) -> str:
        return report.render(session, self.station)

    def export(self, session: Session) -> Dict[str, object]:
        return report.export(session, self.station)


class Statics:
    key = "e1"
    series = {"simulation": statics.simulation_series}
    submit_quiz = staticmethod(statics.submit_quiz)
    submit_handcalc = staticmethod(statics.submit_handcalc)
    run_theory = staticmethod(statics.run_theory)
    set_analysis = staticmethod(statics.set_analysis)

    def __init__(self, station: Station, sensor: Optional[Calibration] = None):
        self.station = station
        self.sensor = sensor

    def page(self, session: Optional[Session]) -> Dict[str, object]:
        page = {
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
        return {**page, "report_outline": statics_report.outline(session, page)}

    def gate(self, session: Session) -> Dict[str, object]:
        chosen = session.fingerprint
        return {
            "handcalc_remaining": statics.handcalc_remaining(session) if chosen else None,
            # What is measured stays open after the teacher calibrated again; new readings are refused one by one.
            "sensor_checked": statics.sensor_checked(session, self.station, self.sensor)
            or bool(chosen) and statics.measured(session),
            "calibration_done": statics.calibration_done(session),
            "completed_runs": int(bool(chosen) and statics.measured(session)),
            "analysis_done": bool(chosen) and statics.analysis_done(session),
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

    def run_simulation(self, session: Session, fingerprint: str, progress: Progress) -> None:
        statics.run_simulation(session, fingerprint, progress, self.sensor)

    @staticmethod
    def outdated(session: Session) -> bool:
        return False        # the comparison is computed from the readings whenever it is shown

    def render(self, session: Session) -> str:
        return statics_report.render(session, self.station)

    def export(self, session: Session) -> Dict[str, object]:
        return statics_report.export(session, self.station)


EXPERIMENTS = {item.key: item for item in (Statics, Kinematics)}
