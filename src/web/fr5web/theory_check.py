"""The theory questions the page asks (position, velocity, acceleration of J4) and their grading."""

import math
from pathlib import Path

from . import runs
from .config import (
    ACTUAL_RAW_STYLE,
    ACTUAL_SMOOTH_STYLE,
    DEFAULT_SMOOTH_WINDOW,
    NUM_JOINTS,
    SIMULATION_STYLE,
    THEORY_ACCELERATION_FLOOR_MM_S2,
    THEORY_CATEGORIES,
    THEORY_CATEGORY_META,
    THEORY_CHALLENGE_EDGE_MARGIN_S,
    THEORY_CHALLENGE_MIN_PEAK_RATIO,
    THEORY_CHALLENGE_MIN_SPEED_MM_S,
    THEORY_CHALLENGE_SCHEMA_VERSION,
    THEORY_CHALLENGE_SPECIAL_ANGLES_DEG,
    THEORY_CHALLENGE_SPECIAL_ANGLE_TOLERANCE_DEG,
    THEORY_CHALLENGE_TARGET_JOINT,
    THEORY_STYLE,
)
from .runs import discover_kinematics_output_dir, kinematics_file_url, linked_simulation
from .series import (
    calculate_fallback_joint_axes,
    cross_product,
    distance_between_points,
    ensure_joint_angle_velocity_fields,
    read_simulation_kinematics_csv,
    read_wide_kinematics_csv,
    simulation_acceleration_component_series,
    simulation_acceleration_series,
    smooth_series,
    theoretical_acceleration_component_series,
    theoretical_acceleration_series,
    vector_norm,
    wide_joint_center_acceleration_component_series,
)
from .plots import generate_acceleration_comparison_plot, plot_j4_center_acceleration_compare
from .outputs import generate_simulation_comparison_artifacts, generate_student_observation_artifacts


def theory_check_target_rel_path(category, passed):
    category = normalize_theory_category(category)
    if passed:
        if category == "position":
            return Path("simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png")
        if category == "acceleration":
            return Path("J4_theoretical_virtual_joint_acceleration_compare.png")
        return Path("simulation_comparison/J4_joint_center_speed_compare.png")
    if category == "position":
        return Path("student_observation/joint_center_position_components_observation/J4_position_components_observation.png")
    if category == "acceleration":
        return Path("student_observation/J4_joint_center_acceleration_observation.png")
    return Path("student_observation/J4_joint_center_speed_observation.png")


def theory_check_axis_rel_paths(category, passed):
    category = normalize_theory_category(category)
    if category == "position":
        base_dir = (
            Path("simulation_comparison/joint_center_position_axis_compare")
            if passed
            else Path("student_observation/joint_center_position_axis_observation")
        )
        suffix = "compare" if passed else "observation"
        return {
            "x": base_dir / f"J4_x_position_{suffix}.png",
            "z": base_dir / f"J4_z_position_{suffix}.png",
        }
    if category == "velocity":
        base_dir = (
            Path("simulation_comparison/joint_center_velocity_axis_compare")
            if passed
            else Path("student_observation/joint_center_velocity_axis_observation")
        )
        suffix = "compare" if passed else "observation"
        return {
            "x": base_dir / f"J4_vx_velocity_{suffix}.png",
            "z": base_dir / f"J4_vz_velocity_{suffix}.png",
        }
    base_dir = (
        Path("simulation_comparison/joint_center_acceleration_axis_compare")
        if passed
        else Path("student_observation/joint_center_acceleration_axis_observation")
    )
    suffix = "compare" if passed else "observation"
    return {
        "x": base_dir / f"J4_ax_acceleration_{suffix}.png",
        "z": base_dir / f"J4_az_acceleration_{suffix}.png",
    }


def add_student_marker(axis, time_s, value, unit):
    axis.axvline(time_s, color="#555", linewidth=0.9, alpha=0.45, linestyle=":")
    axis.scatter([time_s], [value], color="#d62728", marker="x", s=90, zorder=6, label="student input")
    axis.annotate(
        f"student {value:.3f} {unit}".strip(),
        xy=(time_s, value),
        xytext=(12, 20),
        textcoords="offset points",
        fontsize=8,
        arrowprops={"arrowstyle": "->", "color": "#555", "linewidth": 0.8},
    )


def theory_challenge_condition_label(challenge):
    trigger_joint = challenge.get("triggerJoint", "joint")
    try:
        trigger_angle = float(challenge.get("triggerAngleDeg") or 0.0)
    except (TypeError, ValueError):
        trigger_angle = 0.0
    parts = [f"{trigger_joint}={trigger_angle:.3f} deg"]
    angles = challenge.get("jointAnglesDeg") or {}
    try:
        j3_angle = float(angles.get("J3"))
    except (AttributeError, TypeError, ValueError):
        j3_angle = None
    if trigger_joint == "J2" and j3_angle is not None and math.isfinite(j3_angle):
        parts.append(f"J3={j3_angle:.3f} deg")
    return ", ".join(parts)


def load_theory_check_plot_sources(job, output_dir, include_theory):
    simulation_run = linked_simulation(job)
    if not simulation_run:
        raise RuntimeError("缺少虚拟仿真结果目录，无法重绘结果图。")
    frame_dir = simulation_run["frame_dir"]
    simulation_csv = frame_dir / "kinematics.csv"
    if not simulation_csv.is_file():
        raise RuntimeError("缺少虚拟仿真 kinematics.csv，无法重绘结果图。")

    theoretical = None
    if include_theory:
        theoretical_csv = output_dir / "theoretical_joint_centers.csv"
        if not theoretical_csv.is_file():
            raise RuntimeError("缺少理论 CSV，无法重绘完整对比图。")
        theoretical = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
        ensure_joint_angle_velocity_fields(theoretical)

    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    actual = read_wide_kinematics_csv(actual_csv, normalize_time=True) if actual_csv.is_file() else None
    if actual:
        ensure_joint_angle_velocity_fields(actual)

    simulation = read_simulation_kinematics_csv(simulation_csv)
    ensure_joint_angle_velocity_fields(simulation)
    smooth_window = int(job.get("smooth_window", DEFAULT_SMOOTH_WINDOW))
    return frame_dir, theoretical, actual, simulation, smooth_window


def plot_marked_position_graph(
    output_path,
    theoretical,
    actual,
    simulation,
    smooth_window,
    student_position_mm,
    challenge,
    include_theory,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    components = ("x", "y", "z")

    fig, axes = plt.subplots(3, 1, figsize=(10, 9), dpi=150, sharex=True)
    axes_list = list(axes)
    for axis, component in zip(axes_list, components):
        fieldname = f"J4_{component}_mm"
        if include_theory and theoretical:
            axis.plot(theoretical["time_s"], theoretical[fieldname], label=f"theory {component}", **THEORY_STYLE)
        axis.plot(simulation["time_s"], simulation[fieldname], label=f"virtual simulation {component}", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label=f"actual raw {component}", **ACTUAL_RAW_STYLE)
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                label=f"actual smooth {component}",
                **ACTUAL_SMOOTH_STYLE,
            )
        add_student_marker(axis, time_s, float(student_position_mm[component]), "mm")
        axis.set_ylabel(f"{component} mm")
        axis.grid(True, alpha=0.35)
        axis.legend(fontsize=8)
    axes_list[-1].set_xlabel("Time (s)")
    title_prefix = (
        "J4 Theory vs Virtual Simulation vs Actual Position Components"
        if include_theory and actual
        else "J4 Theory vs Virtual Simulation Position Components"
        if include_theory
        else "J4 Observation: Virtual Simulation vs Actual Position Components"
        if actual
        else "J4 Observation: Virtual Simulation Position Components"
    )
    fig.suptitle(
        f"{title_prefix} | student mark at "
        f"{theory_challenge_condition_label(challenge)}"
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_speed_graph(
    output_path,
    theoretical,
    actual,
    simulation,
    smooth_window,
    student_value,
    challenge,
    include_theory,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fieldname = "J4_speed_mm_s"
    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 4.8), dpi=150)
    if include_theory and theoretical:
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    add_student_marker(axis, time_s, float(student_value), "mm/s")
    axis.set_title(
        f"J4 Joint Center Speed | student mark at "
        f"{theory_challenge_condition_label(challenge)}"
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 speed (mm/s)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=5 if actual and include_theory else 4 if actual else 3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_acceleration_graph(output_path, output_dir, frame_dir, student_value, challenge, include_theory):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 4.8), dpi=150)
    if include_theory:
        theoretical_times, theoretical_accelerations = theoretical_acceleration_series(output_dir)
        axis.plot(
            theoretical_times,
            theoretical_accelerations[THEORY_CHALLENGE_TARGET_JOINT - 1],
            label="theory",
            **THEORY_STYLE,
        )
    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)
    axis.plot(
        simulation_times,
        simulation_accelerations[THEORY_CHALLENGE_TARGET_JOINT - 1],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    add_student_marker(axis, time_s, float(student_value), "mm/s^2")
    axis.set_title(
        f"J4 Joint Center Acceleration | student mark at "
        f"{theory_challenge_condition_label(challenge)}"
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 acceleration (mm/s^2)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_single_axis_graph(
    output_path,
    theoretical,
    actual,
    simulation,
    smooth_window,
    fieldname,
    student_value,
    challenge,
    include_theory,
    title,
    ylabel,
    unit,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 5.8), dpi=150)
    if include_theory and theoretical and fieldname in theoretical:
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual and fieldname in actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(
            actual["time_s"],
            smooth_series(actual[fieldname], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    add_student_marker(axis, time_s, float(student_value), unit)
    axis.set_title(f"{title} | student mark at {theory_challenge_condition_label(challenge)}")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=5 if actual and include_theory else 4 if actual else 3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_acceleration_axis_graph(
    output_path,
    output_dir,
    frame_dir,
    fieldname,
    student_value,
    challenge,
    include_theory,
    title,
    ylabel,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 5.8), dpi=150)
    if include_theory:
        theoretical_times, theoretical_components = theoretical_acceleration_component_series(output_dir)
        if fieldname in theoretical_components:
            axis.plot(theoretical_times, theoretical_components[fieldname], label="theory", **THEORY_STYLE)
    simulation_times, simulation_components = simulation_acceleration_component_series(frame_dir)
    if fieldname not in simulation_components:
        raise ValueError(f"{fieldname} is not available for simulation acceleration.")
    axis.plot(simulation_times, simulation_components[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    add_student_marker(axis, time_s, float(student_value), "mm/s^2")
    axis.set_title(f"{title} | student mark at {theory_challenge_condition_label(challenge)}")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def generate_theory_check_marked_artifact(job, category, challenge, result):
    simulation_run = linked_simulation(job)
    category = normalize_theory_category(category)
    if isinstance(challenge.get("expectedComponents"), dict) or isinstance(result.get("studentComponents"), dict):
        student_components = result.get("studentComponents")
        if not isinstance(student_components, dict):
            student_components = result.get("studentPositionMm")
        if not isinstance(student_components, dict):
            return None

        passed = bool(result.get("passed"))
        output_dir = discover_kinematics_output_dir(job)
        if not output_dir:
            return None

        if passed:
            generate_simulation_comparison_artifacts(job)
        else:
            generate_student_observation_artifacts(job)

        frame_dir, theoretical, actual, simulation, smooth_window = load_theory_check_plot_sources(
            job,
            output_dir,
            include_theory=passed,
        )

        rel_paths = theory_check_axis_rel_paths(category, passed)
        artifacts = []
        if category == "position":
            axis_configs = {
                "x": ("J4_x_mm", "J4 X Position Component", "J4 x (mm)", "mm"),
                "z": ("J4_z_mm", "J4 Z Position Component", "J4 z (mm)", "mm"),
            }
        elif category == "velocity":
            axis_configs = {
                "x": ("J4_vx_mm_s", "J4 X Velocity Component", "J4 vx (mm/s)", "mm/s"),
                "z": ("J4_vz_mm_s", "J4 Z Velocity Component", "J4 vz (mm/s)", "mm/s"),
            }
        else:
            axis_configs = {
                "x": ("J4_ax_mm_s2", "J4 X Acceleration Component", "J4 ax (mm/s^2)", "mm/s^2"),
                "z": ("J4_az_mm_s2", "J4 Z Acceleration Component", "J4 az (mm/s^2)", "mm/s^2"),
            }

        for component in ("x", "z"):
            if component not in student_components:
                continue
            rel_path = rel_paths[component]
            output_path = output_dir / rel_path
            fieldname, title, ylabel, unit = axis_configs[component]
            if category == "acceleration":
                plot_marked_acceleration_axis_graph(
                    output_path,
                    output_dir,
                    frame_dir,
                    fieldname,
                    student_components[component],
                    challenge,
                    include_theory=passed,
                    title=title,
                    ylabel=ylabel,
                )
            else:
                plot_marked_single_axis_graph(
                    output_path,
                    theoretical,
                    actual,
                    simulation,
                    smooth_window,
                    fieldname,
                    student_components[component],
                    challenge,
                    include_theory=passed,
                    title=title,
                    ylabel=ylabel,
                    unit=unit,
                )
            artifacts.append(
                {
                    "name": rel_path.as_posix(),
                    "url": kinematics_file_url(job["id"], rel_path, output_path),
                    "category": category,
                    "component": component,
                    "passed": passed,
                }
            )
        return artifacts or None

    passed = bool(result.get("passed"))
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return None

    rel_path = theory_check_target_rel_path(category, passed)
    output_path = output_dir / rel_path

    if passed:
        if category in {"position", "velocity"}:
            generate_simulation_comparison_artifacts(job)
        elif simulation_run:
            generate_acceleration_comparison_plot(output_dir, simulation_run["frame_dir"])
            plot_j4_center_acceleration_compare(
                output_dir / "J4_theoretical_virtual_joint_acceleration_compare.png",
                output_dir,
                simulation_run["frame_dir"],
            )
    else:
        generate_student_observation_artifacts(job)

    frame_dir, theoretical, actual, simulation, smooth_window = load_theory_check_plot_sources(
        job,
        output_dir,
        include_theory=passed,
    )

    if category == "position":
        student_position_mm = result.get("studentPositionMm")
        if not isinstance(student_position_mm, dict):
            return None
        plot_marked_position_graph(
            output_path,
            theoretical,
            actual,
            simulation,
            smooth_window,
            student_position_mm,
            challenge,
            include_theory=passed,
        )
    elif category == "acceleration":
        student_value = result.get("studentValue")
        if student_value is None:
            return None
        plot_marked_acceleration_graph(
            output_path,
            output_dir,
            frame_dir,
            student_value,
            challenge,
            include_theory=passed,
        )
    else:
        student_value = result.get("studentValue")
        if student_value is None:
            student_value = result.get("studentSpeedMmS")
        if student_value is None:
            return None
        plot_marked_speed_graph(
            output_path,
            theoretical,
            actual,
            simulation,
            smooth_window,
            student_value,
            challenge,
            include_theory=passed,
        )

    return {
        "name": rel_path.as_posix(),
        "url": kinematics_file_url(job["id"], rel_path, output_path),
        "category": category,
        "passed": passed,
    }


def reapply_passed_theory_check_markers(job):
    _, checks, _ = ensure_theory_state(job)
    for category in THEORY_CATEGORIES:
        result = checks.get(category)
        if not isinstance(result, dict) or not result.get("passed"):
            continue
        challenge = result.get("challenge")
        if not isinstance(challenge, dict):
            continue
        output_dir = discover_kinematics_output_dir(job)
        if not output_dir:
            continue
        marked_items = result.get("markedArtifacts")
        if not isinstance(marked_items, list):
            marked_item = result.get("markedArtifact")
            marked_items = [marked_item] if isinstance(marked_item, dict) else []
        markers_current = True
        if not marked_items:
            markers_current = False
        for item in marked_items:
            rel_name = item.get("name") if isinstance(item, dict) else None
            if not rel_name:
                markers_current = False
                break
            path = output_dir / rel_name
            expected_token = None
            url = item.get("url") if isinstance(item, dict) else None
            if isinstance(url, str) and "?v=" in url:
                expected_token = url.rsplit("?v=", 1)[-1]
            try:
                stat = path.stat()
            except OSError:
                markers_current = False
                break
            current_token = f"{stat.st_mtime_ns:x}-{stat.st_size:x}"
            if expected_token and current_token != expected_token:
                markers_current = False
                break
        if markers_current:
            continue
        try:
            marked_artifact = generate_theory_check_marked_artifact(job, category, challenge, result)
            if isinstance(marked_artifact, list):
                result["markedArtifacts"] = marked_artifact
                result["markedArtifact"] = marked_artifact[0] if marked_artifact else None
            elif marked_artifact:
                result["markedArtifact"] = marked_artifact
                result.pop("markedArtifacts", None)
            checks[category] = result
            job["theory_checks"] = checks
            if category == "velocity":
                job["theory_check"] = result
        except Exception as exc:
            job["theory_mark_error"] = str(exc)
            print(f"theory check mark reapply failed: {exc}")


def normalize_theory_category(value):
    category = str(value or "velocity").strip().lower()
    return category if category in THEORY_CATEGORIES else "velocity"


def ensure_theory_state(job):
    legacy_unlocked = bool(job.get("theory_unlocked"))
    unlocks = job.get("theory_unlocks")
    if not isinstance(unlocks, dict):
        unlocks = {category: legacy_unlocked for category in THEORY_CATEGORIES}
    else:
        unlocks = {
            category: bool(unlocks.get(category, legacy_unlocked and category == "velocity"))
            for category in THEORY_CATEGORIES
        }

    checks = job.get("theory_checks")
    if not isinstance(checks, dict):
        checks = {category: None for category in THEORY_CATEGORIES}
        if job.get("theory_check"):
            checks["velocity"] = job.get("theory_check")
    else:
        checks = {category: checks.get(category) for category in THEORY_CATEGORIES}

    challenges = job.get("theory_challenges")
    if not isinstance(challenges, dict):
        challenges = {category: None for category in THEORY_CATEGORIES}
        if job.get("theory_challenge"):
            challenges["velocity"] = job.get("theory_challenge")
    else:
        challenges = {category: challenges.get(category) for category in THEORY_CATEGORIES}

    job["theory_unlocks"] = unlocks
    job["theory_checks"] = checks
    job["theory_challenges"] = challenges
    job["theory_unlocked"] = all(unlocks.values())
    job["theory_check"] = checks.get("velocity")
    job["theory_challenge"] = challenges.get("velocity")
    return unlocks, checks, challenges


def theory_tolerance(category, expected_value):
    category = normalize_theory_category(category)
    expected_abs = abs(float(expected_value))
    if category == "position":
        return max(1.0, expected_abs * 0.02)
    if category == "acceleration":
        return max(THEORY_ACCELERATION_FLOOR_MM_S2, expected_abs * 0.05)
    return max(2.0, expected_abs * 0.05)


def theory_valid_time_indices(times):
    duration = max(times) if times else 0.0
    margin = min(THEORY_CHALLENGE_EDGE_MARGIN_S, max(0.0, duration * 0.10))
    if duration > margin * 2:
        return [
            index for index, value in enumerate(times)
            if margin <= value <= duration - margin
        ]
    return list(range(len(times)))


def dominant_joint_index_at_row(data, row_index):
    velocity_candidates = []
    range_candidates = []
    angle_candidates = []
    for joint_index in range(1, NUM_JOINTS + 1):
        velocity_values = data.get(f"q{joint_index}_deg_s") or []
        velocity = abs(velocity_values[row_index]) if row_index < len(velocity_values) else 0.0
        velocity_candidates.append((velocity, joint_index))

        angle_values = data.get(f"q{joint_index}_deg") or []
        angle_range = max(angle_values) - min(angle_values) if angle_values else 0.0
        range_candidates.append((abs(angle_range), joint_index))
        angle = abs(angle_values[row_index]) if row_index < len(angle_values) else 0.0
        angle_candidates.append((angle, joint_index))

    velocity, joint_index = max(velocity_candidates, key=lambda item: item[0])
    if velocity > 1e-9:
        return joint_index
    angle_range, joint_index = max(range_candidates, key=lambda item: item[0])
    if angle_range > 1e-9:
        return joint_index
    _, joint_index = max(angle_candidates, key=lambda item: item[0])
    return joint_index


def normalized_abs_angle_deg(angle_deg):
    try:
        angle = float(angle_deg)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(angle):
        return None
    return abs(((angle + 180.0) % 360.0) - 180.0)


def special_angle_distance_deg(angle_deg, include_zero=False):
    normalized = normalized_abs_angle_deg(angle_deg)
    if normalized is None:
        return float("inf")
    candidates = THEORY_CHALLENGE_SPECIAL_ANGLES_DEG
    if include_zero:
        candidates = (0.0,) + candidates
    return min(abs(normalized - special_angle) for special_angle in candidates)


def theory_trigger_angle_info(data, row_index, include_zero=False):
    joint_index = dominant_joint_index_at_row(data, row_index)
    angle_values = data.get(f"q{joint_index}_deg") or []
    angle_deg = angle_values[row_index] if row_index < len(angle_values) else None
    distance_deg = special_angle_distance_deg(angle_deg, include_zero=include_zero)
    return {
        "jointIndex": joint_index,
        "angleDeg": angle_deg,
        "specialAngleDistanceDeg": distance_deg,
        "isSpecialAngle": distance_deg <= THEORY_CHALLENGE_SPECIAL_ANGLE_TOLERANCE_DEG,
    }


def select_special_angle_challenge_candidate(data, candidates, include_zero=False):
    candidates = list(candidates)
    if not candidates:
        return None

    peak_value = max((abs(value) for value, _ in candidates), default=0.0)
    minimum_value = peak_value * THEORY_CHALLENGE_MIN_PEAK_RATIO if peak_value > 1e-9 else 0.0
    eligible = [
        (value, index)
        for value, index in candidates
        if abs(value) >= minimum_value
    ] or candidates

    def sort_key(item):
        value, index = item
        info = theory_trigger_angle_info(data, index, include_zero=include_zero)
        special_rank = 0 if info["isSpecialAngle"] else 1
        return (
            special_rank,
            info["specialAngleDistanceDeg"],
            -abs(value),
            index,
        )

    return min(eligible, key=sort_key)


def public_theory_challenge(challenge):
    if not challenge:
        return None
    category = normalize_theory_category(challenge.get("category"))
    meta = THEORY_CATEGORY_META[category]
    return {
        "id": challenge["id"],
        "category": category,
        "categoryLabel": meta["label"],
        "joint": challenge["joint"],
        "jointIndex": challenge["jointIndex"],
        "timeS": challenge["timeS"],
        "triggerJoint": challenge.get("triggerJoint"),
        "triggerAngleDeg": challenge.get("triggerAngleDeg"),
        "valueLabel": challenge.get("valueLabel", meta["valueLabel"]),
        "inputLabel": challenge.get("inputLabel", meta["inputLabel"]),
        "unit": challenge.get("unit", meta["unit"]),
        "targetComponent": challenge.get("targetComponent"),
        "targetComponents": challenge.get("targetComponents"),
        "formulaTitle": challenge.get("formulaTitle"),
        "formulaText": challenge.get("formulaText"),
        "jointAnglesDeg": challenge.get("jointAnglesDeg"),
        "jointAngularVelocitiesDegS": challenge.get("jointAngularVelocitiesDegS"),
        "jointAngularVelocitiesRadS": challenge.get("jointAngularVelocitiesRadS"),
        "jointAngularAccelerationsRadS2": challenge.get("jointAngularAccelerationsRadS2"),
        "jointCentersMm": challenge.get("jointCentersMm"),
        "jointAxes": challenge.get("jointAxes"),
        "positionVectorsToTargetMm": challenge.get("positionVectorsToTargetMm"),
        "simplifiedContributions": challenge.get("simplifiedContributions"),
        "armLengthReferenceMm": challenge.get("armLengthReferenceMm"),
        "tolerancePolicy": challenge.get("tolerancePolicy", meta["tolerancePolicy"]),
        "selectionNote": challenge.get("selectionNote", "题目自动避开实验起止边界附近时间点。"),
    }


def generate_theory_challenge(job, category="velocity"):
    category = normalize_theory_category(category)
    meta = THEORY_CATEGORY_META[category]
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return None

    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    if not theoretical_csv.is_file():
        return None

    source_mtime_ns = theoretical_csv.stat().st_mtime_ns
    _, _, challenges = ensure_theory_state(job)
    existing = challenges.get(category)
    if (
        existing
        and existing.get("sourceMtimeNs") == source_mtime_ns
        and existing.get("category") == category
        and existing.get("schemaVersion") == THEORY_CHALLENGE_SCHEMA_VERSION
        and isinstance(existing.get("expectedComponents"), dict)
    ):
        return existing

    data = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
    ensure_joint_angle_velocity_fields(data)
    times = data.get("time_s") or []
    if not times:
        return None

    valid_time_indices = theory_valid_time_indices(times)
    if not valid_time_indices:
        return None

    target_joint_index = THEORY_CHALLENGE_TARGET_JOINT
    target_joint_name = f"J{target_joint_index}"
    target_fieldname = None
    target_component = None
    target_components = ("x", "z")
    expected_components = None
    threshold = None
    target_peak = None
    selection = f"{category}_at_angle"

    if category == "position":
        component_values = {}
        for component in ("x", "y", "z"):
            fieldname = f"{target_joint_name}_{component}_mm"
            values = data.get(fieldname)
            if not values:
                return None
            component_values[component] = values
        reference_index = valid_time_indices[0]
        reference_center = (
            component_values["x"][reference_index],
            component_values["y"][reference_index],
            component_values["z"][reference_index],
        )
        if not component_values:
            return None
        position_candidates = [
            (
                vector_norm(
                    (
                        component_values["x"][index] - reference_center[0],
                        component_values["y"][index] - reference_center[1],
                        component_values["z"][index] - reference_center[2],
                    )
                ),
                index,
            )
            for index in valid_time_indices
        ]
        position_peak = max((value for value, _ in position_candidates), default=0.0)
        selected_candidate = select_special_angle_challenge_candidate(
            data,
            position_candidates,
            include_zero=position_peak <= 1e-9,
        )
        if selected_candidate is None:
            return None
        _, row_index = selected_candidate
        expected_value = None
        value_label = f"{target_joint_name} X/Z 位置分量"
        input_label = "计算位置 X/Z mm"
        formula_title = f"{target_joint_name} X/Z 位置分量"
        formula_text = "根据正运动学逐级变换得到目标关节中心坐标，并输入 X 和 Z 两个分量。"
        selection_note = "位置题优先选择 J4 空间位置变化明显、且触发关节接近 15° 整倍数特殊角的点，例如 30/45/60/90°。"
    elif category == "acceleration":
        _, acceleration_components = wide_joint_center_acceleration_component_series(data, str(theoretical_csv))
        ax_values = acceleration_components[f"{target_joint_name}_ax_mm_s2"]
        az_values = acceleration_components[f"{target_joint_name}_az_mm_s2"]
        target_values = [
            math.hypot(ax_value, az_value)
            for ax_value, az_value in zip(ax_values, az_values)
        ]
        target_peak = max((abs(target_values[index]) for index in valid_time_indices), default=0.0)
        threshold = max(THEORY_ACCELERATION_FLOOR_MM_S2, target_peak * THEORY_CHALLENGE_MIN_PEAK_RATIO)
        candidates = [
            (abs(target_values[index]), index)
            for index in valid_time_indices
            if abs(target_values[index]) >= threshold
        ]
        selected_peak_candidate = bool(candidates)
        if not candidates:
            candidates = [(abs(target_values[index]), index) for index in valid_time_indices]
        selected_candidate = select_special_angle_challenge_candidate(
            data,
            candidates,
            include_zero=target_peak <= 1e-9,
        )
        if selected_candidate is None:
            return None
        expected_value, row_index = selected_candidate
        value_label = f"{target_joint_name} X/Z 加速度分量"
        input_label = "计算加速度 ax/az mm/s^2"
        formula_title = f"{target_joint_name} X/Z 加速度分量"
        formula_text = "按指导书式 4.2-9（a = J q̈ + J̇ q̇）计算 J4 加速度，并输入 ax 和 az 两个分量。"
        if selected_peak_candidate:
            selection_note = "加速度题优先选择 J4 理论加速度较明显、且触发关节接近 15° 整倍数特殊角的点，并避开启动/停止边界伪峰。"
        else:
            selection_note = "当前轨迹有效区间内 J4 理论加速度较小，系统优先选择接近 15° 整倍数特殊角的有效点，并避开启动/停止边界伪峰。"
    else:
        vx_values = data.get(f"{target_joint_name}_vx_mm_s")
        vz_values = data.get(f"{target_joint_name}_vz_mm_s")
        if not vx_values or not vz_values:
            return None
        target_values = [
            math.hypot(vx_value, vz_value)
            for vx_value, vz_value in zip(vx_values, vz_values)
        ]
        target_peak = max((abs(value) for value in target_values), default=0.0)
        threshold = max(THEORY_CHALLENGE_MIN_SPEED_MM_S, target_peak * THEORY_CHALLENGE_MIN_PEAK_RATIO)
        candidates = []
        for candidate_index in valid_time_indices:
            speed = abs(target_values[candidate_index])
            if speed >= threshold:
                candidates.append((speed, candidate_index))
        if not candidates:
            candidates = [
                (abs(target_values[candidate_index]), candidate_index)
                for candidate_index in valid_time_indices
            ]
        selected_candidate = select_special_angle_challenge_candidate(
            data,
            candidates,
            include_zero=target_peak <= 1e-9,
        )
        if selected_candidate is None:
            return None
        expected_value, row_index = selected_candidate
        value_label = meta["valueLabel"]
        input_label = meta["inputLabel"]
        formula_title = "J4 X/Z 速度分量代入公式"
        formula_text = "v_P = omega x r；多关节运动时按各级关节贡献叠加，并输入 vx 和 vz 两个分量。"
        if target_peak <= 1e-9:
            selection_note = "当前轨迹 J4 理论速度全程为 0，本题允许输入 0 mm/s。"
        elif expected_value < threshold:
            selection_note = "当前轨迹 J4 理论速度低于常规出题阈值，系统优先选择接近 15° 整倍数特殊角的有效点出题。"
        else:
            selection_note = "速度题固定为 J4 关节中心，优先选择接近 15° 整倍数特殊角的有效点，并避开接近零速度点和实验起止边界附近时间点。"

    active_joint_indices = tuple(range(1, target_joint_index))
    joint_centers = {}
    all_joint_centers = {}
    joint_axes = {}
    position_vectors = {}
    simplified_contributions = []
    joint_angles = {}
    joint_velocities_deg_s = {}
    joint_velocities_rad_s = {}
    joint_accelerations_rad_s2 = {}

    target_center = (
        data[f"{target_joint_name}_x_mm"][row_index],
        data[f"{target_joint_name}_y_mm"][row_index],
        data[f"{target_joint_name}_z_mm"][row_index],
    )
    expected_position_mm = None
    if category == "position":
        expected_position_mm = {
            "x": target_center[0],
            "y": target_center[1],
            "z": target_center[2],
        }
        expected_value = vector_norm(target_center)
        expected_components = {
            "x": target_center[0],
            "z": target_center[2],
        }
    elif category == "velocity":
        expected_components = {
            "x": data[f"{target_joint_name}_vx_mm_s"][row_index],
            "z": data[f"{target_joint_name}_vz_mm_s"][row_index],
        }
        expected_value = math.hypot(expected_components["x"], expected_components["z"])
    elif category == "acceleration":
        _, acceleration_components = wide_joint_center_acceleration_component_series(data, str(theoretical_csv))
        expected_components = {
            "x": acceleration_components[f"{target_joint_name}_ax_mm_s2"][row_index],
            "z": acceleration_components[f"{target_joint_name}_az_mm_s2"][row_index],
        }
        expected_value = math.hypot(expected_components["x"], expected_components["z"])

    for joint_index in range(1, NUM_JOINTS + 1):
        joint_name = f"J{joint_index}"
        all_joint_centers[joint_name] = {
            "x": data[f"{joint_name}_x_mm"][row_index],
            "y": data[f"{joint_name}_y_mm"][row_index],
            "z": data[f"{joint_name}_z_mm"][row_index],
        }

    for joint_index in range(1, target_joint_index + 1):
        joint_name = f"J{joint_index}"
        joint_centers[joint_name] = all_joint_centers[joint_name]
        joint_angles[joint_name] = data[f"q{joint_index}_deg"][row_index]

    trigger_joint_index = dominant_joint_index_at_row(data, row_index)
    trigger_joint_name = f"J{trigger_joint_index}"
    trigger_angle_values = data.get(f"q{trigger_joint_index}_deg") or []
    trigger_angle_deg = (
        trigger_angle_values[row_index]
        if row_index < len(trigger_angle_values)
        else None
    )

    axes_source_angles = [data[f"q{index}_deg"][row_index] for index in range(1, NUM_JOINTS + 1)]
    try:
        axes = calculate_fallback_joint_axes(axes_source_angles)
    except Exception:
        axes = {}

    for joint_index in active_joint_indices:
        joint_name = f"J{joint_index}"
        center = joint_centers[joint_name]
        r_vector = (
            target_center[0] - center["x"],
            target_center[1] - center["y"],
            target_center[2] - center["z"],
        )
        position_vectors[f"{joint_name}->J4"] = {
            "x": r_vector[0],
            "y": r_vector[1],
            "z": r_vector[2],
            "norm": vector_norm(r_vector),
        }
        axis = axes.get(joint_name)
        if axis:
            joint_axes[joint_name] = {
                "x": axis[0],
                "y": axis[1],
                "z": axis[2],
            }
        velocity_deg_s = data[f"q{joint_index}_deg_s"][row_index]
        joint_velocities_deg_s[joint_name] = velocity_deg_s
        velocity_rad_s = velocity_deg_s * 3.141592653589793 / 180.0
        joint_velocities_rad_s[joint_name] = velocity_rad_s
        if data.get(f"q{joint_index}_deg_s2"):
            joint_accelerations_rad_s2[joint_name] = math.radians(data[f"q{joint_index}_deg_s2"][row_index])
        if axis:
            r_norm = vector_norm(r_vector)
            cross_axis_r = cross_product(axis, r_vector)
            cross_norm = vector_norm(cross_axis_r)
            sin_theta = cross_norm / r_norm if r_norm > 1e-12 else 0.0
            direction_unit = (
                cross_axis_r[0] / cross_norm,
                cross_axis_r[1] / cross_norm,
                cross_axis_r[2] / cross_norm,
            ) if cross_norm > 1e-12 else (0.0, 0.0, 0.0)
            simplified_contributions.append(
                {
                    "joint": joint_name,
                    "omegaRadS": velocity_rad_s,
                    "rNormMm": r_norm,
                    "sinTheta": sin_theta,
                    "directionUnit": {
                        "x": direction_unit[0],
                        "y": direction_unit[1],
                        "z": direction_unit[2],
                    },
                    "thetaDeg": math.degrees(math.asin(max(-1.0, min(1.0, sin_theta)))),
                }
            )

    challenge = {
        "id": f"{source_mtime_ns}-{category}-J{target_joint_index}-{row_index}",
        "schemaVersion": THEORY_CHALLENGE_SCHEMA_VERSION,
        "category": category,
        "joint": target_joint_name,
        "jointIndex": target_joint_index,
        "timeS": times[row_index],
        "rowIndex": row_index,
        "triggerJoint": trigger_joint_name,
        "triggerAngleDeg": trigger_angle_deg,
        "expectedValue": expected_value,
        "expectedPositionMm": expected_position_mm,
        "expectedComponents": expected_components,
        "expectedSpeedMmS": expected_value if category == "velocity" else None,
        "valueLabel": value_label,
        "inputLabel": input_label,
        "unit": meta["unit"],
        "targetFieldname": target_fieldname,
        "targetComponent": target_component,
        "targetComponents": target_components,
        "thresholdMmS": threshold,
        "peakSpeedMmS": target_peak,
        "selection": selection,
        "formulaTitle": formula_title,
        "formulaText": formula_text,
        "tolerancePolicy": meta["tolerancePolicy"],
        "selectionNote": selection_note,
        "jointAnglesDeg": joint_angles,
        "jointAngularVelocitiesDegS": joint_velocities_deg_s,
        "jointAngularVelocitiesRadS": joint_velocities_rad_s,
        "jointAngularAccelerationsRadS2": joint_accelerations_rad_s2,
        "jointCentersMm": joint_centers,
        "jointAxes": joint_axes,
        "positionVectorsToTargetMm": position_vectors,
        "simplifiedContributions": simplified_contributions,
        "armLengthReferenceMm": {
            "calibratedJ1ToJ2": distance_between_points(all_joint_centers["J1"], all_joint_centers["J2"]),
            "calibratedJ2ToJ3": distance_between_points(all_joint_centers["J2"], all_joint_centers["J3"]),
            "calibratedJ3ToJ4": distance_between_points(all_joint_centers["J3"], all_joint_centers["J4"]),
            "calibratedJ4ToJ5": distance_between_points(all_joint_centers["J4"], all_joint_centers["J5"]),
            "calibratedJ5ToJ6": distance_between_points(all_joint_centers["J5"], all_joint_centers["J6"]),
            "drawingJ1Height": 152.0,
            "drawingJ1ToJ2Offset": 138.0,
            "drawingJ2ToJ3": 425.0,
            "drawingJ3ToJ4": 395.0,
            "drawingJ4ToJ5": 102.0,
            "drawingJ5ToJ6": 102.0,
        },
        "sourceMtimeNs": source_mtime_ns,
    }
    challenges[category] = challenge
    if category == "velocity":
        job["theory_challenge"] = challenge
    return challenge


def verify_theory_calculation(payload):
    if not runs.CURRENT_KINEMATICS_JOB:
        raise RuntimeError("请先运行实验并生成理论结果。")

    job = runs.CURRENT_KINEMATICS_JOB
    category = normalize_theory_category(payload.get("category"))
    meta = THEORY_CATEGORY_META[category]
    challenge = generate_theory_challenge(job, category)
    if not challenge:
        raise RuntimeError(f"尚未生成可用于验证的{meta['label']}题目，请先运行实验或调整运动参数。")

    challenge_id = payload.get("challengeId")
    if challenge_id and str(challenge_id) != str(challenge["id"]):
        raise ValueError("当前理论计算题目已更新，请刷新状态后再提交。")

    expected_value = challenge["expectedValue"]
    student_value = None
    abs_error = None
    tolerance = None
    student_position_mm = None
    expected_position_mm = None
    student_components = None
    expected_components = challenge.get("expectedComponents")
    component_errors = None
    component_tolerances = None

    if isinstance(expected_components, dict):
        raw_components = payload.get("studentComponents")
        if not isinstance(raw_components, dict):
            raw_components = payload.get("studentPositionMm")
        if not isinstance(raw_components, dict):
            raw_components = {
                "x": payload.get("studentX"),
                "z": payload.get("studentZ"),
            }
        try:
            student_components = {
                component: float(raw_components.get(component))
                for component in ("x", "z")
            }
        except Exception as exc:
            raise ValueError(f"{meta['label']}计算结果必须同时包含 X/Z 两个数字。") from exc
        component_errors = {
            component: abs(student_components[component] - float(expected_components[component]))
            for component in ("x", "z")
        }
        component_tolerances = {
            component: theory_tolerance(category, float(expected_components[component]))
            for component in ("x", "z")
        }
        passed = all(
            component_errors[component] <= component_tolerances[component] + 1e-12
            for component in ("x", "z")
        )
        abs_error = max(component_errors.values())
        tolerance = max(component_tolerances.values())
        if category == "position":
            expected_position_mm = challenge.get("expectedPositionMm")
            student_position_mm = {
                "x": student_components["x"],
                "z": student_components["z"],
            }
    else:
        try:
            raw_student_value = payload.get("studentValue")
            if raw_student_value is None:
                raw_student_value = payload.get("studentSpeedMmS")
            student_value = float(raw_student_value)
        except Exception as exc:
            raise ValueError("学生计算结果必须是数字。") from exc
        if category in {"velocity", "acceleration"} and student_value < 0:
            raise ValueError(f"{meta['label']}大小不能为负数。")

        abs_error = abs(student_value - expected_value)
        tolerance = theory_tolerance(category, expected_value)
        passed = abs_error <= tolerance + 1e-12

    result = {
        "ok": True,
        "passed": passed,
        "category": category,
        "categoryLabel": meta["label"],
        "challenge": public_theory_challenge(challenge),
        "joint": challenge["joint"],
        "requestedTimeS": challenge["timeS"],
        "matchedTimeS": challenge["timeS"],
        "triggerJoint": challenge.get("triggerJoint"),
        "triggerAngleDeg": challenge.get("triggerAngleDeg"),
        "valueLabel": challenge.get("valueLabel", meta["valueLabel"]),
        "unit": meta["unit"],
        "tolerancePolicy": meta["tolerancePolicy"],
    }
    if category == "position":
        result["studentPositionMm"] = student_position_mm
        result["studentComponents"] = student_components
    else:
        if student_components is not None:
            result["studentComponents"] = student_components
        else:
            result["studentValue"] = student_value

    if passed:
        unlocks, checks, _ = ensure_theory_state(job)
        unlocks[category] = True
        job["theory_unlocked"] = all(unlocks.values())
        if isinstance(expected_components, dict):
            result.update(
                {
                    "expectedPositionMm": expected_position_mm,
                    "expectedComponents": expected_components,
                    "componentErrors": component_errors,
                    "componentTolerances": component_tolerances,
                    "componentErrorsMm": component_errors if category == "position" else None,
                    "componentTolerancesMm": component_tolerances if category == "position" else None,
                    "absError": abs_error,
                    "tolerance": tolerance,
                    "message": f"{meta['label']}计算通过，当前分类理论曲线已解锁。",
                }
            )
        else:
            result.update(
                {
                    "expectedValue": expected_value,
                    "absError": abs_error,
                    "tolerance": tolerance,
                    "message": f"{meta['label']}计算通过，当前分类理论曲线已解锁。",
                }
            )
    else:
        result.update(
            {
                "message": f"{meta['label']}计算未通过，当前分类理论曲线暂不解锁。",
                "hints": [
                    "检查题目分类、单位和输入框单位是否一致。",
                    "检查是否使用了题目给出的触发关节角度对应的理论点。",
                    "当前题目需要同时检查 J4 的 X/Z 两个分量；速度题检查 omega x r 叠加，加速度题检查速度分量曲线差分。",
                    f"当前允许误差：{meta['tolerancePolicy']}",
                ],
            }
        )

    if category == "velocity":
        result["studentSpeedMmS"] = student_value
        if passed:
            result.update(
                {
                    "expectedSpeedMmS": expected_value,
                    "absErrorMmS": abs_error,
                    "toleranceMmS": tolerance,
                }
            )
    try:
        marked_artifact = generate_theory_check_marked_artifact(job, category, challenge, result)
        if marked_artifact:
            if isinstance(marked_artifact, list):
                result["markedArtifacts"] = marked_artifact
                result["markedArtifact"] = marked_artifact[0] if marked_artifact else None
            else:
                result["markedArtifact"] = marked_artifact
    except Exception as exc:
        result["markError"] = str(exc)
        job["theory_mark_error"] = str(exc)
        print(f"theory check mark generation failed: {exc}")
    unlocks, checks, _ = ensure_theory_state(job)
    checks[category] = result
    job["theory_checks"] = checks
    if category == "velocity":
        job["theory_check"] = result
    return result
