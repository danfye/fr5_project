import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"
OUTPUT_DIR_NAME = "运动学对比结果"
NUM_JOINTS = 6
JOINT_NAMES = [f"J{index}" for index in range(1, NUM_JOINTS + 1)]
DEFAULT_SMOOTH_WINDOW = 15

DEFAULT_THEORETICAL_CSV = (
    WORK_ROOT
    / "运动学计算结果"
    / "conservative_sync_trapezoid_20260509_143311_joint_centers_20260510_150013.csv"
)
DEFAULT_ACTUAL_CSV = (
    WORK_ROOT
    / "运动学实际结果"
    / "conservative_sync_trapezoid_20260509_143311_20260509_233255_corrected"
    / "actual_joint_centers_and_velocities.csv"
)


def read_csv(path: Path, normalize_time: bool) -> Dict[str, List[float]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    if not rows:
        raise ValueError(f"{path} 没有数据。")

    data = {fieldname: [] for fieldname in rows[0].keys()}
    for row in rows:
        for key, value in row.items():
            data[key].append(float(value))

    if normalize_time:
        start_time = data["time_s"][0]
        data["time_s"] = [value - start_time for value in data["time_s"]]

    return data


def ensure_joint_angle_velocity_fields(data: Dict[str, List[float]]) -> None:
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


def smooth_series(values: List[float], window_size: int) -> List[float]:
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


def create_output_dir(theoretical_csv: Path, actual_csv: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = WORK_ROOT / OUTPUT_DIR_NAME / f"{theoretical_csv.stem}_vs_{actual_csv.parent.name}_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def plot_joint_grid(
    output_path: Path,
    theoretical: Dict[str, List[float]],
    actual: Dict[str, List[float]],
    field_template: str,
    title: str,
    ylabel_suffix: str,
    smooth_window: int,
) -> None:
    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, axis in enumerate(axes_list, start=1):
        fieldname = field_template.format(joint_index=joint_index)
        axis.plot(
            theoretical["time_s"],
            theoretical[fieldname],
            color="#1f77b4",
            linewidth=1.6,
            label="theoretical",
        )
        axis.plot(
            actual["time_s"],
            actual[fieldname],
            color="#F2A6A6",
            linewidth=0.8,
            alpha=0.55,
            label="actual raw",
        )
        axis.plot(
            actual["time_s"],
            smooth_series(actual[fieldname], smooth_window),
            color="#d62728",
            linewidth=1.5,
            label="actual smooth",
        )
        axis.set_ylabel(f"J{joint_index} {ylabel_suffix}")
        axis.grid()
        if joint_index == 1:
            axis.legend()

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_center_speed_grid(
    output_path: Path,
    theoretical: Dict[str, List[float]],
    actual: Dict[str, List[float]],
    smooth_window: int,
) -> None:
    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        fieldname = f"{joint_name}_speed_mm_s"
        axes_list[joint_index].plot(
            theoretical["time_s"],
            theoretical[fieldname],
            color="#1f77b4",
            linewidth=1.6,
            label="theoretical",
        )
        axes_list[joint_index].plot(
            actual["time_s"],
            actual[fieldname],
            color="#F2A6A6",
            linewidth=0.8,
            alpha=0.55,
            label="actual raw",
        )
        axes_list[joint_index].plot(
            actual["time_s"],
            smooth_series(actual[fieldname], smooth_window),
            color="#d62728",
            linewidth=1.5,
            label="actual smooth",
        )
        axes_list[joint_index].set_ylabel(f"{joint_name} mm/s")
        axes_list[joint_index].grid()
        if joint_index == 0:
            axes_list[joint_index].legend()

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle("Theoretical vs Actual Joint Center Speeds")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_center_component_comparison(
    output_dir: Path,
    theoretical: Dict[str, List[float]],
    actual: Dict[str, List[float]],
    smooth_window: int,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    components = [
        ("vx", "#1f77b4", "#aec7e8"),
        ("vy", "#ff7f0e", "#ffbb78"),
        ("vz", "#2ca02c", "#98df8a"),
    ]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, (component, theoretical_color, actual_color) in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm_s"
            axis.plot(
                theoretical["time_s"],
                theoretical[fieldname],
                color=theoretical_color,
                linewidth=1.6,
                label=f"theoretical {component}",
            )
            axis.plot(
                actual["time_s"],
                actual[fieldname],
                color=actual_color,
                linewidth=0.8,
                alpha=0.45,
                label=f"actual raw {component}",
            )
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                color="#d62728",
                linewidth=1.5,
                label=f"actual smooth {component}",
            )
            axis.set_ylabel(f"{component} mm/s")
            axis.grid()
            axis.legend()

        axes_list[-1].set_xlabel("Time (s)")
        fig.suptitle(f"{joint_name} Theoretical vs Actual Velocity Components")
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_velocity_components_compare.png", dpi=150)
        plt.close(fig)


def write_metadata(output_dir: Path, theoretical_csv: Path, actual_csv: Path, smooth_window: int) -> None:
    (output_dir / "metadata.txt").write_text(
        "\n".join(
            [
                "理论-实际运动学对比结果",
                "",
                f"理论 CSV: {theoretical_csv}",
                f"实际 CSV: {actual_csv}",
                "说明：实际数据时间轴已平移，使第一帧为 0 秒。",
                "说明：本脚本只做同图叠加对比，不做插值误差计算。",
                f"说明：图中实际曲线包含原始线和移动平均平滑线，平滑窗口为 {smooth_window}。",
                "说明：关节中心位置和速度基于已确认关节中心模型。",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="对比理论和实际运动学结果。")
    parser.add_argument(
        "--theoretical",
        type=Path,
        default=None,
        help="理论运动学 CSV。",
    )
    parser.add_argument(
        "--actual",
        type=Path,
        default=None,
        help="实际运动学 CSV。",
    )
    parser.add_argument(
        "--smooth-window",
        type=int,
        default=DEFAULT_SMOOTH_WINDOW,
        help=f"实际数据移动平均平滑窗口，默认 {DEFAULT_SMOOTH_WINDOW}。",
    )
    return parser


def prompt_path(label: str, default: Path) -> Path:
    raw = input(f"{label} (默认 {default}): ").strip()
    return Path(raw).expanduser() if raw else default


def prompt_positive_int(label: str, default: int) -> int:
    while True:
        raw = input(f"{label} (默认 {default}): ").strip()
        if not raw:
            return default
        try:
            value = int(raw)
        except ValueError:
            print("请输入整数。")
            continue
        if value < 1:
            print("必须大于 0。")
            continue
        return value


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    smooth_window_provided = "--smooth-window" in sys.argv
    interactive_mode = args.theoretical is None and args.actual is None and not smooth_window_provided
    if interactive_mode:
        theoretical_csv = prompt_path("理论运动学 CSV", DEFAULT_THEORETICAL_CSV)
        actual_csv = prompt_path("实际运动学 CSV", DEFAULT_ACTUAL_CSV)
        smooth_window = prompt_positive_int("实际数据平滑窗口", DEFAULT_SMOOTH_WINDOW)
    else:
        theoretical_csv = args.theoretical.expanduser() if args.theoretical else DEFAULT_THEORETICAL_CSV
        actual_csv = args.actual.expanduser() if args.actual else DEFAULT_ACTUAL_CSV
        smooth_window = args.smooth_window

    if not theoretical_csv.is_file():
        raise FileNotFoundError(f"理论 CSV 不存在: {theoretical_csv}")
    if not actual_csv.is_file():
        raise FileNotFoundError(f"实际 CSV 不存在: {actual_csv}")
    if smooth_window < 1:
        raise ValueError("平滑窗口必须大于 0。")

    theoretical = read_csv(theoretical_csv, normalize_time=False)
    actual = read_csv(actual_csv, normalize_time=True)
    ensure_joint_angle_velocity_fields(theoretical)
    ensure_joint_angle_velocity_fields(actual)
    output_dir = create_output_dir(theoretical_csv, actual_csv)

    plot_joint_grid(
        output_dir / "joint_angle_compare.png",
        theoretical,
        actual,
        "q{joint_index}_deg",
        "Theoretical vs Actual Joint Angles",
        "(deg)",
        smooth_window,
    )
    plot_joint_grid(
        output_dir / "joint_angle_velocity_compare.png",
        theoretical,
        actual,
        "q{joint_index}_deg_s",
        "Theoretical vs Actual Joint Angular Velocities",
        "(deg/s)",
        smooth_window,
    )
    plot_center_speed_grid(output_dir / "joint_center_speed_compare.png", theoretical, actual, smooth_window)
    plot_center_component_comparison(
        output_dir / "joint_center_velocity_components_compare",
        theoretical,
        actual,
        smooth_window,
    )
    write_metadata(output_dir, theoretical_csv, actual_csv, smooth_window)

    print(f"已生成理论-实际对比结果目录: {output_dir}")


if __name__ == "__main__":
    main()
