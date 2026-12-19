"""The figure sets the page shows for a kinematics run: observation figures and theory comparisons."""

from pathlib import Path

from .config import (
    DEFAULT_SMOOTH_WINDOW,
    JOINT_NAMES,
    SIMULATION_COMPARISON_VERSION,
    SIMULATION_COORDINATE_NOTE,
    STUDENT_OBSERVATION_VERSION,
)
from .runs import discover_kinematics_output_dir, linked_simulation, simulation_state
from .series import (
    ensure_absolute_omega_fields,
    ensure_joint_angle_velocity_fields,
    read_simulation_kinematics_csv,
    read_wide_kinematics_csv,
    simulation_registration_diagnostics,
)
from .plots import (
    plot_j4_acceleration_axis_compare,
    plot_j4_center_speed_compare,
    plot_observation_acceleration_grid,
    plot_observation_acceleration_single_axis,
    plot_observation_center_component_comparison,
    plot_observation_center_position_comparison,
    plot_observation_center_speed_grid,
    plot_observation_j4_center_acceleration,
    plot_observation_j4_center_speed,
    plot_observation_joint_grid,
    plot_observation_single_axis,
    plot_three_way_absolute_omega_grid,
    plot_three_way_center_component_comparison,
    plot_three_way_center_position_comparison,
    plot_three_way_center_speed_grid,
    plot_three_way_joint_grid,
    plot_three_way_single_axis,
)


def simulation_source_line(simulation_csv):
    state = simulation_state(Path(simulation_csv).parent)
    return f"虚拟仿真来源: {state.get('kinematics_source', '未知')}（引擎 {state.get('engine', '未知')}）"


def write_student_observation_metadata(output_dir, actual_csv, simulation_csv, smooth_window):
    has_actual = bool(actual_csv and actual_csv.is_file())
    lines = [
        "学生理论计算验证前观察图",
        "",
        f"版本: {STUDENT_OBSERVATION_VERSION}",
        f"虚拟仿真 CSV: {simulation_csv}",
        f"实际 CSV: {actual_csv}" if has_actual else "实际 CSV: 未生成，当前只显示虚拟仿真观察图。",
        "说明：本目录图像不包含理论曲线，用于学生完成理论计算前观察实验现象。",
        "说明：理论曲线和理论/仿真/实际完整对比图需要通过理论计算验证后在页面解锁。",
        "说明：观察图包含关节中心位置、速度、加速度分量；实际实验完成后，未解锁理论前的观察图也会显示实际曲线。",
        simulation_source_line(simulation_csv),
        "说明：虚拟仿真关节角和关节中心位置/速度/加速度读取仿真输出的 kinematics.csv，缺少直接字段时回退到已确认中心点模型重算或差分。",
        f"说明：{SIMULATION_COORDINATE_NOTE}",
    ]
    if has_actual:
        lines.append(f"说明：图中实际曲线包含原始线和移动平均平滑线，平滑窗口为 {smooth_window}。")
    (output_dir / "metadata.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate_student_observation_artifacts(job):
    simulation_run = linked_simulation(job)
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir or not simulation_run:
        return None

    if simulation_run["process"].poll() is None:
        return None

    simulation_csv = simulation_run["frame_dir"] / "kinematics.csv"
    simulation_acceleration_csv = simulation_run["frame_dir"] / "joint_acceleration.csv"
    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    has_actual = actual_csv.is_file()
    has_acceleration = simulation_csv.is_file()
    if not simulation_csv.is_file():
        return None

    observation_dir = output_dir / "student_observation"
    metadata_path = observation_dir / "metadata.txt"
    inputs = [simulation_csv]
    if simulation_acceleration_csv.is_file():
        inputs.append(simulation_acceleration_csv)
    if has_actual:
        inputs.append(actual_csv)
    outputs = [
        observation_dir / "joint_angle_observation.png",
        observation_dir / "joint_angle_velocity_observation.png",
        observation_dir / "J4_joint_center_speed_observation.png",
        observation_dir / "joint_center_speed_observation.png",
        metadata_path,
    ]
    outputs.extend(
        observation_dir
        / "joint_center_velocity_components_observation"
        / f"{joint_name}_velocity_components_observation.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        observation_dir
        / "joint_center_position_components_observation"
        / f"{joint_name}_position_components_observation.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        [
            observation_dir / "joint_center_position_axis_observation" / "J4_x_position_observation.png",
            observation_dir / "joint_center_position_axis_observation" / "J4_z_position_observation.png",
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vx_velocity_observation.png",
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vz_velocity_observation.png",
        ]
    )
    if has_acceleration:
        outputs.extend(
            [
                observation_dir / "J4_joint_center_acceleration_observation.png",
                observation_dir / "joint_center_acceleration_observation.png",
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_ax_acceleration_observation.png",
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_az_acceleration_observation.png",
            ]
        )
    if all(path.is_file() for path in outputs):
        newest_output = min(path.stat().st_mtime_ns for path in outputs)
        newest_input = max(path.stat().st_mtime_ns for path in inputs)
        metadata_text = metadata_path.read_text(encoding="utf-8", errors="replace") if metadata_path.is_file() else ""
        if newest_output >= newest_input and STUDENT_OBSERVATION_VERSION in metadata_text:
            return observation_dir

    try:
        observation_dir.mkdir(parents=True, exist_ok=True)
        actual = read_wide_kinematics_csv(actual_csv, normalize_time=True) if has_actual else None
        simulation = read_simulation_kinematics_csv(simulation_csv)
        if actual:
            ensure_joint_angle_velocity_fields(actual)
        ensure_joint_angle_velocity_fields(simulation)
        smooth_window = int(job.get("smooth_window", DEFAULT_SMOOTH_WINDOW))

        plot_observation_joint_grid(
            observation_dir / "joint_angle_observation.png",
            actual,
            simulation,
            "q{joint_index}_deg",
            "Observation: Virtual Simulation vs Actual Joint Angles" if actual else "Observation: Virtual Simulation Joint Angles",
            "(deg)",
            smooth_window,
        )
        plot_observation_joint_grid(
            observation_dir / "joint_angle_velocity_observation.png",
            actual,
            simulation,
            "q{joint_index}_deg_s",
            "Observation: Virtual Simulation vs Actual Joint Angular Velocities" if actual else "Observation: Virtual Simulation Joint Angular Velocities",
            "(deg/s)",
            smooth_window,
        )
        plot_observation_center_speed_grid(
            observation_dir / "joint_center_speed_observation.png",
            actual,
            simulation,
            smooth_window,
        )
        plot_observation_j4_center_speed(
            observation_dir / "J4_joint_center_speed_observation.png",
            actual,
            simulation,
            smooth_window,
        )
        plot_observation_center_component_comparison(
            observation_dir / "joint_center_velocity_components_observation",
            actual,
            simulation,
            smooth_window,
        )
        plot_observation_center_position_comparison(
            observation_dir / "joint_center_position_components_observation",
            actual,
            simulation,
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_position_axis_observation" / "J4_x_position_observation.png",
            actual,
            simulation,
            "J4_x_mm",
            "J4 Observation: X Position Component",
            "J4 x (mm)",
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_position_axis_observation" / "J4_z_position_observation.png",
            actual,
            simulation,
            "J4_z_mm",
            "J4 Observation: Z Position Component",
            "J4 z (mm)",
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vx_velocity_observation.png",
            actual,
            simulation,
            "J4_vx_mm_s",
            "J4 Observation: X Velocity Component",
            "J4 vx (mm/s)",
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vz_velocity_observation.png",
            actual,
            simulation,
            "J4_vz_mm_s",
            "J4 Observation: Z Velocity Component",
            "J4 vz (mm/s)",
            smooth_window,
        )
        if has_acceleration:
            plot_observation_acceleration_grid(
                observation_dir / "joint_center_acceleration_observation.png",
                actual,
                simulation_run["frame_dir"],
                smooth_window,
            )
            plot_observation_j4_center_acceleration(
                observation_dir / "J4_joint_center_acceleration_observation.png",
                actual,
                simulation_run["frame_dir"],
                smooth_window,
            )
            plot_observation_acceleration_single_axis(
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_ax_acceleration_observation.png",
                actual,
                simulation_run["frame_dir"],
                "J4_ax_mm_s2",
                "J4 Observation: X Acceleration Component",
                "J4 ax (mm/s^2)",
                smooth_window,
            )
            plot_observation_acceleration_single_axis(
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_az_acceleration_observation.png",
                actual,
                simulation_run["frame_dir"],
                "J4_az_mm_s2",
                "J4 Observation: Z Acceleration Component",
                "J4 az (mm/s^2)",
                smooth_window,
            )
        write_student_observation_metadata(observation_dir, actual_csv, simulation_csv, smooth_window)
        return observation_dir
    except Exception as exc:
        job["student_observation_error"] = str(exc)
        print(f"student observation generation failed: {exc}")
        return None


def write_simulation_comparison_metadata(
    output_dir,
    theoretical_csv,
    actual_csv,
    simulation_csv,
    smooth_window,
    simulation_registration=None,
):
    has_actual = bool(actual_csv and actual_csv.is_file())
    lines = [
        "理论-虚拟仿真-实际运动学对比结果" if has_actual else "理论-虚拟仿真运动学对比结果",
        "",
        f"版本: {SIMULATION_COMPARISON_VERSION}",
        f"理论 CSV: {theoretical_csv}",
        f"虚拟仿真 CSV: {simulation_csv}",
        f"实际 CSV: {actual_csv}" if has_actual else "实际 CSV: 未生成，当前为 theory-only 两曲线对比。",
        "说明：实际数据时间轴已平移，使第一帧为 0 秒。" if has_actual else "说明：当前没有实际数据曲线。",
        simulation_source_line(simulation_csv),
        "说明：虚拟仿真关节角和关节中心位置/速度/加速度读取仿真输出的 kinematics.csv，缺少直接字段时回退到已确认中心点模型重算或差分。",
        f"说明：{SIMULATION_COORDINATE_NOTE}",
        "说明：Chrono J3 关节角/角速度符号与理论侧相反，后处理已对 J3 取反后再绘图。",
    ]

    if simulation_registration and simulation_registration.get("applied"):
        residuals = simulation_registration.get("joint_residuals_mm") or {}
        residual_text = ", ".join(
            f"{joint_name}={residuals[joint_name]:.3f}"
            for joint_name in JOINT_NAMES
            if joint_name in residuals
        )
        translation = simulation_registration.get("translation_mm") or []
        translation_text = ", ".join(f"{value:.3f}" for value in translation)
        lines.extend(
            [
                "说明：下面的刚体拟合只用于诊断坐标变换后剩余几何差异，不再二次修改仿真曲线。",
                f"诊断刚体拟合旋转角 deg: {simulation_registration.get('rotation_angle_deg', 0.0):.6f}",
                f"诊断刚体拟合平移 mm: [{translation_text}]",
                f"坐标变换后首帧 RMS 残差 mm: {simulation_registration.get('rms_residual_mm', 0.0):.6f}",
                f"坐标变换后首帧最大残差 mm: {simulation_registration.get('max_residual_mm', 0.0):.6f}",
                f"坐标变换后首帧各关节残差 mm: {residual_text}",
            ]
        )
    elif simulation_registration:
        lines.append(f"警告：虚拟仿真坐标注册失败: {simulation_registration.get('error')}")

    lines.extend(
        [
            "说明：理论/实际连杆绝对角速度使用已确认关节中心模型的关节轴，虚拟仿真连杆绝对角速度直接读取 kinematics.csv 后做坐标变换。"
            if has_actual
            else "说明：理论连杆绝对角速度使用已确认关节中心模型的关节轴，虚拟仿真连杆绝对角速度直接读取 kinematics.csv 后做坐标变换。",
            f"说明：图中实际曲线包含原始线和移动平均平滑线，平滑窗口为 {smooth_window}。" if has_actual else "说明：连接真实机械臂完成 full 实验后会升级为三方对比。",
        ]
    )
    (output_dir / "metadata.txt").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )


def generate_simulation_comparison_artifacts(job):
    simulation_run = linked_simulation(job)
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir or not simulation_run:
        return None

    if simulation_run["process"].poll() is None:
        return None

    simulation_csv = simulation_run["frame_dir"] / "kinematics.csv"
    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    has_actual = actual_csv.is_file()
    if not simulation_csv.is_file() or not theoretical_csv.is_file():
        return None

    comparison_dir = output_dir / "simulation_comparison"
    metadata_path = comparison_dir / "metadata.txt"
    inputs = [simulation_csv, theoretical_csv]
    if has_actual:
        inputs.append(actual_csv)
    outputs = [
        comparison_dir / "joint_angle_compare.png",
        comparison_dir / "joint_angle_velocity_compare.png",
        comparison_dir / "link_absolute_angular_velocity_compare.png",
        comparison_dir / "J4_joint_center_speed_compare.png",
        comparison_dir / "joint_center_speed_compare.png",
        metadata_path,
    ]
    outputs.extend(
        comparison_dir
        / "joint_center_velocity_components_compare"
        / f"{joint_name}_velocity_components_compare.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        comparison_dir
        / "joint_center_position_components_compare"
        / f"{joint_name}_position_components_compare.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        [
            comparison_dir / "joint_center_position_axis_compare" / "J4_x_position_compare.png",
            comparison_dir / "joint_center_position_axis_compare" / "J4_z_position_compare.png",
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vx_velocity_compare.png",
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vz_velocity_compare.png",
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_ax_acceleration_compare.png",
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_az_acceleration_compare.png",
        ]
    )
    if all(path.is_file() for path in outputs):
        newest_output = min(path.stat().st_mtime_ns for path in outputs)
        newest_input = max(path.stat().st_mtime_ns for path in inputs)
        metadata_text = metadata_path.read_text(encoding="utf-8", errors="replace") if metadata_path.is_file() else ""
        if newest_output >= newest_input and SIMULATION_COMPARISON_VERSION in metadata_text:
            return comparison_dir

    try:
        comparison_dir.mkdir(parents=True, exist_ok=True)
        theoretical = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
        actual = read_wide_kinematics_csv(actual_csv, normalize_time=True) if has_actual else None
        simulation = read_simulation_kinematics_csv(simulation_csv)
        ensure_joint_angle_velocity_fields(theoretical)
        if actual:
            ensure_joint_angle_velocity_fields(actual)
        ensure_joint_angle_velocity_fields(simulation)
        ensure_absolute_omega_fields(theoretical)
        if actual:
            ensure_absolute_omega_fields(actual)
        ensure_absolute_omega_fields(simulation)
        simulation_registration = simulation_registration_diagnostics(
            simulation,
            theoretical,
        )
        smooth_window = int(job.get("smooth_window", DEFAULT_SMOOTH_WINDOW))

        plot_three_way_joint_grid(
            comparison_dir / "joint_angle_compare.png",
            theoretical,
            actual,
            simulation,
            "q{joint_index}_deg",
            "Theory vs Virtual Simulation vs Actual Joint Angles" if actual else "Theory vs Virtual Simulation Joint Angles",
            "(deg)",
            smooth_window,
        )
        plot_three_way_joint_grid(
            comparison_dir / "joint_angle_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            "q{joint_index}_deg_s",
            "Theory vs Virtual Simulation vs Actual Joint Angular Velocities" if actual else "Theory vs Virtual Simulation Joint Angular Velocities",
            "(deg/s)",
            smooth_window,
        )
        plot_three_way_center_speed_grid(
            comparison_dir / "joint_center_speed_compare.png",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_j4_center_speed_compare(
            comparison_dir / "J4_joint_center_speed_compare.png",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_three_way_absolute_omega_grid(
            comparison_dir / "link_absolute_angular_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_three_way_center_component_comparison(
            comparison_dir / "joint_center_velocity_components_compare",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_three_way_center_position_comparison(
            comparison_dir / "joint_center_position_components_compare",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_position_axis_compare" / "J4_x_position_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_x_mm",
            "J4 Theory vs Virtual Simulation vs Actual X Position Component" if actual else "J4 Theory vs Virtual Simulation X Position Component",
            "J4 x (mm)",
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_position_axis_compare" / "J4_z_position_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_z_mm",
            "J4 Theory vs Virtual Simulation vs Actual Z Position Component" if actual else "J4 Theory vs Virtual Simulation Z Position Component",
            "J4 z (mm)",
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vx_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_vx_mm_s",
            "J4 Theory vs Virtual Simulation vs Actual X Velocity Component" if actual else "J4 Theory vs Virtual Simulation X Velocity Component",
            "J4 vx (mm/s)",
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vz_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_vz_mm_s",
            "J4 Theory vs Virtual Simulation vs Actual Z Velocity Component" if actual else "J4 Theory vs Virtual Simulation Z Velocity Component",
            "J4 vz (mm/s)",
            smooth_window,
        )
        plot_j4_acceleration_axis_compare(
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_ax_acceleration_compare.png",
            output_dir,
            simulation_run["frame_dir"],
            "J4_ax_mm_s2",
            "J4 Theory vs Virtual Simulation X Acceleration Component",
            "J4 ax (mm/s^2)",
        )
        plot_j4_acceleration_axis_compare(
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_az_acceleration_compare.png",
            output_dir,
            simulation_run["frame_dir"],
            "J4_az_mm_s2",
            "J4 Theory vs Virtual Simulation Z Acceleration Component",
            "J4 az (mm/s^2)",
        )
        write_simulation_comparison_metadata(
            comparison_dir,
            theoretical_csv,
            actual_csv,
            simulation_csv,
            smooth_window,
            simulation_registration,
        )
        return comparison_dir
    except Exception as exc:
        job["simulation_comparison_error"] = str(exc)
        print(f"simulation comparison generation failed: {exc}")
        return None
