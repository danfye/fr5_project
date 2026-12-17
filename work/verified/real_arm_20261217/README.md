# 2026-12-17 实机联调证据（sjtu01 → FR5）

过程与结论见 [docs/hardware/FR5实机联调报告_20261217.md](../../../docs/hardware/FR5实机联调报告_20261217.md)。
完整输出在 sjtu01 的 `~/why/fr5/work/`，在 Turing 上另有一份拷贝 `work/sjtu01_runs/`（不入库）。

| 路径 | 来源 | 内容 |
| --- | --- | --- |
| `probe/probe.json` | `src/robot/probe_robot_readonly.py`，17:06 | 36 个只读查询（版本、故障、位姿、速度、力矩、软限位、六维力等）、20004 采样摘要、8083 帧统计 |
| `motion_smoke/report.json`、`state_20004.csv` | `src/robot/motion_smoke_test.py --joint 1 --delta-deg 5 --global-speed 10`，17:13 | J1 +5° 往返；498 行 20004 记录（关节角/角速度/角加速度/力矩、TCP 与法兰位姿、TCP 速度、六维力） |
| `kinematics_j2_raise_15deg/` | `run_fr5_web_input_kinematics_experiment_sync_ready.py --mode full`，17:17 | J2 以 3 °/s 转 15° 的轨迹、元数据、实测关节角和关节中心 CSV、理论/实际对比图 |

注意：

- 这几份文件是在 `src/robot/fr_state.py` 加入之前生成的。`motion_smoke/` 中的 `rbtEnableState`（读数 64）以及
  `probe.json`、`state_20004.csv` 中的 `jointDriverTorque*`、`jointDriverTemperature*` 都是控制器 v3.9.4 不发送的字段，
  读到的是缓冲区里的旧字节，不能使用。新版脚本会把这些字段留空。
- 关节力矩的单位尚未标定。8083 的 `jt_cur_tor` 是 20004 的 1000 倍。
- 理论关节中心 CSV 没有入库，可以用 `trajectory.txt` 重新计算。
