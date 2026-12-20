#!/usr/bin/env python3
"""FR5 launcher: check / start / stop / status / logs for the 8094 page, desk for the desktop software.

Start and stop delegate to scripts/start_web.sh and scripts/stop_web.sh, desk to scripts/start_desk.sh.
Settings come from the environment (FR5_WEB_HOST, FR5_WEB_PORT, FR5_PYTHON, FR5_SIM_ENGINE,
FR5_STATION_CONFIG).
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional, Tuple
from urllib.request import urlopen

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "scripts"
LOG_FILE = REPO_ROOT / "work" / "logs" / "web_8094.log"
CHRONO_DIR = REPO_ROOT / "src" / "sim" / "vendor" / "chrono8"
HOST = os.environ.get("FR5_WEB_HOST", "127.0.0.1")
PORT = int(os.environ.get("FR5_WEB_PORT", "8094"))
PYTHON = os.environ.get("FR5_PYTHON", "python3")

REQUIRED_PATHS = [
    "src/fr5lab",
    "src/web/app.py",
    "src/sim",
    "src/robot/vendor/akai_fr_xmlrpc",
    "scripts/start_web.sh",
    "scripts/stop_web.sh",
    "src/desk/app.py",
    "scripts/start_desk.sh",
]


def get_json(path: str, timeout: float = 2.5) -> Optional[dict]:
    try:
        with urlopen("http://{}:{}{}".format(HOST, PORT, path), timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        return None


def port_in_use() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((HOST, PORT)) == 0


def probe(code: str) -> str:
    """Run `code` in the target interpreter; return its stdout, or '' if it failed."""
    result = subprocess.run([PYTHON, "-c", code], capture_output=True, text=True, cwd=str(REPO_ROOT))
    return result.stdout.strip() if result.returncode == 0 else ""


DESK_PROBE = ("JSON.stringify({ready: window.fr5desk.ready, meshes: window.fr5desk.sceneMeshCount(),"
              " webgl: window.fr5desk.webgl, font: getComputedStyle(document.body).fontFamily.split(',')[0]})")


def desk_page_check() -> Tuple[bool, str]:
    """Start the desktop app offscreen without a station (no 20004, no arm), load the page and run JavaScript."""
    with tempfile.TemporaryDirectory(prefix="fr5_launcher_desk_") as tmp:
        shot = Path(tmp) / "page.png"
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", FR5_STATION_CONFIG=str(Path(tmp) / "none.toml"))
        env.pop("FR5DESK_TOKEN", None)
        try:
            result = subprocess.run(
                [PYTHON, str(REPO_ROOT / "src" / "desk" / "app.py"), "--port", "0", "--work-dir", str(Path(tmp) / "work"),
                 "--size", "1366x768", "--screenshot", str(shot), "--eval", DESK_PROBE, "--timeout", "60"],
                env=env, capture_output=True, text=True, timeout=120)
            page = json.loads(shot.with_suffix(".json").read_text(encoding="utf-8")) if result.returncode == 0 else None
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            return False, "desktop page offscreen: " + str(error)
    if not page:
        return False, "desktop page offscreen: app exited with {} ({})".format(
            result.returncode, (result.stderr.strip().splitlines() or ["no output"])[-1])
    good = bool(page.get("ready")) and page.get("meshes") == 8
    return good, "desktop page offscreen: ready={ready}, meshes={meshes}, WebGL={webgl}, font {font}".format(**page)


def cjk_fonts() -> str:
    """Chinese font families fontconfig offers (QtWebEngine renders through fontconfig)."""
    try:
        listed = subprocess.run(["fc-list", ":lang=zh", "family"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""
    families = {name.strip() for line in listed.splitlines() for name in line.split(",") if name.strip()}
    if "Noto Sans CJK SC" in families:
        return "Noto Sans CJK SC"
    return ", ".join(sorted(families)[:3])


def run_script(name: str, *args: str) -> int:
    return subprocess.call([str(SCRIPTS / name), *args])


def command_check(_: argparse.Namespace) -> int:
    ok = True

    def report(good: bool, text: str) -> None:
        nonlocal ok
        ok = ok and good
        print("[{}] {}".format("ok" if good else "FAIL", text))

    version = probe("import sys; print('%d.%d' % sys.version_info[:2])")
    report(bool(version) and tuple(map(int, version.split("."))) >= (3, 8), "python {} ({})".format(version or "?", PYTHON))
    missing = [rel for rel in REQUIRED_PATHS if not (REPO_ROOT / rel).exists()]
    report(not missing, "repository layout" + (": missing " + ", ".join(missing) if missing else ""))

    fr5lab = probe("import fr5lab; print(fr5lab.__file__)")
    report(bool(fr5lab), "fr5lab " + (fr5lab or "not importable (python3 -m pip install --no-deps -e .)"))

    chrono = probe(
        "import sys; sys.path.insert(0, sys.argv[1]); import pychrono; print(pychrono.__file__)".replace(
            "sys.argv[1]", repr(str(CHRONO_DIR))
        )
    )
    engine = os.environ.get("FR5_SIM_ENGINE", "auto")
    chosen = ("chrono" if chrono else "preview") if engine == "auto" else engine
    print("[{}] vendored PyChrono {}; FR5_SIM_ENGINE={} -> {}".format(
        "ok" if chrono else "--", chrono or "not importable", engine, chosen))
    if chosen == "chrono" and not chrono:
        report(False, "FR5_SIM_ENGINE=chrono needs PyChrono")

    sdk = probe("import akai_fr_xmlrpc; print(akai_fr_xmlrpc.__file__)")
    vendored = bool(sdk) and "src/sim" not in Path(sdk).as_posix()
    report(vendored, "akai_fr_xmlrpc " + (sdk or "not importable (scripts/install_robot_sdk.sh)")
           + ("" if vendored or not sdk else " (expected the vendored install, not src/sim)"))

    desk = probe("import PySide6, aiohttp, tomli_w; import PySide6.QtWebEngineWidgets; "
                 "print(PySide6.__version__, aiohttp.__version__)")
    report(bool(desk), "desktop software: PySide6/QtWebEngine, aiohttp " + (desk or "not importable (src/sim/environment.yml)"))
    if desk:
        report(*desk_page_check())
    fonts = cjk_fonts()
    report(bool(fonts), "Chinese fonts: " + (fonts or "no Noto Sans CJK SC / CJK font found by fontconfig (fonts-noto-cjk)"))
    station = probe("import sys; sys.path.insert(0, 'src/desk'); from fr5desk import station; s = station.load(); "
                    "print(s.path, '|', '；'.join(s.problems) or ('接实机' if s.robot_enabled else '未接实机'))")
    print("[{}] station config {}".format("ok" if station and "|" in station and "没有" not in station else "--",
                                          station or "unreadable"))

    if not port_in_use():
        print("[ok] port {}:{} is free".format(HOST, PORT))
    elif get_json("/api/status") is not None:
        print("[ok] port {}:{} is serving the FR5 page".format(HOST, PORT))
    else:
        report(False, "port {}:{} is taken by something else".format(HOST, PORT))
    return 0 if ok else 1


def command_start(args: argparse.Namespace) -> int:
    return run_script("start_web.sh", *(["--foreground"] if args.foreground else []))


def command_stop(_: argparse.Namespace) -> int:
    return run_script("stop_web.sh")


def command_status(_: argparse.Namespace) -> int:
    status = get_json("/api/status")
    if status is None:
        print("not running: nothing answers on http://{}:{}/".format(HOST, PORT))
        return 1
    print("running: http://{}:{}/".format(HOST, PORT))
    kinematics = get_json("/api/kinematics/status") or {}
    for label, payload in (("simulation", status), ("kinematics", kinematics)):
        state = payload.get("state") if isinstance(payload.get("state"), dict) else {}
        engine = payload.get("engine") or state.get("engine")
        print("{}: running={} job={}{}".format(
            label, bool(payload.get("running")), payload.get("jobId"), " engine={}".format(engine) if engine else ""))
    return 0


def command_desk(args: argparse.Namespace) -> int:
    return run_script("start_desk.sh", *args.desk_args)


def command_logs(args: argparse.Namespace) -> int:
    if not LOG_FILE.exists():
        print("no log file: {}".format(LOG_FILE))
        return 1
    lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    print("\n".join(lines[-args.lines:]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FR5 launcher (8094 page and desktop software)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="check environment and port").set_defaults(func=command_check)
    start = sub.add_parser("start", help="run scripts/start_web.sh")
    start.add_argument("--foreground", action="store_true", help="run in the foreground")
    start.set_defaults(func=command_start)
    sub.add_parser("stop", help="run scripts/stop_web.sh").set_defaults(func=command_stop)
    sub.add_parser("status", help="query /api/status").set_defaults(func=command_status)
    desk = sub.add_parser("desk", help="run scripts/start_desk.sh (the desktop software); other arguments pass on")
    desk.add_argument("desk_args", nargs=argparse.REMAINDER)
    desk.set_defaults(func=command_desk)
    logs = sub.add_parser("logs", help="tail work/logs/web_8094.log")
    logs.add_argument("-n", "--lines", type=int, default=80)
    logs.set_defaults(func=command_logs)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
