"""Small real-arm motion check for the FR5: enable, auto mode, one joint out and back.

Moves a single joint by a few degrees at low speed with MoveJ, returns to the start pose,
and logs the 20004 realtime state (joint position/speed/acceleration/torque, TCP pose,
six-axis force sensor) every sample period to ``work/robot_motion/<timestamp>/``.
This MOVES THE REAL ARM: run it only with the workspace clear and someone at the E-stop.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"

try:
    import akai_fr_xmlrpc
    from akai_fr_xmlrpc import AkaiFrXmlRPC
except ImportError:
    sys.exit("akai_fr_xmlrpc is not installed; run scripts/install_robot_sdk.sh first.")

from fr_state import read_field, wait_first_frame

SCALARS = ["robot_mode", "robot_state", "rbtEnableState", "main_code", "sub_code",
           "EmergencyStop", "collisionState", "motion_done", "ft_sensor_active"]
ARRAYS = ["jt_cur_pos", "actual_qd", "actual_qdd", "jt_cur_tor", "tl_cur_pos",
          "flange_cur_pos", "actual_TCP_CmpSpeed", "ft_sensor_data"]


def _cells(pkg, name: str, width: int = 1) -> list:
    """CSV cells for one field; blank when the controller did not send it (see fr_state)."""
    value = read_field(pkg, name)
    if value is None:
        return [""] * width
    return [float(v) for v in value] if isinstance(value, list) else [value]


class StateLogger:
    """Samples robot.robot_state_pkg (replaced by the SDK on every 20004 frame)."""

    def __init__(self, robot: AkaiFrXmlRPC, period: float):
        self.robot, self.period = robot, period
        self.rows: list = []
        self.widths = {a: len(getattr(robot.robot_state_pkg, a)) for a in ARRAYS}
        self.header = ["t_s", "frame_cnt"] + SCALARS + [
            f"{a}[{i}]" for a in ARRAYS for i in range(self.widths[a])]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._t0 = time.perf_counter()

    def _run(self) -> None:
        last_frame = None
        while not self._stop.is_set():
            pkg = self.robot.robot_state_pkg
            if pkg.frame_cnt != last_frame:
                last_frame = pkg.frame_cnt
                row = [round(time.perf_counter() - self._t0, 4), int(pkg.frame_cnt)]
                for s in SCALARS:
                    row += _cells(pkg, s)
                for a in ARRAYS:
                    row += _cells(pkg, a, self.widths[a])
                self.rows.append(row)
            time.sleep(self.period / 4)

    def mark(self) -> float:
        return round(time.perf_counter() - self._t0, 4)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    def write(self, path: Path) -> None:
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(self.header)
            writer.writerows(self.rows)


def check(code, label: str) -> None:
    err = code[0] if isinstance(code, (list, tuple)) else code
    print(f"{label}: {code}", flush=True)
    if err != 0:
        raise RuntimeError(f"{label} failed with error code {err}")


def state_summary(robot: AkaiFrXmlRPC) -> dict:
    """Scalar state from the latest 20004 frame; None marks a field the controller did not send."""
    pkg = robot.robot_state_pkg
    return {s: read_field(pkg, s) for s in SCALARS}


def column_stats(logger: StateLogger) -> dict:
    stats = {}
    for idx, name in enumerate(logger.header[2 + len(SCALARS):], start=2 + len(SCALARS)):
        values = [row[idx] for row in logger.rows if row[idx] != ""]
        if values:
            stats[name] = {"min": round(min(values), 4), "max": round(max(values), 4)}
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ip", default="192.168.58.2")
    parser.add_argument("--joint", type=int, default=1, choices=range(1, 7), help="joint to move (1-6)")
    parser.add_argument("--delta-deg", type=float, default=5.0, help="out-and-back amplitude, |delta| <= 10")
    parser.add_argument("--global-speed", type=float, default=10.0, help="SetSpeed percentage (<= 20)")
    parser.add_argument("--vel", type=float, default=100.0, help="MoveJ vel, percent of the global speed")
    parser.add_argument("--hold-s", type=float, default=1.0, help="pause at the far point")
    parser.add_argument("--period", type=float, default=0.008)
    parser.add_argument("--restore", action="store_true", help="switch back to manual mode and disable at the end")
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args()
    if abs(args.delta_deg) > 10 or args.global_speed > 20:
        parser.error("this smoke test is limited to |delta| <= 10 deg and global speed <= 20 %")

    out_dir = args.out_dir or WORK_ROOT / "robot_motion" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"sdk": akai_fr_xmlrpc.__version__, "args": {k: str(v) for k, v in vars(args).items()},
              "started": datetime.now().isoformat(timespec="seconds"), "events": []}

    robot = AkaiFrXmlRPC(args.ip)
    logger = None
    try:
        if not wait_first_frame(robot):
            raise RuntimeError("no 20004 realtime state frame received within 3 s")
        before = state_summary(robot)
        report["state_before"] = before
        print("state before:", before, flush=True)
        for name in ("EmergencyStop", "collisionState", "main_code", "sub_code"):
            if before[name] is None or before[name] != 0:
                raise RuntimeError(f"controller not ready ({name}={before[name]}): {before}")

        err, q0 = robot.GetActualJointPosDegree()
        check(err, "GetActualJointPosDegree")
        err, limits = robot.GetJointSoftLimitDeg()
        check(err, "GetJointSoftLimitDeg")
        err, tool = robot.GetActualTCPNum()
        check(err, "GetActualTCPNum")
        err, user = robot.GetActualWObjNum()
        check(err, "GetActualWObjNum")
        j = args.joint - 1
        target = list(q0)
        target[j] += args.delta_deg
        lo, hi = limits[2 * j], limits[2 * j + 1]
        if not lo + 2 <= target[j] <= hi - 2:
            raise RuntimeError(f"J{args.joint} target {target[j]:.2f} too close to soft limit [{lo}, {hi}]")
        report.update(q0=q0, target=target, tool=tool, user=user)

        logger = StateLogger(robot, args.period)
        logger.start()
        # rbtEnableState is not sent by controller v3.9.4 (None): RobotEnable(1) is then
        # issued anyway; it returns 0 on an already enabled arm.
        if before["rbtEnableState"] != 1:
            check(robot.RobotEnable(1), "RobotEnable(1)")
            time.sleep(1.0)
        if before["robot_mode"] != 0:
            check(robot.Mode(0), "Mode(0) auto")
            time.sleep(1.0)
        report["state_ready"] = state_summary(robot)
        print("state ready:", report["state_ready"], flush=True)
        check(robot.SetSpeed(args.global_speed), f"SetSpeed({args.global_speed})")

        report["events"].append(["move_out_start", logger.mark()])
        check(robot.MoveJ(target, tool, user, vel=args.vel), f"MoveJ J{args.joint} {args.delta_deg:+.1f} deg")
        report["events"].append(["move_out_done", logger.mark()])
        time.sleep(args.hold_s)
        report["events"].append(["move_back_start", logger.mark()])
        check(robot.MoveJ(list(q0), tool, user, vel=args.vel), "MoveJ back to start")
        report["events"].append(["move_back_done", logger.mark()])
        time.sleep(0.5)

        err, q_end = robot.GetActualJointPosDegree()
        report["q_end"] = q_end
        report["final_error_deg"] = [round(a - b, 4) for a, b in zip(q_end, q0)]
        print("final joint error deg:", report["final_error_deg"], flush=True)
    except BaseException as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        print("ERROR:", report["error"], "-> StopMotion", flush=True)
        try:
            robot.StopMotion()
        except Exception:
            pass
        raise
    finally:
        if logger is not None:
            logger.stop()
            logger.write(out_dir / "state_20004.csv")
            report["samples"] = len(logger.rows)
            report["stats"] = column_stats(logger)
        if args.restore:
            for call, label in ((lambda: robot.Mode(1), "Mode(1) manual"), (lambda: robot.RobotEnable(0), "RobotEnable(0)")):
                try:
                    print(f"{label}: {call()}", flush=True)
                except Exception as exc:
                    print(f"{label} failed: {exc}", flush=True)
            time.sleep(0.5)
        report["state_after"] = state_summary(robot)
        robot.CloseRPC()
        (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("report:", out_dir / "report.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
