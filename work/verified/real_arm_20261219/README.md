# 2026-12-19 实机复测证据（sjtu01 → FR5）

重构完成后第一次接通实机，用 `fr5lab` 的 20004 读取器和运行器复测。结论见
[物理量参考](../../../docs/experiments/理论仿真实测物理量参考.md) 4.4 节、[物理量手册](../../../docs/hardware/FR5实机物理量手册.md)第 2、5 节，
过程见[工作日志](../../../docs/sim_render/工作日志.md) 2026-12-19 的实机一节。完整输出在 sjtu01 的 `~/why/fr5/work/`，
Turing 上另有一份拷贝 `work/sjtu01_runs/`（不入库）。全局速度 10%；结束时机械臂回到开始时的位姿，切回手动模式并去使能。

| 路径 | 来源 | 内容 |
| --- | --- | --- |
| `probe/` | `src/robot/probe_robot_readonly.py`，16:11 | 只读查询结果、2 s 的 20004 记录；无故障、无急停、无安全停止 |
| `state_capture_10s/` | `python3 -m fr5lab.robot.state --seconds 10`，16:11 | 1000 帧、读取统计（无校验错误、无丢帧）；机械臂使能静止，可用来看静止噪声 |
| `j2_raise_15deg_parallel8083/` | `run --mode full`，J2 −59.44° → −74.44°，梯形 6 s，`--parallel-8083 --chrono`，16:16 | 20004 原始记录、同时记录的 8083 关节角、轨迹、元数据、误差表。用于核对速度分簇和滞后 |
| `accel_j1_cycloid_r1`–`r6/` | `run --mode full --profile cycloidal`，J1 6.545° → 21.545°，2 s，`--chrono`；r1–r3 在 16:18，r4–r6 在 16:31 | 20004 原始记录、轨迹、元数据、误差表；r4 另有加速度对比图。r1–r3 生成时默认拟合窗口为 ±48 ms，r4–r6 为 ±144 ms |
| `accel_j1_cycloid_check_r1-6/` | `acceleration_check` 对 r1–r6 | 各拟合窗口的误差、运行间标准差、关节层 `actual_qdd` 核查 |
| `web_full_j1/`、`web_sync_j1/` | 8094 以 `FR5_ENABLE_REAL_ROBOT=1` 启动，经 `/api/kinematics/start`（full）和 `/api/sync/start`（同步）各跑一次，J1 3 °/s 转约 8.8°，16:34 | 轨迹、元数据、误差表 |

注意：

- 误差表（`errors.md`）是运行时按当时的默认窗口算的；r1–r3 的 `actual_fit` 行对应 ±48 ms。±144 ms 的结果看 `accel_j1_cycloid_check_r1-6/`。
- 理论 CSV 没有入库，可以用 `trajectory.txt` 加 `run --theory-only --trajectory-source existing` 重新计算。
- 网页的两次运行用的是梯形加 0.15 s 启动平滑，加速度在拐点突变，所以加速度误差大（RMS 约 37 mm/s²），这是预期的。
- 关节力矩和六维力已记录在 `actual_state_20004.csv`，但未标定。
