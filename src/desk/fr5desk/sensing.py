"""Readings of the force sensor: wait until arm and weights are at rest, then take a mean.

The rule is that of the calibration procedure (docs/hardware/六维力传感器标定规程.md section 5.1): for
``ft.QUIET_FOR_S`` no joint turns and the vertical force does not swing, then ``ft.READ_FOR_S`` of raw
samples are averaged; whatever disturbs them starts the wait again. One reading at a time; it runs in a
worker thread of the API and ends early with :meth:`Sensor.cancel`.
"""
from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from fr5lab import ft

POLL_S = 0.05
LIVE_MEAN_S = 0.3           # the number on the page
FRESH_S = 0.3               # the newest sample of a window may be this old
MIN_WINDOW_FRAMES = 15

# Why a reading waits, and what the student can do about it.
WAITING = {
    "stream": "没有实时数据，请检查控制器",
    "inactive": "传感器没有激活，请告诉老师",
    "away": "机械臂离开了读数的位置",
    "moving": "等机械臂停稳",
    "swinging": "等砝码停止摆动",
}


class Cancelled(Exception):
    """The reading was cancelled."""


@dataclass(frozen=True)
class Reading:
    """Mean of the raw channel over one quiet stretch, with where the arm was."""

    raw: Tuple[float, ...]
    raw_std: Tuple[float, ...]
    q_deg: Tuple[float, ...]
    flange: Tuple[float, ...]       # flange_cur_pos: x, y, z in mm, rx, ry, rz in degrees
    samples: int
    waited_s: float
    time: str

    def as_dict(self) -> Dict[str, object]:
        return {key: list(value) if isinstance(value, tuple) else value for key, value in asdict(self).items()}


def _mean(frames: Sequence[object], name: str) -> np.ndarray:
    return np.mean([frame.value(name) for frame in frames], axis=0)


class Sensor:
    """The raw channel of the stream ``frames(seconds)`` gives (:meth:`fr5desk.motion.Motion.recent_frames`)."""

    def __init__(self, frames: Callable[[float], List[object]]):
        self._frames = frames
        self._busy = threading.Lock()
        self._cancel = threading.Event()
        self.state: Optional[Dict[str, object]] = None      # of the reading in progress, for the page

    def live(self) -> Optional[Dict[str, np.ndarray]]:
        """Raw wrench and joint angles now, over the last LIVE_MEAN_S; None without data from an active sensor."""
        frames = self._frames(LIVE_MEAN_S)
        if not frames or not frames[-1].value("ft_sensor_active"):
            return None
        return {"raw": _mean(frames, "ft_sensor_raw_data"), "q_deg": np.array(frames[-1].value("jt_cur_pos"))}

    def cancel(self) -> None:
        self._cancel.set()

    @staticmethod
    def _waiting(window: Sequence[object], at_pose: Callable[[Sequence[float]], bool]) -> Optional[str]:
        """Why the last QUIET_FOR_S may not start or continue a reading; a key of WAITING."""
        span = window[-1].pc_time_s - window[0].pc_time_s if window else 0.0
        if len(window) < MIN_WINDOW_FRAMES or span < 0.7 * ft.QUIET_FOR_S or time.perf_counter() - window[-1].pc_time_s > FRESH_S:
            return "stream"
        if not all(frame.value("ft_sensor_active") for frame in window):
            return "inactive"
        if not at_pose(window[-1].value("jt_cur_pos")):
            return "away"
        return ft.unsettled(np.array([frame.value("actual_qd") for frame in window]),
                            np.array([frame.value("ft_sensor_raw_data")[2] for frame in window]))

    def read(self, key: str, at_pose: Callable[[Sequence[float]], bool], files: Optional[Path] = None) -> Reading:
        """Wait for rest and return the mean; the samples go to ``files`` (a CSV) when given.

        Raises Cancelled, or ValueError while another reading runs.
        """
        if not self._busy.acquire(blocking=False):
            raise ValueError("正在读数，请稍候")
        try:
            self._cancel.clear()
            started, wall, quiet_from = time.perf_counter(), datetime.now(), None
            while True:
                if self._cancel.is_set():
                    raise Cancelled
                frames = self._frames(ft.QUIET_FOR_S + ft.READ_FOR_S + 1.0)
                now = time.perf_counter()
                reason = self._waiting([frame for frame in frames if now - frame.pc_time_s <= ft.QUIET_FOR_S], at_pose)
                fraction = 0.0
                if reason is not None:
                    quiet_from = None
                else:
                    newest = frames[-1].pc_time_s
                    quiet_from = newest if quiet_from is None else quiet_from
                    fraction = min(1.0, (newest - quiet_from) / ft.READ_FOR_S)
                self.state = {"key": key, "reason": reason, "fraction": round(fraction, 2),
                              "text": WAITING[reason] if reason else "正在读数，请不要碰板和砝码",
                              "slow": reason is not None and now - started > ft.HINT_AFTER_S}
                if fraction >= 1.0:
                    break
                time.sleep(POLL_S)
            chosen = [frame for frame in frames if frame.pc_time_s >= quiet_from]
            if files is not None:
                self._save(files, chosen)
            raw = np.array([frame.value("ft_sensor_raw_data") for frame in chosen])
            return Reading(tuple(raw.mean(axis=0).tolist()), tuple(raw.std(axis=0).tolist()),
                           tuple(_mean(chosen, "jt_cur_pos").tolist()), tuple(chosen[-1].value("flange_cur_pos")),
                           len(chosen), round(quiet_from - started, 2), wall.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3])
        finally:
            self.state = None
            self._busy.release()

    @staticmethod
    def _save(path: Path, frames: Sequence[object]) -> None:
        from fr5lab.robot.state import write_state_csv      # needs the vendor SDK, as the frames did

        path.parent.mkdir(parents=True, exist_ok=True)
        write_state_csv(path, frames, frames[0])
