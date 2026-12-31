"""The desktop software without a robot: a simulated arm, force sensor, weights and sand (a tool, not a unit test).

    scripts/start_desk_demo.sh [--finished] [--size 1920x1080]

Everything is the software itself; only the controller behind it is tests/_virtual_controller.py with the sensor
of tests/_virtual_sensor.py. The plate of the open experiment is on the sensor and the weights the page asks for
hang by themselves. Window and reports say that the data are not measured. Sessions, settings and the calibration are in work/desk_demo, apart from the real ones,
and marked as a demo's; the address of the controller is forced to this computer, so a demo never reaches a
real arm. ``--finished`` opens with all three experiments done (tests/desk_finished.py), so that every step can be
looked at; it works on a copy, and nothing of what is done in it is kept.
"""

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

from _support import REPO_ROOT
from _virtual_controller import CommandServer, VirtualArm, VirtualController
from _virtual_sensor import VirtualSensor, taught

from fr5desk import calibration, config, pushing, station as station_module
from fr5lab.experiments.dynamics.arm_path import Place

WORK = REPO_ROOT / "work" / "desk_demo"
FINISHED = REPO_ROOT / "work" / "desk_demo_finished"     # made when it is needed first; delete it to have it made again
MARK = "demo.txt"       # in a work directory that is a demo's
HOST = "127.0.0.1"
START = [6.545, -59.43, 35.74, -67.68, -85.87, -136.24]       # near the measuring pose and the starts of the experiments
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
    if snapshot["experiment"] == "e3":
        measure = snapshot["measure"]
        key = (sensor["reading"] or {}).get("key") or (measure and measure["cases"][measure["active"]]["stage"])
        return ((measure["check"]["grams"], (0, 0)),) if measure and key == "check" else ()
    part = snapshot["calibration"] if snapshot["current_step"] == "calibration" else snapshot["measure"]
    key = (sensor["reading"] or {}).get("key") or part["next"]      # a reading taken again is not the next one
    loads = next((step["loads"] for step in part["steps"] if step["key"] == key), ())
    return tuple((round(1000 * load["mass_kg"], 3), tuple(load["hole"])) for load in loads)


class Hands(threading.Thread):
    """Screws on the plate the open experiment needs and hangs what the page asks for."""

    def __init__(self, sensor, base, resume_token=None):
        """``resume_token``: go on with the experiments in the work directory before the page is there."""
        super().__init__(name="demo-hands", daemon=True)
        self.sensor, self.base, self.resume_token = sensor, base, resume_token
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # this computer, never a proxy
        self.done, self._hung, self._mounted = threading.Event(), (), None

    def mount(self, plate):
        """``plate`` of a snapshot; the box stands where the software has it."""
        if plate == self._mounted:
            return
        self._mounted = plate
        if plate["kind"] == calibration.PUSH.key:
            box = plate["box"]
            self.sensor.mount_push_plate(Place(tuple(box["start_mm"]), box["push_deg"], plate["psi0_deg"], plate["thickness_mm"]))
        else:
            self.sensor.mount_perforated_plate()

    def resume(self):
        request = urllib.request.Request(f"{self.base}/api/session/resume", data=b"{}", method="POST",
                                         headers={"Content-Type": "application/json", "X-FR5-Token": self.resume_token})
        with self._opener.open(request, timeout=20):
            self.resume_token = None

    def run(self):
        while not self.done.wait(0.2):
            try:
                if self.resume_token:
                    self.resume()
                with self._opener.open(f"{self.base}/api/state", timeout=2) as response:
                    snapshot = json.load(response)
                self.mount(snapshot["plate"])
                loads = wanted_loads(snapshot)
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
    """Settings and a calibration of the virtual sensor with either plate in ``work``; the path of the settings."""
    work.mkdir(parents=True, exist_ok=True)
    (work / MARK).write_text("Simulated arm and sensor; nothing here was measured.\n", encoding="utf-8")
    station_path = work / "station.toml"
    if not station_path.exists():
        station_path.write_text(STATION, encoding="utf-8")
    station = station_module.load(station_path)
    for plate in (calibration.PUSH, calibration.HOLES):
        try:
            ready = calibration.current(work / plate.folder) is not None
        except ValueError:          # of an earlier version
            ready = False
        if ready:
            continue
        if plate is calibration.PUSH:
            sensor.mount_push_plate(pushing.place_of(station, None))
        taught(station, sensor, plate).store(work / plate.folder)
        sensor.mount_perforated_plate()
    return station_path


def finished():
    """The directory with all three experiments done."""
    if not (FINISHED / MARK).exists():
        with tempfile.TemporaryDirectory(dir=FINISHED.parent, prefix=".desk_demo_") as folder:
            made = Path(folder) / FINISHED.name
            subprocess.run([sys.executable, str(Path(__file__).with_name("desk_finished.py")), str(made)], check=True,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen"}, stdout=subprocess.DEVNULL)
            made.rename(FINISHED)
    return FINISHED


def say(text):
    """To the terminal, and in a window when the demo was opened from its icon."""
    print(text, file=sys.stderr)
    if os.environ.get("DISPLAY") and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication(sys.argv[:1])
        app.setApplicationName("fr5-desk-demo")
        QMessageBox.information(None, config.APP_NAME, text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work-dir", type=Path, default=WORK, help="sessions and settings of the demo")
    parser.add_argument("--finished", action="store_true", help="open with all three experiments done; nothing is kept")
    parser.add_argument("--controller", default=HOST, metavar="ADDRESS",
                        help="address of this computer for the simulated controller (127.x.x.x)")
    args, shell_args = parser.parse_known_args()
    if not args.controller.startswith("127."):
        parser.error("the simulated controller is on this computer: 127.x.x.x")
    if args.finished:
        with tempfile.TemporaryDirectory(prefix="fr5_desk_demo_") as folder:
            shutil.copytree(finished(), folder, dirs_exist_ok=True)
            return run(args.controller, Path(folder), shell_args, resume=True)
    if args.work_dir != WORK and args.work_dir.exists() and any(args.work_dir.iterdir()) and not (args.work_dir / MARK).exists():
        parser.error(f"{args.work_dir} holds something else than a demo")
    return run(args.controller, args.work_dir, shell_args)


def run(address, work, shell_args, resume=False) -> int:
    os.environ[config.DEMO_ENV] = "1"
    try:
        controller = VirtualController(q=START, address=(address, 20004))
    except OSError:
        say("演示已经打开了，请使用已打开的窗口。")
        return 2
    controller.sensor = VirtualSensor()
    server = CommandServer(VirtualArm(controller), address=(address, 20003))
    station_path = prepare(work, controller.sensor)
    port = free_port()
    token = secrets.token_urlsafe(24)
    hands = Hands(controller.sensor, f"http://{HOST}:{port}", token if resume else None)
    hands.start()
    env = {**os.environ, "FR5_ROBOT_IP": address, config.TOKEN_ENV: token}
    try:
        return subprocess.run([sys.executable, str(REPO_ROOT / "src" / "desk" / "app.py"), "--port", str(port), "--station",
                               str(station_path), "--work-dir", str(work), *shell_args], env=env).returncode
    finally:
        hands.done.set()
        server.stop()
        controller.close()


if __name__ == "__main__":
    sys.exit(main())
