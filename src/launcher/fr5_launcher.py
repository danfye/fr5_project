#!/usr/bin/env python3
"""FR5 8094 page launcher: check / start / stop / status / logs.

Start and stop delegate to scripts/start_web.sh and scripts/stop_web.sh.
Settings come from the environment (FR5_WEB_HOST, FR5_WEB_PORT, FR5_PYTHON, FR5_SIM_ENGINE).
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from typing import Optional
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


def command_logs(args: argparse.Namespace) -> int:
    if not LOG_FILE.exists():
        print("no log file: {}".format(LOG_FILE))
        return 1
    lines = LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    print("\n".join(lines[-args.lines:]))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="FR5 8094 page launcher")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="check environment and port").set_defaults(func=command_check)
    start = sub.add_parser("start", help="run scripts/start_web.sh")
    start.add_argument("--foreground", action="store_true", help="run in the foreground")
    start.set_defaults(func=command_start)
    sub.add_parser("stop", help="run scripts/stop_web.sh").set_defaults(func=command_stop)
    sub.add_parser("status", help="query /api/status").set_defaults(func=command_status)
    logs = sub.add_parser("logs", help="tail work/logs/web_8094.log")
    logs.add_argument("-n", "--lines", type=int, default=80)
    logs.set_defaults(func=command_logs)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
