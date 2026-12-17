import csv
import shutil
from math import pi
from pathlib import Path
from typing import List, Tuple

import numpy as np

from run_joint_trajectory_with_actual_kinematics import save_all_results


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"


def read_bad_joint_angles(path: Path) -> List[Tuple[float, List[float]]]:
    samples = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            current_t = float(row["time_s"])
            # Previous script mistakenly applied np.degrees() to values that were already degrees.
            # Correct by multiplying by pi / 180.
            joint_angles = [float(row[f"j{index}_deg"]) * pi / 180.0 for index in range(1, 7)]
            samples.append((current_t, joint_angles))
    return samples


def parse_metadata_list(raw: str) -> List[float]:
    return [float(item.strip()) for item in raw.strip()[1:-1].split(",")]


def main() -> None:
    source_dir = WORK_ROOT / "运动学实际结果" / "conservative_sync_trapezoid_20260509_143311_20260509_233255"
    corrected_dir = source_dir.with_name(source_dir.name + "_corrected")
    corrected_dir.mkdir(parents=True, exist_ok=True)

    metadata_text = (source_dir / "metadata.txt").read_text(encoding="utf-8")
    metadata = {}
    for line in metadata_text.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            metadata[key] = value

    trajectory_path = Path(metadata["轨迹文件"])
    robot_ip = metadata["机械臂 IP"]
    global_speed = float(metadata["全局速度百分比"])
    trajectory = np.asarray(
        [
            parse_metadata_list(metadata["轨迹起点"]),
            parse_metadata_list(metadata["轨迹终点"]),
        ],
        dtype=float,
    )

    samples = read_bad_joint_angles(source_dir / "actual_joint_angles.csv")
    save_all_results(
        corrected_dir,
        trajectory_path,
        robot_ip,
        global_speed,
        trajectory,
        samples,
        plot_window=15,
    )
    shutil.copy2(source_dir / "metadata.txt", corrected_dir / "metadata_original_bad_units.txt")
    (corrected_dir / "unit_correction_note.txt").write_text(
        "本目录由已有采集数据重新计算生成，没有重新运行机械臂。\n"
        "原始结果中实际关节角被重复执行 np.degrees()，导致角度放大 57.2958 倍。\n"
        "本目录将原 CSV 中的角度乘以 pi/180 后恢复为实际度值，再重新计算角速度、关节中心位置和速度。\n",
        encoding="utf-8",
    )
    print(f"已生成修正结果目录: {corrected_dir}")


if __name__ == "__main__":
    main()
