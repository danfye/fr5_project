"""All three experiments done once with the simulated arm, sensor and sand (a tool, not a unit test).

    python tests/desk_finished.py DIR

Leaves in DIR what the software keeps of them, for ``scripts/start_desk_demo.sh --finished``: every step of every
experiment can be opened there at once, which is what looking at the pages needs. Takes about half a minute.
"""

import argparse
import os
import sys
from pathlib import Path

from _desk_harness import DeskHarness
from _dynamics_harness import PAIR, DynamicsHarness
from _statics_harness import StaticsHarness
from _virtual_sensor import VirtualSensor
from desk_demo import MARK, STATION
from fr5desk import config

OPENS_WITH = ("e2", "simulation")       # the arm, curves and a full panel


def by_hand(value: float) -> float:
    """As a student writes it down: four digits, not all that the computer has."""
    return round(float(f"{value:.4g}"), 4)


class ByHand:
    def post(self, path, *args, **kwargs):
        if path.endswith("/handcalc"):
            body, *rest = args
            args = ({"values": {key: [by_hand(v) for v in value] for key, value in body["values"].items()}}, *rest)
        return super().post(path, *args, **kwargs)


class Statics(ByHand, StaticsHarness):
    """The readings without the way over the arm."""

    def calibrate(self):
        self.fill("calibration")
        return self.answer()

    def measure(self):
        return self.fill("measure")


class Kinematics(ByHand, DeskHarness):
    """With a sensor on the flange, as the calibration of the other two says."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.controller.sensor = VirtualSensor()


class Dynamics(ByHand, DynamicsHarness):
    pass


def make(root: Path) -> None:
    os.environ[config.DEMO_ENV] = "1"
    root.mkdir(parents=True, exist_ok=True)
    (root / MARK).write_text("Simulated arm and sensor; nothing here was measured.\n", encoding="utf-8")
    for key, kind in (("e1", Statics), ("e3", Dynamics), ("e2", Kinematics)):
        harness = kind(root, station_toml=STATION)
        try:
            harness.pair = list(PAIR)
            if harness.get("/api/state")["resume"]:
                harness.post("/api/session/resume")
            harness.post("/api/experiment", {"experiment": key})
            harness.walk_on("report")
            if key == OPENS_WITH[0]:
                harness.post("/api/step", {"step": OPENS_WITH[1]})
        finally:
            harness.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, metavar="DIR", help="a new directory")
    args = parser.parse_args()
    if args.directory.exists() and any(args.directory.iterdir()):
        parser.error(f"{args.directory} is not empty")
    make(args.directory)
    print(args.directory)
    return 0


if __name__ == "__main__":
    sys.exit(main())
