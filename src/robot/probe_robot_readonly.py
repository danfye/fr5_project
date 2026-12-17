"""Read-only FR5 connectivity and telemetry probe.

Calls only query methods of the vendor SDK ``akai_fr_xmlrpc`` (no enable/disable, mode,
speed, coordinate-system or motion commands), samples the 20004 realtime state buffer,
optionally reads a few 8083 status frames, and writes everything to ``work/robot_probe/``.
Safe to run while the arm is powered; it never moves the arm.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import socket
import sys
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"

try:
    import akai_fr_xmlrpc
    from akai_fr_xmlrpc import AkaiFrXmlRPC
    from akai_fr_xmlrpc.fr_status import RobotStatusPkg
except ImportError:
    sys.exit("akai_fr_xmlrpc is not installed; run scripts/install_robot_sdk.sh first.")

from fr_state import controller_time, layout_matches, read_field, wait_first_frame

if "src/sim" in str(Path(akai_fr_xmlrpc.__file__)):
    sys.exit("Imported the src/sim stub instead of the vendor SDK; run outside src/sim.")

# (label, method name, positional args) -- query methods only.
QUERIES = [
    ("controller_ip", "GetControllerIP", ()),
    ("sdk_com_state", "GetSDKComState", ()),
    ("sdk_version", "GetSDKVersion", ()),
    ("software_version", "GetSoftwareVersion", ()),
    ("firmware_version", "GetFirmwareVersion", ()),
    ("hardware_version", "GetHardwareversion", ()),
    ("robot_error_code", "GetRobotErrorCode", ()),
    ("safety_code", "GetSafetyCode", ()),
    ("emergency_stop_state", "GetRobotEmergencyStopState", ()),
    ("safety_stop_state", "GetSafetyStopState", ()),
    ("in_drag_teach", "IsInDragTeach", ()),
    ("motion_done", "GetRobotMotionDone", ()),
    ("motion_queue_length", "GetMotionQueueLength", ()),
    ("program_state", "GetProgramState", ()),
    ("realtime_state_period", "GetRobotRealtimeStateSamplePeriod", ()),
    ("joint_pos_deg", "GetActualJointPosDegree", ()),
    ("joint_speed_deg_s", "GetActualJointSpeedsDegree", ()),
    ("joint_acc_deg_s2", "GetActualJointAccDegree", ()),
    ("tcp_pose", "GetActualTCPPose", ()),
    ("flange_pose", "GetActualToolFlangePose", ()),
    ("tcp_num", "GetActualTCPNum", ()),
    ("wobj_num", "GetActualWObjNum", ()),
    ("tcp_speed", "GetActualTCPSpeed", ()),
    ("tcp_composite_speed", "GetActualTCPCompositeSpeed", ()),
    ("joint_torques", "GetJointTorques", ()),
    ("joint_driver_torque", "GetJointDriverTorque", ()),
    ("joint_driver_temperature", "GetJointDriverTemperature", ()),
    ("joint_soft_limit_deg", "GetJointSoftLimitDeg", ()),
    ("cur_tool_coord", "GetCurToolCoord", ()),
    ("cur_wobj_coord", "GetCurWObjCoord", ()),
    ("target_payload", "GetTargetPayload", ()),
    ("target_payload_cog", "GetTargetPayloadCog", ()),
    ("install_angle", "GetRobotInstallAngle", ()),
    ("ft_config", "FT_GetConfig", ()),
    ("ft_force_torque_rcs", "FT_GetForceTorqueRCS", ()),
    ("ft_force_torque_origin", "FT_GetForceTorqueOrigin", ()),
]

STATE_FIELDS = [
    "robot_mode", "robot_state", "program_state", "main_code", "sub_code", "rbtEnableState",
    "EmergencyStop", "collisionState", "motion_done", "mc_queue_len", "tool", "user",
    "ft_sensor_active", "servoJCmdNum",
]
STATE_ARRAYS = [
    "jt_cur_pos", "actual_qd", "actual_qdd", "jt_cur_tor", "jt_tgt_tor", "jointDriverTorque",
    "jointDriverTemperature", "tl_cur_pos", "flange_cur_pos", "actual_TCP_Speed",
    "actual_TCP_CmpSpeed", "ft_sensor_data", "ft_sensor_raw_data", "toolCoord", "wobjCoord",
    "loadCog", "lastServoTarget",
]


def to_jsonable(value):
    if isinstance(value, (list, tuple)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, (int, str, bool)) or value is None:
        return value
    try:
        return [to_jsonable(v) for v in value]
    except TypeError:
        return repr(value)


def run_queries(robot: AkaiFrXmlRPC) -> dict:
    results = {}
    for label, name, args in QUERIES:
        method = getattr(robot, name, None)
        if method is None:
            results[label] = {"method": name, "error": "not in SDK"}
            continue
        try:
            results[label] = {"method": name, "result": to_jsonable(method(*args))}
        except Exception as exc:  # report and continue: some calls depend on firmware/options
            results[label] = {"method": name, "error": f"{type(exc).__name__}: {exc}"}
    return results


def sample_state(robot: AkaiFrXmlRPC, seconds: float, period: float, csv_path: Path) -> dict:
    # The SDK replaces robot_state_pkg with a new object for every 20004 frame,
    # so read the attribute on each iteration instead of keeping a reference.
    # Fields the controller did not send (see fr_state) are written as blank cells.
    pkg = getattr(robot, "robot_state_pkg", None)
    if pkg is None:
        return {"error": "SDK has no robot_state_pkg (20004 buffer disabled?)"}
    if not wait_first_frame(robot):
        return {"error": "no 20004 realtime state frame received within 3 s"}
    pkg = robot.robot_state_pkg
    widths = {name: len(getattr(pkg, name)) for name in STATE_ARRAYS}
    header = ["t_s", "frame_cnt", "ctrl_time"] + STATE_FIELDS + [
        f"{name}[{i}]" for name in STATE_ARRAYS for i in range(widths[name])]
    not_sent = [f for f in STATE_FIELDS + STATE_ARRAYS if read_field(pkg, f) is None]
    rows, frames = [], []
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < seconds:
        pkg = robot.robot_state_pkg
        frames.append(int(pkg.frame_cnt))
        stamp = controller_time(pkg)
        row = [round(time.perf_counter() - t0, 4), int(pkg.frame_cnt),
               "" if stamp is None else "%04d-%02d-%02d %02d:%02d:%02d.%03d" % stamp]
        for f in STATE_FIELDS:
            value = read_field(pkg, f)
            row.append("" if value is None else value)
        for name in STATE_ARRAYS:
            value = read_field(pkg, name)
            row += [""] * widths[name] if value is None else [float(v) for v in value]
        rows.append(row)
        time.sleep(period)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    last = dict(zip(header, rows[-1])) if rows else {}
    return {"samples": len(rows), "distinct_frames": len(set(frames)), "csv": str(csv_path),
            "data_len": int(pkg.data_len), "layout_matches": layout_matches(pkg),
            "fields_not_sent": not_sent, "load_kg": read_field(pkg, "load"),
            "last": {k: to_jsonable(v) for k, v in last.items()}}


def read_8083(ip: str, frames: int) -> dict:
    """Read raw 8083 frames and parse them with the SDK's RobotStatusPkg.

    AkaiFrStatus.update() is not used: its empty_cache() loops until the socket is idle
    for 0.1 s, which never happens while the controller streams a frame every 10 ms.
    Frame: 0x5A5A, counter (1 B), length (2 B, little endian), payload, checksum (2 B,
    little endian, sum of all preceding bytes). Measured on controller v3.9.4: frames are
    657 bytes apart for a 650-byte payload. Parsers that read a 1-byte checksum still work
    because the low byte matches and the header search skips the high byte.
    """
    def recv_exact(sock, n):
        data = b""
        while len(data) < n:
            chunk = sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError("8083 connection closed")
            data += chunk
        return data

    sock = socket.create_connection((ip, 8083), timeout=3)
    sock.settimeout(3)
    try:
        stamps, bad, pkg, length = [], 0, None, None
        for _ in range(frames):
            while not (recv_exact(sock, 1)[0] == 0x5A and recv_exact(sock, 1)[0] == 0x5A):
                pass
            cnt, len_bytes = recv_exact(sock, 1), recv_exact(sock, 2)
            length = int.from_bytes(len_bytes, "little")
            payload = recv_exact(sock, length)
            checksum = int.from_bytes(recv_exact(sock, 2), "little")
            bad += (sum(b"\x5a\x5a" + cnt + len_bytes + payload) & 0xFFFF) != checksum
            stamps.append(time.perf_counter())
            pkg = RobotStatusPkg.from_bytes(payload)
        gaps = [(b - a) * 1000 for a, b in zip(stamps, stamps[1:])]
        return {"frames": len(stamps), "payload_len": length, "checksum_errors": bad,
                "mean_interval_ms": round(sum(gaps) / len(gaps), 2) if gaps else None,
                "jt_cur_pos": to_jsonable(list(pkg.jt_cur_pos)),
                "jt_cur_tor": to_jsonable(list(pkg.jt_cur_tor))}
    finally:
        sock.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ip", default="192.168.58.2", help="controller IP")
    parser.add_argument("--seconds", type=float, default=2.0, help="20004 state sampling time")
    parser.add_argument("--period", type=float, default=0.008, help="state sampling period [s]")
    parser.add_argument("--skip-8083", action="store_true", help="do not open the 8083 status port")
    parser.add_argument("--out-dir", type=Path, default=None, help="default: work/robot_probe/<timestamp>")
    args = parser.parse_args()

    out_dir = args.out_dir or WORK_ROOT / "robot_probe" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    report = {"ip": args.ip, "sdk_version": akai_fr_xmlrpc.__version__,
              "started": datetime.now().isoformat(timespec="seconds")}

    robot = AkaiFrXmlRPC(args.ip)
    try:
        report["connected"] = bool(getattr(robot, "is_connect", False))
        report["queries"] = run_queries(robot)
        report["state_20004"] = sample_state(robot, args.seconds, args.period, out_dir / "state_20004.csv")
    finally:
        robot.CloseRPC()

    if not args.skip_8083:
        try:
            report["status_8083"] = read_8083(args.ip, frames=50)
        except Exception as exc:
            report["status_8083"] = {"error": f"{type(exc).__name__}: {exc}"}

    (out_dir / "probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for label, item in report["queries"].items():
        print(f"{label:28s} {item.get('result', item.get('error'))}")
    print("state_20004:", {k: v for k, v in report["state_20004"].items() if k != "last"})
    print("status_8083:", report.get("status_8083"))
    print("report:", out_dir / "probe.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
