"""Reading the theory, simulation and measured CSVs into time series for the page's figures."""

import math

from fr5lab.model import forward_kinematics

from .config import (
    CHRONO_DH_ORIGIN_X_MM,
    CHRONO_DH_ORIGIN_Y_MM,
    CHRONO_DH_ORIGIN_Z_MM,
    JOINT_NAMES,
    KINEMATICS_J1_Z_MM,
    NUM_JOINTS,
    SIMULATION_DIRECT_NORM_TOLERANCE,
    SIMULATION_JOINT_ANGLE_SIGNS,
)


def joint_centers_by_name(joint_angles):
    return dict(zip(JOINT_NAMES, map(tuple, forward_kinematics(joint_angles).centers)))


def joint_axes_by_name(joint_angles):
    return dict(zip(JOINT_NAMES, map(tuple, forward_kinematics(joint_angles).axes)))


def finite_difference_values(times, values):
    if len(times) != len(values) or len(times) < 2:
        return []

    derivatives = []
    last_index = len(values) - 1
    for index, value in enumerate(values):
        if index == 0:
            left_index = 0
            right_index = 1
        elif index == last_index:
            left_index = last_index - 1
            right_index = last_index
        else:
            left_index = index - 1
            right_index = index + 1

        dt = float(times[right_index]) - float(times[left_index])
        if abs(dt) < 1e-12:
            derivatives.append(0.0)
            continue
        derivatives.append((float(values[right_index]) - float(values[left_index])) / dt)
    return derivatives


def theoretical_acceleration_series(output_dir):
    csv_path = output_dir / "theoretical_joint_centers.csv"
    data = read_wide_kinematics_csv(csv_path, normalize_time=False)
    return wide_joint_center_acceleration_series(data, str(csv_path))


def suppress_velocity_boundary_acceleration_spikes(
    times,
    vx_values,
    vy_values,
    vz_values,
    acceleration_values,
    min_moving_speed=1.0,
    zero_speed=1e-6,
    max_interval_s=0.08,
):
    filtered = list(acceleration_values)
    count = min(len(times), len(vx_values), len(vy_values), len(vz_values), len(filtered))
    for index in range(count - 1):
        try:
            time_value = float(times[index])
            next_time = float(times[index + 1])
            speed = vector_norm((vx_values[index], vy_values[index], vz_values[index]))
            next_speed = vector_norm((vx_values[index + 1], vy_values[index + 1], vz_values[index + 1]))
        except (TypeError, ValueError):
            continue
        interval_s = next_time - time_value
        if not 0.0 <= interval_s <= max_interval_s:
            continue
        stops = speed >= min_moving_speed and next_speed <= zero_speed
        starts = speed <= zero_speed and next_speed >= min_moving_speed
        if stops or starts:
            filtered[index] = 0.0
            filtered[index + 1] = 0.0
    return filtered


def has_direct_acceleration_columns(data):
    return all(
        data.get(f"{joint_name}_{component}_mm_s2")
        for joint_name in JOINT_NAMES
        for component in ("ax", "ay", "az")
    )


def wide_joint_center_acceleration_series(data, source_name):
    times = data.get("time_s") or []
    if len(times) < 2:
        raise ValueError(f"{source_name} needs at least two time samples.")
    if has_direct_acceleration_columns(data):
        # Theory CSVs carry analytic accelerations (base-point method), which have no
        # start/stop spikes to suppress.
        return times, [
            [
                math.sqrt(ax_value * ax_value + ay_value * ay_value + az_value * az_value)
                for ax_value, ay_value, az_value in zip(
                    data[f"{joint_name}_ax_mm_s2"], data[f"{joint_name}_ay_mm_s2"], data[f"{joint_name}_az_mm_s2"]
                )
            ]
            for joint_name in JOINT_NAMES
        ]

    accelerations = []
    for joint_name in JOINT_NAMES:
        vx = data[f"{joint_name}_vx_mm_s"]
        vy = data[f"{joint_name}_vy_mm_s"]
        vz = data[f"{joint_name}_vz_mm_s"]
        ax_values = finite_difference_values(times, vx)
        ay_values = finite_difference_values(times, vy)
        az_values = finite_difference_values(times, vz)
        acceleration_values = [
            math.sqrt(ax_value * ax_value + ay_value * ay_value + az_value * az_value)
            for ax_value, ay_value, az_value in zip(ax_values, ay_values, az_values)
        ]
        accelerations.append(
            suppress_velocity_boundary_acceleration_spikes(
                times,
                vx,
                vy,
                vz,
                acceleration_values,
            )
        )
    return times, accelerations


def wide_joint_center_acceleration_component_series(data, source_name):
    times = data.get("time_s") or []
    if len(times) < 2:
        raise ValueError(f"{source_name} needs at least two time samples.")

    if has_direct_acceleration_columns(data):
        return times, {
            f"{joint_name}_{component}_mm_s2": data[f"{joint_name}_{component}_mm_s2"]
            for joint_name in JOINT_NAMES
            for component in ("ax", "ay", "az")
        }

    components = {}
    for joint_name in JOINT_NAMES:
        components[f"{joint_name}_ax_mm_s2"] = finite_difference_values(times, data[f"{joint_name}_vx_mm_s"])
        components[f"{joint_name}_ay_mm_s2"] = finite_difference_values(times, data[f"{joint_name}_vy_mm_s"])
        components[f"{joint_name}_az_mm_s2"] = finite_difference_values(times, data[f"{joint_name}_vz_mm_s"])
    return times, components


def simulation_acceleration_component_series(frame_dir):
    kinematics_path = frame_dir / "kinematics.csv"
    if not kinematics_path.is_file():
        times, accelerations = simulation_acceleration_series(frame_dir)
        return times, {f"{joint_name}_acceleration_mm_s2": values for joint_name, values in zip(JOINT_NAMES, accelerations)}

    data = read_simulation_kinematics_csv(kinematics_path)
    times = data.get("time_s") or []
    direct_fields = {}
    if times and all(
        data.get(f"{joint_name}_{component}_mm_s2")
        for joint_name in JOINT_NAMES
        for component in ("ax", "ay", "az")
    ):
        for joint_name in JOINT_NAMES:
            for component in ("ax", "ay", "az"):
                direct_fields[f"{joint_name}_{component}_mm_s2"] = data[f"{joint_name}_{component}_mm_s2"]
        return times, direct_fields
    return wide_joint_center_acceleration_component_series(data, str(kinematics_path))


def theoretical_acceleration_component_series(output_dir):
    csv_path = output_dir / "theoretical_joint_centers.csv"
    data = read_wide_kinematics_csv(csv_path, normalize_time=False)
    return wide_joint_center_acceleration_component_series(data, str(csv_path))


def simulation_acceleration_series(frame_dir):
    import csv

    kinematics_path = frame_dir / "kinematics.csv"
    if kinematics_path.is_file():
        data = read_simulation_kinematics_csv(kinematics_path)
        direct_series = direct_joint_center_acceleration_series(data)
        if direct_series is not None:
            return direct_series
        return wide_joint_center_acceleration_series(data, str(kinematics_path))

    csv_path = frame_dir / "joint_acceleration.csv"
    times = []
    accelerations = [[] for _ in range(NUM_JOINTS)]
    with csv_path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            times.append(float(row["time_s"]))
            for index in range(NUM_JOINTS):
                mm_s2_key = f"J{index + 1}_mm_s2"
                m_s2_key = f"J{index + 1}_m_s2"
                legacy_key = f"J{index + 1}"
                if mm_s2_key in row:
                    value = float(row[mm_s2_key])
                elif m_s2_key in row:
                    value = float(row[m_s2_key]) * 1000.0
                else:
                    value = float(row.get(legacy_key, 0.0)) * 1000.0
                accelerations[index].append(value)
    if not times:
        raise ValueError(f"{csv_path} has no rows.")
    return times, accelerations


def smooth_series(values, window_size):
    if window_size <= 1 or len(values) <= 2:
        return values[:]

    window_size = min(window_size, len(values))
    if window_size % 2 == 0:
        window_size -= 1
    if window_size < 3:
        return values[:]

    half_window = window_size // 2
    smoothed = []
    for index in range(len(values)):
        left = max(0, index - half_window)
        right = min(len(values), index + half_window + 1)
        smoothed.append(sum(values[left:right]) / (right - left))
    return smoothed


def read_wide_kinematics_csv(path, normalize_time=False):
    import csv

    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{path} has no rows.")

    data = {key: [] for key in rows[0].keys()}
    for row in rows:
        for key, value in row.items():
            data[key].append(float(value))

    if normalize_time and data.get("time_s"):
        start_time = data["time_s"][0]
        data["time_s"] = [value - start_time for value in data["time_s"]]
    return data


def distance_between_points(first, second):
    return vector_norm((
        float(second["x"]) - float(first["x"]),
        float(second["y"]) - float(first["y"]),
        float(second["z"]) - float(first["z"]),
    ))


def cross_product(first, second):
    return (
        float(first[1]) * float(second[2]) - float(first[2]) * float(second[1]),
        float(first[2]) * float(second[0]) - float(first[0]) * float(second[2]),
        float(first[0]) * float(second[1]) - float(first[1]) * float(second[0]),
    )


def ensure_joint_angle_velocity_fields(data):
    for joint_index in range(1, NUM_JOINTS + 1):
        velocity_field = f"q{joint_index}_deg_s"
        angle_field = f"q{joint_index}_deg"
        if velocity_field in data:
            continue

        velocities = [0.0]
        for row_index in range(1, len(data["time_s"])):
            dt = data["time_s"][row_index] - data["time_s"][row_index - 1]
            if dt <= 0:
                velocities.append(0.0)
            else:
                velocities.append((data[angle_field][row_index] - data[angle_field][row_index - 1]) / dt)
        data[velocity_field] = velocities


def vector_norm(vector):
    return (vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2) ** 0.5


def calculate_fallback_joint_axes(joint_angles):
    return joint_axes_by_name(joint_angles)


def recalculate_joint_center_fields_from_angles(data):
    times = data.get("time_s") or []
    row_count = len(times)
    center_rows = []
    for row_index in range(row_count):
        joint_angles = [data[f"q{index}_deg"][row_index] for index in range(1, NUM_JOINTS + 1)]
        center_rows.append(joint_centers_by_name(joint_angles))

    for joint_name in JOINT_NAMES:
        data[f"{joint_name}_x_mm"] = [row[joint_name][0] for row in center_rows]
        data[f"{joint_name}_y_mm"] = [row[joint_name][1] for row in center_rows]
        data[f"{joint_name}_z_mm"] = [row[joint_name][2] for row in center_rows]

        vx_values = []
        vy_values = []
        vz_values = []
        speed_values = []
        previous_center = None
        previous_time = None
        for row_index, centers in enumerate(center_rows):
            center = centers[joint_name]
            time_value = float(times[row_index])
            if previous_center is None or previous_time is None:
                velocity = (0.0, 0.0, 0.0)
            else:
                dt = time_value - previous_time
                if abs(dt) < 1e-12:
                    velocity = (0.0, 0.0, 0.0)
                else:
                    velocity = (
                        (center[0] - previous_center[0]) / dt,
                        (center[1] - previous_center[1]) / dt,
                        (center[2] - previous_center[2]) / dt,
                    )
            vx_values.append(velocity[0])
            vy_values.append(velocity[1])
            vz_values.append(velocity[2])
            speed_values.append(vector_norm(velocity))
            previous_center = center
            previous_time = time_value

        data[f"{joint_name}_vx_mm_s"] = vx_values
        data[f"{joint_name}_vy_mm_s"] = vy_values
        data[f"{joint_name}_vz_mm_s"] = vz_values
        data[f"{joint_name}_speed_mm_s"] = speed_values


def ensure_absolute_omega_fields(data):
    required_field = "J1_absolute_omega_norm_rad_s"
    if required_field in data:
        return

    fields = {}
    for joint_name in JOINT_NAMES:
        for component in ("x", "y", "z", "norm"):
            fields[f"{joint_name}_absolute_omega_{component}_rad_s"] = []

    row_count = len(data.get("time_s", []))
    for row_index in range(row_count):
        joint_angles = [data[f"q{index}_deg"][row_index] for index in range(1, NUM_JOINTS + 1)]
        joint_velocities_rad_s = [
            data[f"q{index}_deg_s"][row_index] * 3.141592653589793 / 180.0
            for index in range(1, NUM_JOINTS + 1)
        ]
        axes = calculate_fallback_joint_axes(joint_angles)
        omega = [0.0, 0.0, 0.0]
        for joint_name, joint_velocity_rad_s in zip(JOINT_NAMES, joint_velocities_rad_s):
            axis = axes[joint_name]
            omega[0] += axis[0] * joint_velocity_rad_s
            omega[1] += axis[1] * joint_velocity_rad_s
            omega[2] += axis[2] * joint_velocity_rad_s
            fields[f"{joint_name}_absolute_omega_x_rad_s"].append(omega[0])
            fields[f"{joint_name}_absolute_omega_y_rad_s"].append(omega[1])
            fields[f"{joint_name}_absolute_omega_z_rad_s"].append(omega[2])
            fields[f"{joint_name}_absolute_omega_norm_rad_s"].append(vector_norm(omega))

    data.update(fields)


def chrono_point_to_kinematics_components(x_value, y_value, z_value):
    x_chrono = float(x_value)
    y_chrono = float(y_value)
    z_chrono = float(z_value)
    return (
        CHRONO_DH_ORIGIN_Z_MM - z_chrono,
        CHRONO_DH_ORIGIN_X_MM - x_chrono,
        y_chrono - CHRONO_DH_ORIGIN_Y_MM + KINEMATICS_J1_Z_MM,
    )


def chrono_vector_to_kinematics_components(x_value, y_value, z_value):
    x_chrono = float(x_value)
    y_chrono = float(y_value)
    z_chrono = float(z_value)
    return (-z_chrono, -x_chrono, y_chrono)


def finite_float(value, field_name):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"{field_name} is not finite.")
    return parsed


def has_direct_fields(joint_rows, fieldnames):
    return bool(joint_rows) and all(
        row.get(fieldname) not in (None, "")
        for row in joint_rows
        for fieldname in fieldnames
    )


def optional_norm_value(row, fieldname, computed_value):
    raw_value = row.get(fieldname)
    if raw_value in (None, ""):
        return computed_value, 0.0
    norm_value = finite_float(raw_value, fieldname)
    return norm_value, abs(norm_value - computed_value)


def apply_direct_simulation_joint_center_fields(data, grouped):
    point_fields = ("joint_point_x_mm", "joint_point_y_mm", "joint_point_z_mm")
    velocity_fields = ("joint_velocity_x_mm_s", "joint_velocity_y_mm_s", "joint_velocity_z_mm_s")
    required_fields = point_fields + velocity_fields
    if not all(has_direct_fields(grouped[joint_name], required_fields) for joint_name in JOINT_NAMES):
        return False

    parsed_fields = {}
    max_speed_norm_error = 0.0
    for joint_name in JOINT_NAMES:
        x_values = []
        y_values = []
        z_values = []
        vx_values = []
        vy_values = []
        vz_values = []
        speed_values = []
        for row in grouped[joint_name]:
            x_value, y_value, z_value = chrono_point_to_kinematics_components(
                finite_float(row["joint_point_x_mm"], "joint_point_x_mm"),
                finite_float(row["joint_point_y_mm"], "joint_point_y_mm"),
                finite_float(row["joint_point_z_mm"], "joint_point_z_mm"),
            )
            vx_value, vy_value, vz_value = chrono_vector_to_kinematics_components(
                finite_float(row["joint_velocity_x_mm_s"], "joint_velocity_x_mm_s"),
                finite_float(row["joint_velocity_y_mm_s"], "joint_velocity_y_mm_s"),
                finite_float(row["joint_velocity_z_mm_s"], "joint_velocity_z_mm_s"),
            )
            speed_from_components = vector_norm((vx_value, vy_value, vz_value))
            speed_value, norm_error = optional_norm_value(
                row,
                "joint_velocity_norm_mm_s",
                speed_from_components,
            )
            max_speed_norm_error = max(max_speed_norm_error, norm_error)

            x_values.append(x_value)
            y_values.append(y_value)
            z_values.append(z_value)
            vx_values.append(vx_value)
            vy_values.append(vy_value)
            vz_values.append(vz_value)
            speed_values.append(speed_value)

        parsed_fields[f"{joint_name}_x_mm"] = x_values
        parsed_fields[f"{joint_name}_y_mm"] = y_values
        parsed_fields[f"{joint_name}_z_mm"] = z_values
        parsed_fields[f"{joint_name}_vx_mm_s"] = vx_values
        parsed_fields[f"{joint_name}_vy_mm_s"] = vy_values
        parsed_fields[f"{joint_name}_vz_mm_s"] = vz_values
        parsed_fields[f"{joint_name}_speed_mm_s"] = speed_values

    data.update(parsed_fields)
    data["_simulation_direct_velocity_norm_max_error_mm_s"] = max_speed_norm_error
    if max_speed_norm_error > SIMULATION_DIRECT_NORM_TOLERANCE:
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct velocity norm mismatch max {max_speed_norm_error:.6g} mm/s"
        )
    return True


def apply_direct_simulation_acceleration_fields(data, grouped):
    acceleration_fields = (
        "joint_acceleration_x_mm_s2",
        "joint_acceleration_y_mm_s2",
        "joint_acceleration_z_mm_s2",
    )
    if not all(has_direct_fields(grouped[joint_name], acceleration_fields) for joint_name in JOINT_NAMES):
        return False

    parsed_fields = {}
    max_acceleration_norm_error = 0.0
    for joint_name in JOINT_NAMES:
        ax_values = []
        ay_values = []
        az_values = []
        acceleration_values = []
        for row in grouped[joint_name]:
            ax_value, ay_value, az_value = chrono_vector_to_kinematics_components(
                finite_float(row["joint_acceleration_x_mm_s2"], "joint_acceleration_x_mm_s2"),
                finite_float(row["joint_acceleration_y_mm_s2"], "joint_acceleration_y_mm_s2"),
                finite_float(row["joint_acceleration_z_mm_s2"], "joint_acceleration_z_mm_s2"),
            )
            acceleration_from_components = vector_norm((ax_value, ay_value, az_value))
            acceleration_value, norm_error = optional_norm_value(
                row,
                "joint_acceleration_norm_mm_s2",
                acceleration_from_components,
            )
            max_acceleration_norm_error = max(max_acceleration_norm_error, norm_error)

            ax_values.append(ax_value)
            ay_values.append(ay_value)
            az_values.append(az_value)
            acceleration_values.append(acceleration_value)

        parsed_fields[f"{joint_name}_ax_mm_s2"] = ax_values
        parsed_fields[f"{joint_name}_ay_mm_s2"] = ay_values
        parsed_fields[f"{joint_name}_az_mm_s2"] = az_values
        parsed_fields[f"{joint_name}_acceleration_mm_s2"] = acceleration_values

    data.update(parsed_fields)
    data["_simulation_direct_acceleration_norm_max_error_mm_s2"] = max_acceleration_norm_error
    if max_acceleration_norm_error > SIMULATION_DIRECT_NORM_TOLERANCE:
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct acceleration norm mismatch max {max_acceleration_norm_error:.6g} mm/s^2"
        )
    return True


def direct_joint_center_acceleration_series(data):
    times = data.get("time_s") or []
    if not times:
        return None
    accelerations = []
    for joint_name in JOINT_NAMES:
        values = data.get(f"{joint_name}_acceleration_mm_s2")
        if not values or len(values) != len(times):
            return None
        accelerations.append(values)
    return times, accelerations


def read_simulation_kinematics_csv(path):
    import csv

    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{path} has no rows.")

    grouped = {joint_name: [] for joint_name in JOINT_NAMES}
    for row in rows:
        joint_name = row.get("joint")
        if joint_name in grouped:
            grouped[joint_name].append(row)

    data = {"time_s": []}
    for joint_name in JOINT_NAMES:
        if not grouped[joint_name]:
            raise ValueError(f"{path} is missing {joint_name} samples.")

    data["time_s"] = [float(row["time_s"]) for row in grouped["J1"]]
    for joint_index, joint_name in enumerate(JOINT_NAMES, start=1):
        joint_rows = grouped[joint_name]
        joint_sign = SIMULATION_JOINT_ANGLE_SIGNS.get(joint_index, 1.0)
        data[f"q{joint_index}_deg"] = [joint_sign * float(row["q_deg"]) for row in joint_rows]
        data[f"q{joint_index}_deg_s"] = [joint_sign * float(row["qd_deg_s"]) for row in joint_rows]

        if all(
            row.get(source) not in (None, "")
            for row in joint_rows
            for source in ("absolute_omega_x_rad_s", "absolute_omega_y_rad_s", "absolute_omega_z_rad_s")
        ):
            x_values = []
            y_values = []
            z_values = []
            for row in joint_rows:
                x_value, y_value, z_value = chrono_vector_to_kinematics_components(
                    row["absolute_omega_x_rad_s"],
                    row["absolute_omega_y_rad_s"],
                    row["absolute_omega_z_rad_s"],
                )
                x_values.append(x_value)
                y_values.append(y_value)
                z_values.append(z_value)
            data[f"{joint_name}_absolute_omega_x_rad_s"] = x_values
            data[f"{joint_name}_absolute_omega_y_rad_s"] = y_values
            data[f"{joint_name}_absolute_omega_z_rad_s"] = z_values
            data[f"{joint_name}_absolute_omega_norm_rad_s"] = [
                float(row["absolute_omega_norm_rad_s"]) for row in joint_rows
            ]
    try:
        used_direct_joint_centers = apply_direct_simulation_joint_center_fields(data, grouped)
    except Exception as exc:
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct joint point/velocity parse failed: {exc}"
        )
        used_direct_joint_centers = False

    if not used_direct_joint_centers:
        recalculate_joint_center_fields_from_angles(data)

    try:
        apply_direct_simulation_acceleration_fields(data, grouped)
    except Exception as exc:
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct joint acceleration parse failed: {exc}"
        )
    return data


def fit_rigid_registration(source_points, target_points):
    import math

    import numpy as np

    source = np.asarray(source_points, dtype=float)
    target = np.asarray(target_points, dtype=float)
    if source.shape != target.shape or source.ndim != 2 or source.shape[1] != 3:
        raise ValueError("registration point arrays must both be Nx3.")
    if source.shape[0] < 3:
        raise ValueError("registration requires at least three joint points.")

    source_centroid = source.mean(axis=0)
    target_centroid = target.mean(axis=0)
    source_centered = source - source_centroid
    target_centered = target - target_centroid
    covariance = source_centered.T @ target_centered
    u_matrix, _singular_values, vt_matrix = np.linalg.svd(covariance)
    rotation = vt_matrix.T @ u_matrix.T
    if np.linalg.det(rotation) < 0:
        vt_matrix[-1, :] *= -1
        rotation = vt_matrix.T @ u_matrix.T

    translation = target_centroid - rotation @ source_centroid
    aligned = (rotation @ source.T).T + translation
    residuals = aligned - target
    residual_norms = np.linalg.norm(residuals, axis=1)
    trace_value = float(np.trace(rotation))
    angle_rad = math.acos(max(-1.0, min(1.0, (trace_value - 1.0) * 0.5)))

    return {
        "applied": True,
        "rotation": rotation.tolist(),
        "translation_mm": translation.tolist(),
        "rms_residual_mm": float(np.sqrt(np.mean(residual_norms**2))),
        "max_residual_mm": float(np.max(residual_norms)),
        "rotation_angle_deg": math.degrees(angle_rad),
        "joint_residuals_mm": {
            joint_name: float(residual_norms[index])
            for index, joint_name in enumerate(JOINT_NAMES)
        },
    }


def simulation_registration_diagnostics(simulation, theoretical):
    try:
        source_points = []
        target_points = []
        for joint_name in JOINT_NAMES:
            source_points.append(
                [
                    simulation[f"{joint_name}_x_mm"][0],
                    simulation[f"{joint_name}_y_mm"][0],
                    simulation[f"{joint_name}_z_mm"][0],
                ]
            )
            target_points.append(
                [
                    theoretical[f"{joint_name}_x_mm"][0],
                    theoretical[f"{joint_name}_y_mm"][0],
                    theoretical[f"{joint_name}_z_mm"][0],
                ]
            )

        return fit_rigid_registration(source_points, target_points)
    except Exception as exc:
        return {
            "applied": False,
            "error": str(exc),
        }
