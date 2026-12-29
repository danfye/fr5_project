"""The desktop software without a robot: a simulated arm, force sensor and weights (a tool, not a unit test).

    scripts/start_desk_demo.sh [--size 1920x1080]

Everything is the software itself; only the controller behind it is tests/_virtual_controller.py with the sensor
of tests/_virtual_sensor.py. The weights the page asks for hang by themselves. Window and reports say that the
data are not measured. Sessions, settings and the calibration are in work/desk_demo, apart from the real ones,
and marked as a demo's; the address of the controller is forced to this computer, so a demo never reaches a
real arm.
"""

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

from _support import REPO_ROOT
from _virtual_controller import CommandServer, VirtualArm, VirtualController
from _virtual_sensor import VirtualSensor, taught

from fr5desk import calibration, config, station as station_module

WORK = REPO_ROOT / "work" / "desk_demo"
MARK = "demo.txt"       # in a work directory that is a demo's
HOST = "127.0.0.1"
START = [6.545, -59.43, 35.74, -67.68, -85.87, -136.24]       # near the measuring pose and the starts of experiment 2
STATION = """[station]
id = "demo"

[robot]
enabled = true
ip = "127.0.0.1"
"""


def wanted_loads(snapshot):
    """``(grams, hole)`` of what should hang on the plate now, hook included, by a snapshot of the backend."""
    sensor = snapshot["status"]["sensor"]
    if sensor is None or not sensor["at_pose"]:
        return ()
    if snapshot["procedure"] is not None:
        return ((calibration.SIGN_G, (0, 0)),) if snapshot["procedure"]["next"] == calibration.SIGN_KEY else ()
    part = snapshot["calibration"] if snapshot["current_step"] == "calibration" else snapshot["measure"]
    key = (sensor["reading"] or {}).get("key") or part["next"]      # a reading taken again is not the next one
    loads = next((step["loads"] for step in part["steps"] if step["key"] == key), ())
    return tuple((round(1000 * load["mass_kg"], 3), tuple(load["hole"])) for load in loads)


class Hands(threading.Thread):
    """Hangs on the virtual plate what the page asks for."""

    def __init__(self, sensor, url):
        super().__init__(name="demo-hands", daemon=True)
        self.sensor, self.url = sensor, url
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # this computer, never a proxy
        self.done, self._hung = threading.Event(), ()

    def run(self):
        while not self.done.wait(0.2):
            try:
                with self._opener.open(self.url, timeout=2) as response:
                    loads = wanted_loads(json.load(response))
            except (OSError, ValueError):       # not up yet, or closing
                continue
            if loads != self._hung:
                self._hung = loads
                self.sensor.hang(*loads)


def free_port():
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        return probe.getsockname()[1]


def prepare(work, sensor):
    """Settings and a calibration of the virtual sensor in ``work``; the path of the settings."""
    work.mkdir(parents=True, exist_ok=True)
    (work / MARK).write_text("Simulated arm and sensor; nothing here was measured.\n", encoding="utf-8")
    station_path, calibrations = work / "station.toml", work / "calibration"
    if not station_path.exists():
        station_path.write_text(STATION, encoding="utf-8")
    try:
        ready = calibration.current(calibrations) is not None
    except ValueError:          # of an earlier version
        ready = False
    if not ready:
        taught(station_module.load(station_path), sensor).store(calibrations)
    return station_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work-dir", type=Path, default=WORK, help="sessions and settings of the demo")
    parser.add_argument("--controller", default=HOST, metavar="ADDRESS",
                        help="address of this computer for the simulated controller (127.x.x.x)")
    args, shell_args = parser.parse_known_args()
    if not args.controller.startswith("127."):
        parser.error("the simulated controller is on this computer: 127.x.x.x")
    if args.work_dir != WORK and args.work_dir.exists() and any(args.work_dir.iterdir()) and not (args.work_dir / MARK).exists():
        parser.error(f"{args.work_dir} holds something else than a demo")
    os.environ[config.DEMO_ENV] = "1"
    try:
        controller = VirtualController(q=START, address=(args.controller, 20004))
    except OSError:
        print("演示已经打开，或端口 20004 被别的程序占用", file=sys.stderr)
        return 2
    controller.sensor = VirtualSensor()
    server = CommandServer(VirtualArm(controller), address=(args.controller, 20003))
    station_path = prepare(args.work_dir, controller.sensor)
    port = free_port()
    hands = Hands(controller.sensor, f"http://{HOST}:{port}/api/state")
    hands.start()
    env = {**os.environ, "FR5_ROBOT_IP": args.controller}
    try:
        return subprocess.run([sys.executable, str(REPO_ROOT / "src" / "desk" / "app.py"), "--port", str(port), "--station",
                               str(station_path), "--work-dir", str(args.work_dir), *shell_args], env=env).returncode
    finally:
        hands.done.set()
        server.stop()
        controller.close()


if __name__ == "__main__":
    sys.exit(main())
