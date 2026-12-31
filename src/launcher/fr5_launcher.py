#!/usr/bin/env python3
"""FR5 launcher: check this computer for the desktop software, open it, show its log.

    python3 src/launcher/fr5_launcher.py check | desk [arguments] | logs [-n 80]

The interpreter is FR5_PYTHON, else the one scripts/install_desktop_entry.sh remembered, else python3.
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
from typing import Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPO_ROOT / "scripts"
LOG_FILE = REPO_ROOT / "work" / "logs" / "desk.log"
CHRONO_DIR = REPO_ROOT / "src" / "sim" / "vendor" / "chrono8"
ENV_FILE = Path.home() / ".config" / "fr5" / "fr5-desk.env"


def interpreter() -> str:
    """The one scripts/start_desk.sh runs the software with."""
    if os.environ.get("FR5_PYTHON"):
        return os.environ["FR5_PYTHON"]
    lines = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.is_file() else []
    chosen = [line.split("=", 1)[1] for line in lines if line.startswith("FR5_PYTHON=")]
    return chosen[-1] if chosen and chosen[-1] else "python3"


PYTHON = interpreter()

REQUIRED_PATHS = [
    "src/fr5lab",
    "src/sim",
    "src/robot/vendor/akai_fr_xmlrpc",
    "src/desk/app.py",
    "scripts/start_desk.sh",
    "work/verified/sph_lib_v1/index.json",
]


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) != 0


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
        for name in ("FR5DESK_TOKEN", "DISPLAY", "WAYLAND_DISPLAY"):    # with a display Chromium asks it for OpenGL
            env.pop(name, None)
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
    report(bool(chrono), "vendored PyChrono " + (chrono or "not importable: the simulation steps need it (CPython 3.12)"))

    sdk = probe("import akai_fr_xmlrpc; print(akai_fr_xmlrpc.__file__)")
    vendored = bool(sdk) and "src/sim" not in Path(sdk).as_posix()
    report(vendored, "akai_fr_xmlrpc " + (sdk or "not importable (scripts/install_robot_sdk.sh)")
           + ("" if vendored or not sdk else " (expected the vendored install, not src/sim)"))

    desk = probe("import PySide6, aiohttp, tomli_w, openpyxl; import PySide6.QtWebEngineWidgets; "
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

    sand = (REPO_ROOT / "work" / "verified" / "sph_lib_v1" / "sand").is_dir()
    print("[{}] sand of experiment 3 {}".format(*(("ok", "present") if sand else
                                                  ("--", "missing: only the curves are shown (see work/README.md)"))))
    port = int(probe("import sys; sys.path.insert(0, 'src/desk'); from fr5desk import station; "
                     "print(station.load().control_port)") or 8095)
    print("[{}] port {} {}".format(*(("ok", port, "is free") if port_free(port) else
                                     ("--", port, "is in use: the desktop software is open, or another program has it"))))
    return 0 if ok else 1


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
    parser = argparse.ArgumentParser(description="FR5 launcher (desktop software)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="check the environment").set_defaults(func=command_check)
    desk = sub.add_parser("desk", help="run scripts/start_desk.sh (the desktop software); other arguments pass on")
    desk.add_argument("desk_args", nargs=argparse.REMAINDER)
    desk.set_defaults(func=command_desk)
    logs = sub.add_parser("logs", help="tail work/logs/desk.log")
    logs.add_argument("-n", "--lines", type=int, default=80)
    logs.set_defaults(func=command_logs)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
