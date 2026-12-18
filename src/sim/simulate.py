"""Run the restored FR5 assembly from the original web-control arguments."""

import argparse
import csv
import json
import math
import os
import signal
import sys
import time
from pathlib import Path

import numpy as np

from chrono_env import pychrono_available, use_vendored_chrono
from collision import CollisionChecker
from fr5lab.data import KinematicsTable, write_kinematics_csv
from fr5lab.model import JOINT_NAMES, forward_kinematics
from fr5lab.rigid_body import link_angular_velocities, point_motion
from fr5lab.trajectory import web_joint_motion

# kinematics.csv keeps the frame and joint signs (J3 reversed) that app.py reads and
# converts back to the base frame: x_c = X0 - y, y_c = z - 152 + Y0, z_c = Z0 - x. This
# "Chrono frame" is the CAD frame of chrono_model shifted 51.6 mm down along y.
CHRONO_ORIGIN_IN_BASE_MM = np.array([17.017112, 722.390424 - 152.0, 39.200295])
CHRONO_JOINT_SIGNS = np.array([1, 1, -1, 1, 1, 1])
SOURCES = {
    "chrono": "Chrono 8 kinematic solve of the CAD assembly driven by rotation motors",
    "preview": "fr5lab base-point theory (analytic)",
}


def to_chrono_vectors(vectors):
    """Base-frame vectors (last axis xyz) expressed in the Chrono frame."""
    return np.asarray(vectors)[..., [1, 2, 0]] * np.array([-1.0, 1.0, -1.0])


def base_joint_kinematics(angles_deg, speeds_rad_s, accelerations_rad_s2):
    """Base-point theory: joint-centre positions, velocities, accelerations and link angular velocities (base frame)."""
    pose = forward_kinematics(angles_deg)
    rates = np.degrees(speeds_rad_s)
    accelerations = np.degrees(accelerations_rad_s2)
    motions = [point_motion(pose, rates, accelerations, name) for name in JOINT_NAMES]
    return (
        pose.centers,
        np.array([motion.velocity for motion in motions]),
        np.array([motion.acceleration for motion in motions]),
        link_angular_velocities(pose, rates),
    )


def to_chrono_frame(positions, velocities, accelerations, omegas):
    return (
        CHRONO_ORIGIN_IN_BASE_MM + to_chrono_vectors(positions),
        to_chrono_vectors(velocities),
        to_chrono_vectors(accelerations),
        to_chrono_vectors(omegas),
    )


def chrono_joint_kinematics(angles_deg, speeds_rad_s, accelerations_rad_s2):
    """Base-point theory in the Chrono frame (the preview engine's kinematics.csv)."""
    return to_chrono_frame(*base_joint_kinematics(angles_deg, speeds_rad_s, accelerations_rad_s2))


class SampleLog:
    """The samples of a run as fr5lab's joint-centre table (base frame), written when the run ends."""

    def __init__(self):
        self.rows = []

    def add(self, time_s, angles_deg, speeds_rad_s, accelerations_rad_s2, base_kinematics):
        if self.rows and time_s <= self.rows[-1][0]:
            return
        self.rows.append((time_s, np.asarray(angles_deg, dtype=float), np.degrees(speeds_rad_s),
                          np.degrees(accelerations_rad_s2), *base_kinematics))

    def write(self, path):
        if not self.rows:
            return
        columns = list(zip(*self.rows))
        time_s, angles, rates, joint_accelerations, positions, velocities, accelerations, omegas = (
            np.array(column, dtype=float) for column in columns)
        partial = path.with_name(path.name + ".partial")
        write_kinematics_csv(partial, KinematicsTable(time_s, angles, rates, positions, velocities, omegas,
                                                      joint_accelerations, accelerations))
        partial.replace(path)


def six_values(value):
    result = [float(part) for part in value.split(",")]
    if len(result) != 6 or not all(math.isfinite(item) for item in result):
        raise argparse.ArgumentTypeError("Expected six finite numbers")
    return result


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--engine",
        choices=["auto", "chrono", "preview"],
        default=os.environ.get("FR5_SIM_ENGINE", "auto"),
    )
    parser.add_argument("--initial-angles-deg", type=six_values, required=True)
    parser.add_argument("--joint-speeds", type=six_values, required=True)
    parser.add_argument("--start-times", type=six_values, required=True)
    parser.add_argument("--end-times", type=six_values, required=True)
    parser.add_argument("--duration", type=float, required=True)
    parser.add_argument("--step-dt", type=float, required=True)
    parser.add_argument("--frame-interval", type=float, required=True)
    parser.add_argument("--render-fps", type=float, required=True)
    parser.add_argument("--speed-ramp", type=float, required=True)
    parser.add_argument("--joint-limit-deg", type=float, required=True)
    parser.add_argument("--collision-check-interval", type=float, required=True)
    parser.add_argument("--collision-clearance", type=float, required=True)
    parser.add_argument("--frame-dir", type=Path, required=True)
    args = parser.parse_args()
    scalar_values = [args.duration, args.step_dt, args.frame_interval, args.render_fps,
                     args.speed_ramp, args.joint_limit_deg, args.collision_check_interval,
                     args.collision_clearance]
    if not all(math.isfinite(value) for value in scalar_values):
        parser.error("All timing and limit arguments must be finite")
    if min(args.duration, args.step_dt, args.frame_interval, args.render_fps,
           args.joint_limit_deg, args.collision_check_interval) <= 0:
        parser.error("Duration, step, frame, rate, limit, and collision interval must be positive")
    if args.speed_ramp < 0 or args.collision_clearance < 0:
        parser.error("Ramp and clearance must be nonnegative")
    if args.engine == "auto":
        args.engine = "chrono" if pychrono_available() else "preview"
    return args


def joint_values(args, elapsed):
    """Joint angles (deg), rates (rad/s) and accelerations (rad/s^2) of the web input at time elapsed."""
    limit = math.radians(args.joint_limit_deg)
    motions = [
        web_joint_motion(speed, start, end, args.speed_ramp, limit, elapsed)
        for speed, start, end in zip(args.joint_speeds, args.start_times, args.end_times)
    ]
    angles = [initial + math.degrees(motion[0]) for initial, motion in zip(args.initial_angles_deg, motions)]
    return angles, [motion[1] for motion in motions], [motion[2] for motion in motions]


def write_state(path, state):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def main():
    args = parse_args()
    from render import Renderer

    args.frame_dir.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    collision = CollisionChecker(renderer.geometry, args.collision_clearance)
    chrono_solver = None
    sample_log = SampleLog()
    if args.engine == "chrono":
        use_vendored_chrono()
        from chrono_solve import CSV_NAME, ChronoKinematics
        chrono_solver = ChronoKinematics(renderer.geometry)

    csv_path = args.frame_dir / "kinematics.csv"
    detected_collision = collision.check(args.initial_angles_deg)
    fieldnames = ["time_s", "joint", "q_deg", "qd_deg_s"]
    for prefix, unit in (("joint_point", "mm"), ("joint_velocity", "mm_s"),
                         ("joint_acceleration", "mm_s2"), ("absolute_omega", "rad_s")):
        fieldnames.extend("%s_%s_%s" % (prefix, axis, unit) for axis in "xyz")
        if prefix != "joint_point":
            fieldnames.append("%s_norm_%s" % (prefix, unit))
    print("FR5 recovery: %s, %d screened pairs, %d resting/adjacent pairs ignored" % (
        args.engine, len(collision.pairs), len(collision.ignored)), flush=True)
    try:
        state = run_loop(args, renderer, collision, chrono_solver, sample_log, csv_path, fieldnames,
                         detected_collision)
    finally:
        # Also on the 8094 Stop (SIGTERM, see __main__): keep the samples solved so far.
        if chrono_solver is not None:
            sample_log.write(args.frame_dir / CSV_NAME)
    renderer.close()
    print("finished", json.dumps(state, ensure_ascii=False), flush=True)


def run_loop(args, renderer, collision, chrono_solver, sample_log, csv_path, fieldnames, detected_collision):
    """Advance, sample and render until the duration ends or a collision is found; returns the last state."""
    start_clock = time.monotonic()
    simulation_time = 0.0
    last_frame = -1.0
    last_sample = -1.0
    next_collision_check = args.collision_check_interval
    frame_index = 0
    endpoint_speeds = np.zeros(6)
    endpoint_accelerations = np.zeros(6)
    with csv_path.open("w", newline="", encoding="utf-8") as handle, \
            (args.frame_dir / "joint_velocity.csv").open("w", newline="", encoding="utf-8") as velocity_file, \
            (args.frame_dir / "joint_acceleration.csv").open("w", newline="", encoding="utf-8") as acceleration_file:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        speed_fields = ["time_s"] + ["J%d_mm_s" % index for index in range(1, 7)]
        acceleration_fields = ["time_s"] + ["J%d_mm_s2" % index for index in range(1, 7)]
        speed_writer = csv.writer(velocity_file)
        acceleration_writer = csv.writer(acceleration_file)
        speed_writer.writerow(speed_fields)
        acceleration_writer.writerow(acceleration_fields)
        while True:
            target_time = 0.0 if last_sample < 0 else min(time.monotonic() - start_clock, args.duration)
            while simulation_time < target_time:
                simulation_time = min(simulation_time + args.step_dt, target_time)
                if simulation_time >= next_collision_check:
                    checked_angles, _, _ = joint_values(args, simulation_time)
                    detected_collision = collision.check(checked_angles)
                    next_collision_check = simulation_time + args.collision_check_interval
                    if detected_collision:
                        break
            elapsed = simulation_time
            angles, speeds, joint_accelerations = joint_values(args, elapsed)
            finished = elapsed >= args.duration or detected_collision is not None

            if elapsed - last_sample >= args.frame_interval or last_sample < 0 or finished:
                if chrono_solver is not None:
                    solved = chrono_solver.solve(elapsed, angles, np.degrees(speeds), np.degrees(joint_accelerations))
                    base_kinematics = solved[:4]
                    sample_log.add(elapsed, angles, speeds, joint_accelerations, base_kinematics)
                else:
                    base_kinematics = base_joint_kinematics(angles, speeds, joint_accelerations)
                positions, velocities, accelerations, omegas = to_chrono_frame(*base_kinematics)
                signs = CHRONO_JOINT_SIGNS
                endpoint_speeds = np.linalg.norm(velocities, axis=1)
                endpoint_accelerations = np.linalg.norm(accelerations, axis=1)
                for index, (angle, speed) in enumerate(zip(angles, speeds)):
                    row = {"time_s": elapsed, "joint": "J%d" % (index + 1),
                           "q_deg": signs[index] * angle, "qd_deg_s": signs[index] * math.degrees(speed)}
                    for prefix, unit, vector in (("joint_point", "mm", positions[index]),
                                                 ("joint_velocity", "mm_s", velocities[index]),
                                                 ("joint_acceleration", "mm_s2", accelerations[index]),
                                                 ("absolute_omega", "rad_s", omegas[index])):
                        row.update({"%s_%s_%s" % (prefix, axis, unit): value
                                    for axis, value in zip("xyz", vector)})
                        if prefix != "joint_point":
                            row["%s_norm_%s" % (prefix, unit)] = np.linalg.norm(vector)
                    writer.writerow(row)
                speed_writer.writerow([elapsed, *endpoint_speeds])
                acceleration_writer.writerow([elapsed, *endpoint_accelerations])
                handle.flush()
                velocity_file.flush()
                acceleration_file.flush()
                last_sample = elapsed
            if elapsed - last_frame >= 1.0 / args.render_fps or last_frame < 0 or finished:
                renderer.set_angles(angles)
                temporary = args.frame_dir / "latest.tmp.jpg"
                renderer.image().save(temporary, quality=88)
                temporary.replace(args.frame_dir / "latest.jpg")
                frame_index += 1
                last_frame = elapsed

            state = {
                "time_s": elapsed, "frame_index": frame_index, "finished": finished,
                "invalid": detected_collision is not None,
                "joint_endpoint_speeds_mm_s": endpoint_speeds.tolist(),
                "joint_endpoint_accelerations_mm_s2": endpoint_accelerations.tolist(),
                "joint_speeds_rad_s": speeds,
                "engine": args.engine, "collision_method": "OpenCASCADE oriented boxes",
                "kinematics_source": SOURCES[args.engine],
            }
            if detected_collision:
                state.update(reason="conservative_obb_overlap", collision_pair=" / ".join(detected_collision), collision_distance_m=0.0)
            write_state(args.frame_dir / "state.json", state)
            if finished:
                return state
            time.sleep(min(0.01, max(0.0, args.duration - elapsed)))


if __name__ == "__main__":
    # The 8094 Stop sends SIGTERM; exit through the finally blocks instead of dying in place.
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(128 + signum))
    try:
        main()
    except Exception as error:
        if "--frame-dir" in sys.argv:
            index = sys.argv.index("--frame-dir")
            if index + 1 < len(sys.argv):
                output = Path(sys.argv[index + 1])
                output.mkdir(parents=True, exist_ok=True)
                write_state(output / "state.json", {"finished": False, "invalid": False, "error": str(error)})
        raise
