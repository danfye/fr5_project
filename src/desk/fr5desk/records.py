"""Session records: one directory per session, ``session.json`` and condition folders.

Layout (UI spec §8)::

    work/desk/sessions/<YYYYMMDD>/<HHMMSS>_<station>_<group>_<experiment>/
        session.json
        conditions/<fingerprint>/{condition.json, theory/, simulation/, real/<n>/, compare/}
        calibration/        (experiment 1: the readings of the students' sensor calibration)
        report/

Every student action is appended to ``events`` with a timestamp; nothing is deleted when the
condition changes (the old fingerprint's folder stays and the steps are marked for redo).
A session the software left unfinished can be opened again (:meth:`Session.load`,
:func:`unfinished`): ``session.json`` always holds everything up to the last action.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from fr5desk import config

SCHEMA = "fr5desk.session/1"

log = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now().isoformat(timespec="milliseconds")


def _safe(text: str) -> str:
    return re.sub(r"[^0-9A-Za-z\-]+", "-", str(text)).strip("-") or "x"


def write_json(path: Path, data: object) -> None:
    """Write via a temporary file so a crash never leaves a half-written JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    temporary.replace(path)


class Session:
    """The open session. ``data`` mirrors session.json; ``progress`` holds step results per fingerprint."""

    def __init__(self, directory: Path, data: Dict[str, object]):
        self.directory = directory
        self.data = data
        self._lock = threading.Lock()

    @classmethod
    def create(cls, sessions_root: Path, *, station_id: str, station_sha256: Optional[str], group: str,
               students: Sequence[str], experiment: str, commit: str) -> "Session":
        now = datetime.now()
        name = f"{now:%H%M%S}_{_safe(station_id)}_{_safe(group)}_{experiment}"
        directory = sessions_root / f"{now:%Y%m%d}" / name
        suffix = 1
        while directory.exists():
            suffix += 1
            directory = sessions_root / f"{now:%Y%m%d}" / f"{name}-{suffix}"
        directory.mkdir(parents=True)
        data = {
            "schema": SCHEMA,
            "station": station_id,
            "station_config_sha256": station_sha256,
            "group": str(group),
            "students": [str(item) for item in students],
            "experiment": experiment,
            "started_at": now.isoformat(timespec="seconds"),
            "software_commit": commit,
            "steps": {key: {"state": "pending", "completed_at": None} for key in config.STEP_KEYS[experiment]},
            "conditions": [],
            "current_condition": None,
            "progress": {},
            "events": [],
        }
        if config.demo():
            data["demo"] = True
        session = cls(directory, data)
        session.event("session_started", group=str(group), students=len(students))
        return session

    @classmethod
    def load(cls, directory: Path) -> "Session":
        """The session in ``directory`` as its last action left it; ValueError when its file cannot be used."""
        try:
            data = json.loads((directory / "session.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ValueError(f"{directory.name}/session.json 读不出来：{error}")
        kinds = {"group": str, "students": list, "started_at": str, "steps": dict, "conditions": list,
                 "progress": dict, "events": list}
        if not isinstance(data, dict) or data.get("schema") != SCHEMA or data.get("experiment") not in config.STEPS \
                or not all(isinstance(data.get(key), kind) for key, kind in kinds.items()) \
                or data.get("current_condition") not in (None, *data["conditions"]):
            raise ValueError(f"{directory.name}/session.json 的内容不完整")
        return cls(directory, data)

    @property
    def id(self) -> str:
        return f"{self.directory.parent.name}/{self.directory.name}"

    @property
    def experiment(self) -> str:
        return str(self.data["experiment"])

    @property
    def demo(self) -> bool:
        """Recorded with a simulated arm and sensor."""
        return bool(self.data.get("demo"))

    @property
    def group(self) -> str:
        return str(self.data["group"])

    def event(self, kind: str, **content: object) -> None:
        with self._lock:
            self.data["events"].append({"time": _now(), "type": kind, **content})
            self._save()

    def save(self) -> None:
        with self._lock:
            self._save()

    def _save(self) -> None:
        write_json(self.directory / "session.json", self.data)

    def enter_step(self, key: str) -> None:
        self.event("step", step=key)

    def last_step(self) -> str:
        """The step the student was on (the first until another one was entered)."""
        keys = config.STEP_KEYS[self.experiment]
        steps = [event.get("step") for event in self.data["events"] if event.get("type") == "step"]
        return steps[-1] if steps and steps[-1] in keys else keys[0]

    # Step completion log; gating reads the per-condition results through progress().
    def complete_step(self, key: str, fingerprint: Optional[str] = None) -> None:
        """Record the latest completion of a step and the condition it was completed for."""
        with self._lock:
            self.data["steps"][key] = {"state": "done", "completed_at": _now(),
                                       "condition": fingerprint or self.fingerprint}
            self._save()

    # Conditions and their results.
    def set_condition(self, fingerprint: str, canonical: Dict[str, object]) -> bool:
        """Make ``fingerprint`` current; True when it differs from the previous one (later steps need redo)."""
        with self._lock:
            changed = self.data["current_condition"] != fingerprint
            if fingerprint not in self.data["conditions"]:
                self.data["conditions"].append(fingerprint)
                write_json(self.condition_dir(fingerprint) / "condition.json", canonical)
            self.data["current_condition"] = fingerprint
            self.data["progress"].setdefault(fingerprint, {})
            self._save()
        return changed

    @property
    def fingerprint(self) -> Optional[str]:
        return self.data["current_condition"]

    def condition_dir(self, fingerprint: Optional[str] = None) -> Path:
        fingerprint = fingerprint or self.fingerprint
        if fingerprint is None:
            raise ValueError("还没有选定工况")
        return self.directory / "conditions" / fingerprint

    def progress(self, fingerprint: Optional[str] = None) -> Dict[str, object]:
        """Results recorded for a condition (handcalc tries, theory, simulation, runs, comparison)."""
        fingerprint = fingerprint or self.fingerprint
        if fingerprint is None:
            return {}
        return self.data["progress"].setdefault(fingerprint, {})

    # A task that outlives a request (theory, simulation, a run, the comparison) passes the
    # fingerprint it started with: the student may pick another condition before it ends.
    def update_progress(self, *, fingerprint: Optional[str] = None, **values: object) -> None:
        with self._lock:
            self.progress(fingerprint).update(values)
            self._save()

    def real_runs(self, fingerprint: Optional[str] = None) -> List[Dict[str, object]]:
        return list(self.progress(fingerprint).get("runs", []))

    def add_run(self, run: Dict[str, object], fingerprint: Optional[str] = None) -> None:
        with self._lock:
            self.progress(fingerprint).setdefault("runs", []).append(run)
            self._save()

    def next_run_dir(self, fingerprint: Optional[str] = None) -> Path:
        return self._next_dir("real", len(self.progress(fingerprint).get("runs", [])) + 1, fingerprint)

    def next_start_dir(self, fingerprint: Optional[str] = None) -> Path:
        """Where one move to the start keeps its 20004 data and stops."""
        return self._next_dir("start", 1, fingerprint)

    def _next_dir(self, kind: str, index: int, fingerprint: Optional[str]) -> Path:
        while True:
            directory = self.condition_dir(fingerprint) / kind / f"{index:02d}"
            if not directory.exists():
                return directory
            index += 1

    def relative(self, path: Path) -> str:
        return Path(path).resolve().relative_to(self.directory.resolve()).as_posix()

    def summary(self) -> Dict[str, object]:
        return {
            "id": self.id,
            "group": self.data["group"],
            "students": list(self.data["students"]),
            "experiment": self.data["experiment"],
            "started_at": self.data["started_at"].replace("T", " "),
            "events": len(self.data["events"]),
            "dir": str(self.directory),
        }


def unfinished(sessions_root: Path) -> Optional[Session]:
    """The latest session anything was done in, when it has no report for its condition yet.

    One without quiz answers is passed over: somebody typed the numbers after a crash and holds nothing.
    An earlier one than that is never offered; it would not be 「上次」.
    """
    for directory in sorted((path.parent for path in Path(sessions_root).glob("*/*/session.json")), reverse=True):
        try:
            session = Session.load(directory)
            if session.demo != config.demo():
                continue
            if session.data.get("quiz"):
                return None if session.progress().get("report") else session
        except Exception as error:      # whatever is wrong with the file, the software has to start
            log.warning("上次的实验不能继续：%s", error)
            return None
    return None
