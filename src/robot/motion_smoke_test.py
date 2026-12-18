"""Small real-arm motion check for the FR5: enable, auto mode, one joint out and back.

Moves a single joint by a few degrees at low speed with MoveJ, returns to the start pose,
and records every 20004 frame (joint position/speed/acceleration/torque, TCP pose, six-axis
force sensor, controller time) to ``work/robot_motion/<timestamp>/``.
This MOVES THE REAL ARM: run it only with the workspace clear and someone at the E-stop.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"

try:
    import akai_fr_xmlrpc
except ImportError:
    sys.exit("akai_fr_xmlrpc is not installed; run scripts/install_robot_sdk.sh first.")

from fr5lab.robot import arm as robot_arm
from fr5lab.robot import config
from fr5lab.robot.state import ARRAY_COLUMNS, StateReader, write_state_csv

SCALARS = ["robot_mode", "robot_state", "rbtEnableState", "main_code", "sub_code",
           "EmergencyStop", "collisionState", "motion_done", "ft_sensor_active"]


def check(code, label: str) -> None:
    print(f"{label}: {code}", flush=True)
    robot_arm.check(code, label)


def state_summary(frame) -> dict:
    return {name: frame.value(name) for name in SCALARS}


def column_stats(frames) -> dict:
    stats = {}
    for name, columns in ARRAY_COLUMNS:
        values = [frame.value(name) for frame in frames]
        for index, column in enumerate(columns):
            series = [row[index] for row in values]
            stats[column] = {"min": round(min(series), 4), "max": round(max(series), 4)}
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ip", default=None, help=f"default: ${config.ROBOT_IP_ENV} or {config.DEFAULT_ROBOT_IP}")
    parser.add_argument("--joint", type=int, default=1, choices=range(1, 7), help="joint to move (1-6)")
    parser.add_argument("--delta-deg", type=float, default=5.0, help="out-and-back amplitude, |delta| <= 10")
    parser.add_argument("--global-speed", type=float, default=10.0, help="SetSpeed percentage (<= 20)")
    parser.add_argument("--vel", type=float, default=100.0, help="MoveJ vel, percent of the global speed")
    parser.add_argument("--hold-s", type=float, default=1.0, help="pause at the far point")
    parser.add_argument("--restore", action="store_true", help="switch back to manual mode and disable at the end")
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args()
    if abs(args.delta_deg) > 10 or args.global_speed > 20:
        parser.error("this smoke test is limited to |delta| <= 10 deg and global speed <= 20 %")

    out_dir = args.out_dir or WORK_ROOT / "robot_motion" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"sdk": akai_fr_xmlrpc.__version__, "args": {k: str(v) for k, v in vars(args).items()},
              "started": datetime.now().isoformat(timespec="seconds"), "events": []}

    ip = args.ip or config.robot_ip()
    reader = StateReader(ip).start()
    reader.wait_for_frame()
    robot = robot_arm.connect(ip)
    first = reader.mark()

    def mark() -> str:
        frame = robot_arm.latest_frame(reader)
        return frame.controller_time.strftime("%H:%M:%S.%f")[:-3]

    try:
        before = state_summary(robot_arm.latest_frame(reader))
        report["state_before"] = before
        print("state before:", before, flush=True)
        for name in ("EmergencyStop", "collisionState", "main_code", "sub_code"):
            if before[name] != 0:
                raise RuntimeError(f"controller not ready ({name}={before[name]}): {before}")

        q0 = robot_arm.check(robot.GetActualJointPosDegree(), "GetActualJointPosDegree")
        limits = robot_arm.check(robot.GetJointSoftLimitDeg(), "GetJointSoftLimitDeg")
        tool = robot_arm.check(robot.GetActualTCPNum(), "GetActualTCPNum")
        user = robot_arm.check(robot.GetActualWObjNum(), "GetActualWObjNum")
        j = args.joint - 1
        target = list(q0)
        target[j] += args.delta_deg
        lo, hi = limits[2 * j], limits[2 * j + 1]
        if not lo + 2 <= target[j] <= hi - 2:
            raise RuntimeError(f"J{args.joint} target {target[j]:.2f} too close to soft limit [{lo}, {hi}]")
        report.update(q0=q0, target=target, tool=tool, user=user)

        if before["rbtEnableState"] != 1:
            check(robot.RobotEnable(1), "RobotEnable(1)")
            if not robot_arm.wait_enable_state(reader, 1, 5.0):
                raise RuntimeError("rbtEnableState did not reach 1 within 5 s of RobotEnable(1)")
        if before["robot_mode"] != 0:
            check(robot.Mode(0), "Mode(0) auto")
            time.sleep(1.0)
        report["state_ready"] = state_summary(robot_arm.latest_frame(reader))
        print("state ready:", report["state_ready"], flush=True)
        check(robot.SetSpeed(args.global_speed), f"SetSpeed({args.global_speed})")

        report["events"].append(["move_out_start", mark()])
        check(robot.MoveJ(target, tool, user, vel=args.vel), f"MoveJ J{args.joint} {args.delta_deg:+.1f} deg")
        report["events"].append(["move_out_done", mark()])
        time.sleep(args.hold_s)
        report["events"].append(["move_back_start", mark()])
        check(robot.MoveJ(list(q0), tool, user, vel=args.vel), "MoveJ back to start")
        report["events"].append(["move_back_done", mark()])
        time.sleep(0.5)

        q_end = robot_arm.read_joint_positions(robot)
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
        if args.restore:
            for call, label in ((lambda: robot.Mode(1), "Mode(1) manual"), (lambda: robot.RobotEnable(0), "RobotEnable(0)")):
                try:
                    print(f"{label}: {call()}", flush=True)
                except Exception as exc:
                    print(f"{label} failed: {exc}", flush=True)
            robot_arm.wait_enable_state(reader, 0, 3.0)
        # The reader may have failed; report its last frame rather than raise again here.
        last = reader.latest()
        report["state_after"] = state_summary(last) if last is not None else None
        try:
            robot.CloseRPC()
        except Exception as exc:
            print(f"CloseRPC failed: {exc}", flush=True)
        reader.stop()
        frames = reader.frames(first)
        if frames:
            write_state_csv(out_dir / "state_20004.csv", frames, frames[0])
            report["stats"] = column_stats(frames)
        report["reader"] = reader.stats(frames)
        (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("report:", out_dir / "report.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
