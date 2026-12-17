import argparse
import csv
from pathlib import Path
from typing import List, Sequence, Tuple


NUM_JOINTS = 6
CSV_PREFIX = "joint_trajectory_generated_torque_"
CSV_SUFFIX = ".csv"
OUTPUT_DIR_NAME = "力矩数据与图像"


def find_latest_csv(directory: Path) -> Path:
    candidates = sorted(
        directory.glob(f"{CSV_PREFIX}*{CSV_SUFFIX}"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError(f"在 {directory} 中没有找到 {CSV_PREFIX}*{CSV_SUFFIX}")
    return candidates[0]


def load_csv(path: Path) -> Tuple[List[str], List[List[float]]]:
    rows: List[List[float]] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if not header:
            raise ValueError("CSV 为空。")
        for line_no, row in enumerate(reader, start=2):
            if not row:
                continue
            if len(row) != NUM_JOINTS + 1:
                raise ValueError(f"第 {line_no} 行列数不是 {NUM_JOINTS + 1}: {row}")
            try:
                rows.append([float(item) for item in row])
            except ValueError as exc:
                raise ValueError(f"第 {line_no} 行包含非数字内容: {row}") from exc
    if not rows:
        raise ValueError("CSV 中没有有效数据行。")
    return header, rows


def format_float(value: float) -> str:
    return f"{value:.6f}"


def summarize(rows: Sequence[Sequence[float]]) -> List[str]:
    times = [row[0] for row in rows]
    intervals = [b - a for a, b in zip(times, times[1:])]
    lines = [
        f"行数: {len(rows)}",
        f"时间起点: {format_float(times[0])} s",
        f"时间终点: {format_float(times[-1])} s",
    ]

    if intervals:
        avg_dt = sum(intervals) / len(intervals)
        lines.extend(
            [
                f"平均采样间隔: {format_float(avg_dt)} s",
                f"最小间隔: {format_float(min(intervals))} s",
                f"最大间隔: {format_float(max(intervals))} s",
            ]
        )

    lines.append("关节统计:")
    for joint_index in range(NUM_JOINTS):
        values = [row[joint_index + 1] for row in rows]
        lines.append(
            "  J{idx}: min={minv}, max={maxv}, mean={meanv}, first={first}, last={last}".format(
                idx=joint_index + 1,
                minv=format_float(min(values)),
                maxv=format_float(max(values)),
                meanv=format_float(sum(values) / len(values)),
                first=format_float(values[0]),
                last=format_float(values[-1]),
            )
        )
    return lines


def main() -> None:
    parser = argparse.ArgumentParser(description="读取并梳理最新的力矩 CSV。")
    parser.add_argument(
        "csv_path",
        nargs="?",
        help="指定 CSV 路径；不填则自动读取当前目录下最新的 torque CSV。",
    )
    args = parser.parse_args()

    base_dir = Path(__file__).resolve().parents[2] / "work"
    output_dir = base_dir / OUTPUT_DIR_NAME
    search_dir = output_dir if output_dir.is_dir() else base_dir
    csv_path = Path(args.csv_path).expanduser() if args.csv_path else find_latest_csv(search_dir)
    if not csv_path.is_file():
        raise FileNotFoundError(f"文件不存在: {csv_path}")

    header, rows = load_csv(csv_path)
    print(f"文件: {csv_path}")
    print(f"表头: {header}")
    for line in summarize(rows):
        print(line)


if __name__ == "__main__":
    main()
