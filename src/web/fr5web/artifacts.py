"""The list of figures the page may show for a kinematics run, by unlock state."""


from .config import THEORY_CATEGORIES
from .runs import (
    discover_kinematics_output_dir,
    kinematics_file_url,
    linked_simulation,
    run_time_from_output_dir,
)
from .plots import generate_acceleration_comparison_plot, plot_j4_center_acceleration_compare
from .outputs import generate_simulation_comparison_artifacts, generate_student_observation_artifacts
from .theory_check import ensure_theory_state, reapply_passed_theory_check_markers


def artifact_category_for_path(rel_name):
    lowered = str(rel_name).lower()
    if "acceleration" in lowered:
        return "acceleration"
    if "position" in lowered or "joint_angle" in lowered:
        return "position"
    if "velocity" in lowered or "speed" in lowered or "omega" in lowered:
        return "velocity"
    return "position"


def list_kinematics_artifacts(job, force_theory_unlocked=None):
    simulation_run = linked_simulation(job)
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return []

    if force_theory_unlocked is None:
        unlocks, _, _ = ensure_theory_state(job)
        if not any(unlocks.values()):
            return list_kinematics_artifacts(job, force_theory_unlocked=False)
        if all(unlocks.values()):
            return list_kinematics_artifacts(job, force_theory_unlocked=True)

        observation_artifacts = list_kinematics_artifacts(job, force_theory_unlocked=False)
        comparison_artifacts = list_kinematics_artifacts(job, force_theory_unlocked=True)
        artifacts = [
            item for item in observation_artifacts
            if not unlocks.get(artifact_category_for_path(item.get("name", "")), False)
        ]
        artifacts.extend(
            item for item in comparison_artifacts
            if unlocks.get(artifact_category_for_path(item.get("name", "")), False)
        )
        category_order = {category: index for index, category in enumerate(THEORY_CATEGORIES)}
        artifacts.sort(
            key=lambda item: (
                category_order.get(artifact_category_for_path(item.get("name", "")), 99),
                item.get("order", 0),
            )
        )
        return artifacts

    theory_unlocked = bool(force_theory_unlocked)
    if not theory_unlocked:
        observation_dir = generate_student_observation_artifacts(job)
        observation_paths = [
            "student_observation/joint_angle_observation.png",
            "student_observation/joint_angle_velocity_observation.png",
            "student_observation/joint_center_position_components_observation/J1_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J2_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J3_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J4_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J5_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J6_position_components_observation.png",
            "student_observation/joint_center_position_axis_observation/J4_x_position_observation.png",
            "student_observation/joint_center_position_axis_observation/J4_z_position_observation.png",
            "student_observation/J4_joint_center_speed_observation.png",
            "student_observation/joint_center_speed_observation.png",
            "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png",
            "student_observation/joint_center_velocity_axis_observation/J4_vx_velocity_observation.png",
            "student_observation/joint_center_velocity_axis_observation/J4_vz_velocity_observation.png",
            "student_observation/J4_joint_center_acceleration_observation.png",
            "student_observation/joint_center_acceleration_observation.png",
            "student_observation/joint_center_acceleration_axis_observation/J4_ax_acceleration_observation.png",
            "student_observation/joint_center_acceleration_axis_observation/J4_az_acceleration_observation.png",
        ]
        if not observation_dir:
            return []
        observation_order = {name: index for index, name in enumerate(observation_paths)}
        default_only_observation_paths = {
            "student_observation/J4_joint_center_speed_observation.png",
            "student_observation/J4_joint_center_acceleration_observation.png",
        }
        has_actual_observation = (output_dir / "actual_joint_centers_and_velocities.csv").is_file()
        observation_labels = {
            "student_observation/joint_angle_observation.png": "观察图：虚拟仿真/实际关节角度",
            "student_observation/joint_angle_velocity_observation.png": "观察图：虚拟仿真/实际关节角速度",
            "student_observation/joint_center_position_components_observation/J1_position_components_observation.png": "观察图：J1 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J2_position_components_observation.png": "观察图：J2 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J3_position_components_observation.png": "观察图：J3 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J4_position_components_observation.png": "观察图：J4 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J5_position_components_observation.png": "观察图：J5 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J6_position_components_observation.png": "观察图：J6 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_axis_observation/J4_x_position_observation.png": "观察图：J4 X 位置分量",
            "student_observation/joint_center_position_axis_observation/J4_z_position_observation.png": "观察图：J4 Z 位置分量",
            "student_observation/J4_joint_center_speed_observation.png": "观察图：J4 虚拟仿真/实际关节中心总速度",
            "student_observation/joint_center_speed_observation.png": "观察图：虚拟仿真/实际关节中心总速度",
            "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png": "观察图：J1 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png": "观察图：J2 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png": "观察图：J3 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png": "观察图：J4 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png": "观察图：J5 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png": "观察图：J6 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_axis_observation/J4_vx_velocity_observation.png": "观察图：J4 X 速度分量",
            "student_observation/joint_center_velocity_axis_observation/J4_vz_velocity_observation.png": "观察图：J4 Z 速度分量",
            "student_observation/J4_joint_center_acceleration_observation.png": "观察图：J4 虚拟仿真/实际关节中心加速度",
            "student_observation/joint_center_acceleration_observation.png": "观察图：虚拟仿真/实际关节中心加速度",
            "student_observation/joint_center_acceleration_axis_observation/J4_ax_acceleration_observation.png": "观察图：J4 X 虚拟仿真/实际加速度分量",
            "student_observation/joint_center_acceleration_axis_observation/J4_az_acceleration_observation.png": "观察图：J4 Z 虚拟仿真/实际加速度分量",
        }
        if not has_actual_observation:
            observation_labels.update(
                {
                    "student_observation/joint_angle_observation.png": "观察图：虚拟仿真关节角度",
                    "student_observation/joint_angle_velocity_observation.png": "观察图：虚拟仿真关节角速度",
                    "student_observation/joint_center_position_components_observation/J1_position_components_observation.png": "观察图：J1 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J2_position_components_observation.png": "观察图：J2 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J3_position_components_observation.png": "观察图：J3 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J4_position_components_observation.png": "观察图：J4 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J5_position_components_observation.png": "观察图：J5 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J6_position_components_observation.png": "观察图：J6 虚拟仿真位置分量",
                    "student_observation/joint_center_position_axis_observation/J4_x_position_observation.png": "观察图：J4 X 位置分量",
                    "student_observation/joint_center_position_axis_observation/J4_z_position_observation.png": "观察图：J4 Z 位置分量",
                    "student_observation/J4_joint_center_speed_observation.png": "观察图：J4 虚拟仿真关节中心总速度",
                    "student_observation/joint_center_speed_observation.png": "观察图：虚拟仿真关节中心总速度",
                    "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png": "观察图：J1 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png": "观察图：J2 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png": "观察图：J3 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png": "观察图：J4 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png": "观察图：J5 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png": "观察图：J6 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_axis_observation/J4_vx_velocity_observation.png": "观察图：J4 X 速度分量",
                    "student_observation/joint_center_velocity_axis_observation/J4_vz_velocity_observation.png": "观察图：J4 Z 速度分量",
                    "student_observation/J4_joint_center_acceleration_observation.png": "观察图：J4 虚拟仿真关节中心加速度",
                    "student_observation/joint_center_acceleration_observation.png": "观察图：虚拟仿真关节中心加速度",
                    "student_observation/joint_center_acceleration_axis_observation/J4_ax_acceleration_observation.png": "观察图：J4 X 加速度分量",
                    "student_observation/joint_center_acceleration_axis_observation/J4_az_acceleration_observation.png": "观察图：J4 Z 加速度分量",
                }
            )
        run_time = run_time_from_output_dir(output_dir)
        artifacts = []
        for path in sorted(output_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() != ".png":
                continue
            rel_path = path.relative_to(output_dir)
            rel_name = rel_path.as_posix()
            if rel_name not in observation_order:
                continue
            artifacts.append(
                {
                    "name": rel_name,
                    "label": observation_labels.get(rel_name, rel_name),
                    "runTime": run_time,
                    "url": kinematics_file_url(job["id"], rel_path, path),
                    "type": "png",
                    "category": artifact_category_for_path(rel_name),
                    "order": observation_order[rel_name],
                    "requiresTheoryUnlock": False,
                    "defaultOnly": rel_name in default_only_observation_paths,
                }
            )
        artifacts.sort(key=lambda item: item["order"])
        return artifacts

    generate_simulation_comparison_artifacts(job)
    acceleration_comparison_path = "theoretical_virtual_joint_acceleration_compare.png"
    j4_acceleration_comparison_path = "J4_theoretical_virtual_joint_acceleration_compare.png"
    acceleration_comparison_available = (
        bool(simulation_run)
        and simulation_run["process"].poll() is not None
        and generate_acceleration_comparison_plot(
            output_dir,
            simulation_run["frame_dir"],
        )
    )
    j4_acceleration_comparison_available = False
    if acceleration_comparison_available:
        j4_acceleration_output = output_dir / j4_acceleration_comparison_path
        acceleration_simulation_source = simulation_run["frame_dir"] / "kinematics.csv"
        if not acceleration_simulation_source.is_file():
            acceleration_simulation_source = simulation_run["frame_dir"] / "joint_acceleration.csv"
        try:
            if (
                not j4_acceleration_output.is_file()
                or j4_acceleration_output.stat().st_mtime_ns
                < max(
                    (output_dir / "theoretical_joint_centers.csv").stat().st_mtime_ns,
                    acceleration_simulation_source.stat().st_mtime_ns,
                )
            ):
                plot_j4_center_acceleration_compare(
                    j4_acceleration_output,
                    output_dir,
                    simulation_run["frame_dir"],
                )
            j4_acceleration_comparison_available = j4_acceleration_output.is_file()
        except Exception as exc:
            print(f"J4 acceleration comparison plot generation failed: {exc}")
    simulation_comparison_paths = [
        "simulation_comparison/joint_angle_compare.png",
        "simulation_comparison/joint_angle_velocity_compare.png",
        "simulation_comparison/link_absolute_angular_velocity_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J1_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J2_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J3_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J5_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J6_position_components_compare.png",
        "simulation_comparison/joint_center_position_axis_compare/J4_x_position_compare.png",
        "simulation_comparison/joint_center_position_axis_compare/J4_z_position_compare.png",
        "simulation_comparison/J4_joint_center_speed_compare.png",
        "simulation_comparison/joint_center_speed_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vx_velocity_compare.png",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vz_velocity_compare.png",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_ax_acceleration_compare.png",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_az_acceleration_compare.png",
    ]
    comparison_paths = [
        "comparison/joint_angle_compare.png",
        "comparison/joint_angle_velocity_compare.png",
        "comparison/joint_center_speed_compare.png",
        "comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png",
    ]
    theoretical_paths = [
        "theoretical_joint_center_speeds.png",
        "theoretical_joint_center_velocity_components/J1_velocity_components.png",
        "theoretical_joint_center_velocity_components/J2_velocity_components.png",
        "theoretical_joint_center_velocity_components/J3_velocity_components.png",
        "theoretical_joint_center_velocity_components/J4_velocity_components.png",
        "theoretical_joint_center_velocity_components/J5_velocity_components.png",
        "theoretical_joint_center_velocity_components/J6_velocity_components.png",
    ]
    simulation_comparison_available = any(
        (output_dir / rel_path).is_file() for rel_path in simulation_comparison_paths
    )
    comparison_available = any((output_dir / rel_path).is_file() for rel_path in comparison_paths)
    if simulation_comparison_available:
        preferred_paths = simulation_comparison_paths
    elif comparison_available:
        preferred_paths = comparison_paths
    else:
        preferred_paths = theoretical_paths
    if acceleration_comparison_available and acceleration_comparison_path not in preferred_paths:
        preferred_paths = [*preferred_paths, acceleration_comparison_path]
    if j4_acceleration_comparison_available and j4_acceleration_comparison_path not in preferred_paths:
        preferred_paths = [*preferred_paths, j4_acceleration_comparison_path]
    reapply_passed_theory_check_markers(job)
    preferred_order = {name: index for index, name in enumerate(preferred_paths)}
    default_only_paths = {
        "simulation_comparison/J4_joint_center_speed_compare.png",
        j4_acceleration_comparison_path,
    }
    has_actual_comparison = (output_dir / "actual_joint_centers_and_velocities.csv").is_file()
    labels = {
        "simulation_comparison/joint_angle_compare.png": "理论/虚拟仿真/实际关节角度对比",
        "simulation_comparison/joint_angle_velocity_compare.png": "理论/虚拟仿真/实际关节角速度对比",
        "simulation_comparison/link_absolute_angular_velocity_compare.png": "理论/虚拟仿真/实际力臂绝对角速度对比",
        "simulation_comparison/joint_center_position_components_compare/J1_position_components_compare.png": "J1 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J2_position_components_compare.png": "J2 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J3_position_components_compare.png": "J3 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png": "J4 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J5_position_components_compare.png": "J5 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J6_position_components_compare.png": "J6 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_axis_compare/J4_x_position_compare.png": "J4 X 位置分量对比",
        "simulation_comparison/joint_center_position_axis_compare/J4_z_position_compare.png": "J4 Z 位置分量对比",
        "simulation_comparison/J4_joint_center_speed_compare.png": "J4 理论/虚拟仿真/实际关节中心总速度对比",
        "simulation_comparison/joint_center_speed_compare.png": "理论/虚拟仿真/实际关节中心总速度对比",
        "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vx_velocity_compare.png": "J4 X 速度分量对比",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vz_velocity_compare.png": "J4 Z 速度分量对比",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_ax_acceleration_compare.png": "J4 X 加速度分量对比",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_az_acceleration_compare.png": "J4 Z 加速度分量对比",
        "comparison/joint_angle_compare.png": "关节角度对比",
        "comparison/joint_angle_velocity_compare.png": "关节角速度对比",
        "comparison/joint_center_speed_compare.png": "关节中心总速度对比",
        "comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 速度分量对比",
        "theoretical_joint_center_speeds.png": "理论关节中心总速度",
        "theoretical_joint_center_velocity_components/J1_velocity_components.png": "J1 理论速度分量",
        "theoretical_joint_center_velocity_components/J2_velocity_components.png": "J2 理论速度分量",
        "theoretical_joint_center_velocity_components/J3_velocity_components.png": "J3 理论速度分量",
        "theoretical_joint_center_velocity_components/J4_velocity_components.png": "J4 理论速度分量",
        "theoretical_joint_center_velocity_components/J5_velocity_components.png": "J5 理论速度分量",
        "theoretical_joint_center_velocity_components/J6_velocity_components.png": "J6 理论速度分量",
        "theoretical_virtual_joint_acceleration_compare.png": "理论/虚拟仿真关节加速度对比",
        "J4_theoretical_virtual_joint_acceleration_compare.png": "J4 理论/虚拟仿真关节中心加速度对比",
    }
    if simulation_comparison_available and not has_actual_comparison:
        labels.update(
            {
                "simulation_comparison/joint_angle_compare.png": "理论/虚拟仿真关节角度对比",
                "simulation_comparison/joint_angle_velocity_compare.png": "理论/虚拟仿真关节角速度对比",
                "simulation_comparison/link_absolute_angular_velocity_compare.png": "理论/虚拟仿真力臂绝对角速度对比",
                "simulation_comparison/joint_center_position_components_compare/J1_position_components_compare.png": "J1 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J2_position_components_compare.png": "J2 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J3_position_components_compare.png": "J3 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png": "J4 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J5_position_components_compare.png": "J5 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J6_position_components_compare.png": "J6 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_axis_compare/J4_x_position_compare.png": "J4 X 位置分量对比",
                "simulation_comparison/joint_center_position_axis_compare/J4_z_position_compare.png": "J4 Z 位置分量对比",
                "simulation_comparison/J4_joint_center_speed_compare.png": "J4 理论/虚拟仿真关节中心总速度对比",
                "simulation_comparison/joint_center_speed_compare.png": "理论/虚拟仿真关节中心总速度对比",
                "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_axis_compare/J4_vx_velocity_compare.png": "J4 X 速度分量对比",
                "simulation_comparison/joint_center_velocity_axis_compare/J4_vz_velocity_compare.png": "J4 Z 速度分量对比",
                "simulation_comparison/joint_center_acceleration_axis_compare/J4_ax_acceleration_compare.png": "J4 X 加速度分量对比",
                "simulation_comparison/joint_center_acceleration_axis_compare/J4_az_acceleration_compare.png": "J4 Z 加速度分量对比",
            }
        )
    run_time = run_time_from_output_dir(output_dir)

    artifacts = []
    for path in sorted(output_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() != ".png":
            continue
        rel_path = path.relative_to(output_dir)
        rel_name = rel_path.as_posix()
        if rel_name not in preferred_order:
            continue
        artifacts.append(
            {
                "name": rel_name,
                "label": labels.get(rel_name, rel_name),
                "runTime": run_time,
                "url": kinematics_file_url(job["id"], rel_path, path),
                "type": "png",
                "category": artifact_category_for_path(rel_name),
                "order": preferred_order[rel_name],
                "defaultOnly": rel_name in default_only_paths,
                }
            )
    artifacts.sort(key=lambda item: item["order"])
    return artifacts
