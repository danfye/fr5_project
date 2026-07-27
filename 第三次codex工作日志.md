# 第三次 Codex 工作日志

> 主文档：[机械臂控制规划日志.md](./机械臂控制规划日志.md)

## 基本信息
- 项目目录：`/home/fengyeshan/my_python_project`
- 默认虚拟环境：`/home/fengyeshan/swzoo`
- 机械臂 IP：`192.168.58.2`
- 机械臂型号：`FR5-V1-002(V6.0)`
- 本阶段重点：同步关节轨迹、草稿运动学模型、理论/实际运动学对比。

## 本阶段新增或重点使用的脚本
- `generate_joint_trajectory_sync.py`：多关节同时开始运动的早期同步轨迹生成脚本。
- `generate_joint_trajectory_sync_quintic.py`：多关节同时开始、同时结束的五次多项式同步轨迹生成脚本。
- `generate_joint_trajectory_sync_trapezoid.py`：多关节同时开始、同时结束，并带加速、匀速、减速阶段的梯形同步轨迹生成脚本。
- `calculate_fr5_joint_centers_draft.py`：草稿运动学模型，计算 J1 到 J6 关节中心位置、关节中心速度和 XYZ 速度分量。
- `run_joint_trajectory_with_actual_kinematics.py`：执行轨迹并采集实际关节角，输出实际角度、角速度、草稿关节中心速度和图片。
- `compare_theoretical_actual_kinematics.py`：将理论运动学 CSV 与实际运动学 CSV 放到同一张图中对比。
- `rebuild_actual_kinematics_from_joint_angles.py`：读取已有实际关节角 CSV，用当前草稿模型重新计算实际运动学结果。
- `rebuild_actual_kinematics_from_bad_degrees.py`：修正早期 8083 关节角单位误处理的历史结果。

## 8083 关节角单位修正
- 已确认本项目中 8083 状态反馈 `jt_cur_pos` 可以按度数直接使用。
- `run_joint_trajectory_with_actual_kinematics.py` 中已经取消对 `pkg.jt_cur_pos` 使用 `np.degrees()`。
- 早期错误处理会把实际角度放大约 57.2958 倍；旧的错误输出不要再作为实际运动学结果使用。
- 历史修正目录：
- `运动学实际结果/conservative_sync_trapezoid_20260509_143311_20260509_233255_corrected`

## 当前草稿运动学模型
- 坐标系：右手坐标系。
- Z 轴：竖直向上。
- X、Y 轴：水平面内。
- J1：绕 Z 轴转动。
- J2、J3、J4：按平行水平轴建模。
- J2=0 时，J2 到 J3 的臂水平，指向 -X。
- J2 正角度增加时，J2 到 J3 的臂向下转。
- J3=0 时，J3 到 J4 与 J2 到 J3 同方向。
- J3 正角度增加时，J3 到 J4 相对前一段向下转。
- J4=0 时，J4 到 J5 与 J3 到 J4 垂直。
- J4=-90 时，J4 到 J5 与 J3 到 J4 同方向。
- 全部关节为 0 时，J5 主轴与 Z 轴同轴。
- J5=0 时，J6 主轴指向 -Y。
- J5 到 J6 的 102 mm 当前按 J5 主轴方向处理。
- J6 主轴会随 J5 转动，不能固定认为 J6 与 J4 平行。

## 当前草稿模型全 0 验算
- J1：`(0, 0, 152)`
- J2：`(138, 0, 152)`
- J3：`(-287, 0, 152)`
- J4：`(-682, 0, 152)`
- J5：`(-682, 0, 50)`
- J6：`(-682, 0, 152)`
- J5 轴方向：`(0, 0, 1)`
- J6 轴方向：`(0, -1, 0)`

## 已生成并实机运行的 J1/J2/J3 同步轨迹
- 轨迹文件：
- `理想运动状况/j123_sync_trapezoid_20260510_164725.txt`
- 理想轨迹图：
- `理想运动状况/j123_sync_trapezoid_20260510_164725.png`
- 轨迹类型：同步梯形轨迹。
- 初始角度：`[0, -100, 90, 10, 10, 0]`
- 角度变化量：`[10, 20, 25, 0, 0, 0]`
- 结束角度：`[10, -80, 115, 10, 10, 0]`
- 加速时间：`4 s`
- 匀速时间：`6 s`
- 减速时间：`4 s`
- 总时间：`14 s`
- 采样周期：`0.008 s`
- 总行数：`1751`

## J1/J2/J3 同步轨迹实机结果
- 使用脚本：
- `run_joint_trajectory_with_actual_kinematics.py`
- 全局速度百分比：`20%`
- 实际结果目录：
- `运动学实际结果/j123_sync_trapezoid_20260510_164725_20260510_164856`
- 采集样本数：`1444`
- 最后一帧实际关节角：
- `[9.990379, -80.012016, 114.991615, 9.999734, 9.999951, 0.000218]`
- 目标终点：
- `[10, -80, 115, 10, 10, 0]`
- 结果目录包含：
- `actual_joint_angles.csv`
- `actual_joint_angle_velocities.csv`
- `actual_joint_centers_and_velocities.csv`
- `actual_joint_angles.png`
- `actual_joint_angle_velocities.png`
- `actual_joint_center_speeds.png`
- `joint_center_velocity_components/`
- `metadata.txt`

## 已重算的 J1=0 理论/实际对比
- 理论轨迹文件：
- `理想运动状况/j1_zero_sync_trapezoid_20260510_153254.txt`
- 最新模型理论结果：
- `运动学计算结果/j1_zero_sync_trapezoid_20260510_153254_joint_centers_20260510_163411.csv`
- 使用最新草稿模型重算后的实际结果目录：
- `运动学实际结果/j1_zero_sync_trapezoid_20260510_153254_20260510_153401_model_v2_20260510_163454`
- 最新理论-实际对比目录：
- `运动学对比结果/j1_zero_sync_trapezoid_20260510_153254_joint_centers_20260510_163411_vs_j1_zero_sync_trapezoid_20260510_153254_20260510_153401_model_v2_20260510_163454_20260510_163624`
- 对比图包含关节角、关节角速度、关节中心合速度、J1 到 J6 的 XYZ 速度分量对比图。
- 实际曲线包含原始线和平滑线，平滑窗口为 `15`。

## 重要注意事项
- `calculate_fr5_joint_centers_draft.py` 仍然是草稿模型，不是官方 DH 参数。
- 运动学结果中的关节中心位置和速度，必须继续标注“草稿模型，尚未最终验证”。
- 已实机运行的 `generate_joint_trajectory_sync_trapezoid.py` 只能说明该组保守参数下可执行，不能代表所有同步轨迹都已验证。
- 后续做实际运动前，仍需检查关节软限位、速度、环境安全和轨迹起止姿态。

## 后续建议
- 为 `j123_sync_trapezoid_20260510_164725.txt` 生成理论运动学 CSV。
- 将该理论 CSV 与 `运动学实际结果/j123_sync_trapezoid_20260510_164725_20260510_164856/actual_joint_centers_and_velocities.csv` 做理论-实际对比。
- 继续用实物姿态校验 `J4/J5/J6` 的零位和轴向。
- 等草稿模型稳定后，再决定是否把确认后的参数整理到 `机械臂相关参数.md`。
