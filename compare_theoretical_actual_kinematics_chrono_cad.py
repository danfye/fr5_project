#!/usr/bin/env python3
"""Comparison helpers for the calibrated joint-center model."""

from compare_theoretical_actual_kinematics import (
    DEFAULT_SMOOTH_WINDOW,
    ensure_joint_angle_velocity_fields,
    plot_center_component_comparison,
    plot_center_speed_grid,
    plot_joint_grid,
    read_csv,
)


def write_metadata(output_dir, theoretical_csv, actual_csv, smooth_window):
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
