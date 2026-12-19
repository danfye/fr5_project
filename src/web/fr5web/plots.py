"""The comparison and observation figures (matplotlib)."""


from .config import (
    ACTUAL_RAW_STYLE,
    ACTUAL_SMOOTH_STYLE,
    JOINT_NAMES,
    NUM_JOINTS,
    SIMULATION_STYLE,
    THEORY_STYLE,
)
from .series import (
    simulation_acceleration_component_series,
    simulation_acceleration_series,
    smooth_series,
    theoretical_acceleration_component_series,
    theoretical_acceleration_series,
    wide_joint_center_acceleration_component_series,
    wide_joint_center_acceleration_series,
)


def generate_acceleration_comparison_plot(output_dir, frame_dir):
    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    simulation_csv = frame_dir / "kinematics.csv"
    if not simulation_csv.exists():
        simulation_csv = frame_dir / "joint_acceleration.csv"
    plot_path = output_dir / "theoretical_virtual_joint_acceleration_compare.png"
    if not theoretical_csv.exists() or not simulation_csv.exists():
        return False
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        theoretical_times, theoretical_accelerations = theoretical_acceleration_series(output_dir)
        simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)

        fig, axes = plt.subplots(2, 3, figsize=(13.5, 7.2), dpi=140, sharex=True)
        axes_list = axes.flatten()
        for index, axis in enumerate(axes_list):
            joint_name = JOINT_NAMES[index]
            axis.plot(
                theoretical_times,
                theoretical_accelerations[index],
                label="theory finite difference",
                **THEORY_STYLE,
            )
            axis.plot(
                simulation_times,
                simulation_accelerations[index],
                label="virtual simulation",
                **SIMULATION_STYLE,
            )
            axis.axhline(0.0, color="#444", linewidth=0.7, alpha=0.35)
            axis.set_title(joint_name, fontsize=11)
            axis.grid(True, alpha=0.25)
            if index % 3 == 0:
                axis.set_ylabel("mm/s^2")
            if index >= 3:
                axis.set_xlabel("Time (s)")
        handles, labels = axes_list[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False)
        fig.suptitle("FR5 theoretical vs virtual simulation joint-center acceleration", fontsize=14, y=0.98)
        fig.tight_layout(rect=(0, 0, 1, 0.93))

        tmp_path = output_dir / "theoretical_virtual_joint_acceleration_compare.tmp.png"
        fig.savefig(tmp_path)
        plt.close(fig)
        tmp_path.replace(plot_path)
        return True
    except Exception as exc:
        print(f"acceleration comparison plot generation failed: {exc}")
        return False


def plot_three_way_joint_grid(
    output_path,
    theoretical,
    actual,
    simulation,
    field_template,
    title,
    ylabel_suffix,
    smooth_window,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, axis in enumerate(axes_list, start=1):
        fieldname = field_template.format(joint_index=joint_index)
        axis.plot(
            theoretical["time_s"],
            theoretical[fieldname],
            label="theory",
            **THEORY_STYLE,
        )
        axis.plot(
            simulation["time_s"],
            simulation[fieldname],
            label="virtual simulation",
            **SIMULATION_STYLE,
        )
        if actual:
            axis.plot(
                actual["time_s"],
                actual[fieldname],
                label="actual raw",
                **ACTUAL_RAW_STYLE,
            )
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                label="actual smooth",
                **ACTUAL_SMOOTH_STYLE,
            )
        axis.set_ylabel(f"J{joint_index} {ylabel_suffix}")
        axis.grid(True, alpha=0.35)
        if joint_index == 1:
            axis.legend(ncol=4 if actual else 2, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_center_speed_grid(output_path, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        fieldname = f"{joint_name}_speed_mm_s"
        axis = axes_list[joint_index]
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
        axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
        axis.set_ylabel(f"{joint_name} mm/s")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=4 if actual else 2, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = "Theory vs Virtual Simulation vs Actual Joint Center Speeds" if actual else "Theory vs Virtual Simulation Joint Center Speeds"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_j4_center_speed_compare(output_path, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_name = "J4"
    fieldname = f"{joint_name}_speed_mm_s"
    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    axis.set_title("J4 Joint Center Speed")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 speed (mm/s)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=4 if actual else 2, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_absolute_omega_grid(output_path, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        fieldname = f"{joint_name}_absolute_omega_norm_rad_s"
        axis = axes_list[joint_index]
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
        axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
        axis.set_ylabel(f"Link {joint_name} rad/s")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=4 if actual else 2, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = "Theory vs Virtual Simulation vs Actual Link Absolute Angular Speeds" if actual else "Theory vs Virtual Simulation Link Absolute Angular Speeds"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_center_component_comparison(output_dir, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = ["vx", "vy", "vz"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm_s"
            axis.plot(
                theoretical["time_s"],
                theoretical[fieldname],
                label=f"theory {component}",
                **THEORY_STYLE,
            )
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
                )
            axis.set_ylabel(f"{component} mm/s")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Theory vs Virtual Simulation vs Actual Velocity Components"
            if actual
            else f"{joint_name} Theory vs Virtual Simulation Velocity Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_velocity_components_compare.png", dpi=150)
        plt.close(fig)


def plot_three_way_center_position_comparison(output_dir, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = ["x", "y", "z"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm"
            axis.plot(
                theoretical["time_s"],
                theoretical[fieldname],
                label=f"theory {component}",
                **THEORY_STYLE,
            )
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
                )
            axis.set_ylabel(f"{component} mm")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Theory vs Virtual Simulation vs Actual Position Components"
            if actual
            else f"{joint_name} Theory vs Virtual Simulation Position Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_position_components_compare.png", dpi=150)
        plt.close(fig)


def plot_observation_joint_grid(output_path, actual, simulation, field_template, title, ylabel_suffix, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, axis in enumerate(axes_list, start=1):
        fieldname = field_template.format(joint_index=joint_index)
        axis.plot(
            simulation["time_s"],
            simulation[fieldname],
            label="virtual simulation",
            **SIMULATION_STYLE,
        )
        if actual:
            axis.plot(
                actual["time_s"],
                actual[fieldname],
                label="actual raw",
                **ACTUAL_RAW_STYLE,
            )
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                label="actual smooth",
                **ACTUAL_SMOOTH_STYLE,
            )
        axis.set_ylabel(f"J{joint_index} {ylabel_suffix}")
        axis.grid(True, alpha=0.35)
        if joint_index == 1:
            axis.legend(ncol=3 if actual else 1, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_center_speed_grid(output_path, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        fieldname = f"{joint_name}_speed_mm_s"
        axis = axes_list[joint_index]
        axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
        axis.set_ylabel(f"{joint_name} mm/s")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=3 if actual else 1, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = "Observation: Virtual Simulation vs Actual Joint Center Speeds" if actual else "Observation: Virtual Simulation Joint Center Speeds"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_j4_center_speed(output_path, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_name = "J4"
    fieldname = f"{joint_name}_speed_mm_s"
    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    axis.set_title("J4 Observation: Joint Center Speed")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 speed (mm/s)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_center_component_comparison(output_dir, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = ["vx", "vy", "vz"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm_s"
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
                )
            axis.set_ylabel(f"{component} mm/s")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Observation: Virtual Simulation vs Actual Velocity Components"
            if actual
            else f"{joint_name} Observation: Virtual Simulation Velocity Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_velocity_components_observation.png", dpi=150)
        plt.close(fig)


def plot_observation_center_position_comparison(output_dir, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = ["x", "y", "z"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm"
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
                )
            axis.set_ylabel(f"{component} mm")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Observation: Virtual Simulation vs Actual Position Components"
            if actual
            else f"{joint_name} Observation: Virtual Simulation Position Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_position_components_observation.png", dpi=150)
        plt.close(fig)


def plot_observation_single_axis(output_path, actual, simulation, fieldname, title, ylabel, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(
        simulation["time_s"],
        simulation[fieldname],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    if actual and fieldname in actual:
        axis.plot(
            actual["time_s"],
            actual[fieldname],
            label="actual raw",
            **ACTUAL_RAW_STYLE,
        )
        axis.plot(
            actual["time_s"],
            smooth_series(actual[fieldname], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual and fieldname in actual else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_single_axis(output_path, theoretical, actual, simulation, fieldname, title, ylabel, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual and fieldname in actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=4 if actual and fieldname in actual else 2, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_acceleration_single_axis(output_path, actual, frame_dir, fieldname, title, ylabel, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    times, components = simulation_acceleration_component_series(frame_dir)
    if fieldname not in components:
        raise ValueError(f"{fieldname} is not available for simulation acceleration.")
    actual_times = []
    actual_components = {}
    if actual:
        actual_times, actual_components = wide_joint_center_acceleration_component_series(actual, "actual joint center velocities")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(times, components[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual and fieldname in actual_components:
        axis.plot(actual_times, actual_components[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(
            actual_times,
            smooth_series(actual_components[fieldname], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual and fieldname in actual_components else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_acceleration_grid(output_path, actual, frame_dir, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)
    actual_times = []
    actual_accelerations = []
    if actual:
        actual_times, actual_accelerations = wide_joint_center_acceleration_series(
            actual,
            "actual joint center velocities",
        )

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        axis = axes_list[joint_index]
        axis.plot(
            simulation_times,
            simulation_accelerations[joint_index],
            label="virtual simulation",
            **SIMULATION_STYLE,
        )
        if actual and joint_index < len(actual_accelerations):
            axis.plot(actual_times, actual_accelerations[joint_index], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(
                actual_times,
                smooth_series(actual_accelerations[joint_index], smooth_window),
                label="actual smooth",
                **ACTUAL_SMOOTH_STYLE,
            )
        axis.set_ylabel(f"{joint_name} mm/s^2")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=3 if actual else 1, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = (
        "Observation: Virtual Simulation vs Actual Joint Center Accelerations"
        if actual
        else "Observation: Virtual Simulation Joint Center Accelerations"
    )
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_j4_center_acceleration(output_path, actual, frame_dir, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_index = 3
    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)
    actual_times = []
    actual_accelerations = []
    if actual:
        actual_times, actual_accelerations = wide_joint_center_acceleration_series(
            actual,
            "actual joint center velocities",
        )

    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(
        simulation_times,
        simulation_accelerations[joint_index],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    if actual and joint_index < len(actual_accelerations):
        axis.plot(actual_times, actual_accelerations[joint_index], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(
            actual_times,
            smooth_series(actual_accelerations[joint_index], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    axis.set_title(
        "J4 Observation: Virtual Simulation vs Actual Joint Center Acceleration"
        if actual
        else "J4 Observation: Joint Center Acceleration"
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 acceleration (mm/s^2)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_j4_center_acceleration_compare(output_path, output_dir, frame_dir):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_index = 3
    theoretical_times, theoretical_accelerations = theoretical_acceleration_series(output_dir)
    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)

    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(
        theoretical_times,
        theoretical_accelerations[joint_index],
        label="theory",
        **THEORY_STYLE,
    )
    axis.plot(
        simulation_times,
        simulation_accelerations[joint_index],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    axis.set_title("J4 Joint Center Acceleration")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 acceleration (mm/s^2)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_j4_acceleration_axis_compare(output_path, output_dir, frame_dir, fieldname, title, ylabel):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    theoretical_times, theoretical_components = theoretical_acceleration_component_series(output_dir)
    simulation_times, simulation_components = simulation_acceleration_component_series(frame_dir)
    if fieldname not in theoretical_components or fieldname not in simulation_components:
        raise ValueError(f"{fieldname} is not available for acceleration comparison.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(theoretical_times, theoretical_components[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation_times, simulation_components[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
