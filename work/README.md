# work/：结果与运行产物

本目录存放所有结果。只有下列子目录纳入版本库，其余都是本机运行产物，被 `.gitignore` 忽略。

## 入库内容

| 目录 | 内容 |
| --- | --- |
| `verified/web_run/` | 补充包中的历史网页验证运行（理论、仿真、学生观察图） |
| `verified/chrono_run/` | 历史 Chrono 仿真验证输出（`state.json`、`latest.jpg`、CSV） |
| `verified/additional_results/` | 补充包中的已确认模型关节中心结果 |
| `verified/joint_check.png`、`verified/FR5仿真演示.mp4` | 关节检查图与仿真演示视频 |
| `verified/real_arm_20261217/` | 2026-12-17 sjtu01 实机联调证据：只读探针、J1 小幅运动、J2 运动学实验（见目录内 README） |
| `verified/real_arm_20261219/` | 2026-12-19 实机复测证据：20004 采样与 8083 并行核对、J1 摆线加速度 6 次及窗口检查、网页实机流程（见目录内 README） |
| `verified/desk_ui_20261220/` | 2026-12-20 桌面软件截图（12-23 重做之前）（实验二工况 B，1920×1080 与 1366×768）和报告 PDF 样例，虚拟控制器（见目录内 README） |
| `verified/desk_ui_20261223/` | 2026-12-23 界面重做后的定稿截图（实验二工况 B 全部 8 步，1920×1080 与 1366×768）和报告 PDF 样例，虚拟控制器（见目录内 README） |
| `verified/desk_ui_20261228/` | 2026-12-28 步骤移到窗口顶部、曲线旁列数据之后的截图（实验二工况 B 全部 8 步，3840×2160 与 1366×768），虚拟控制器（见目录内 README） |
| `verified/real_arm_20261220/` | 2026-12-20 实机证据：工况 B 定稿（3 s、2 s 各 3 次及评定）、桌面软件脚本化按住验收（A、B 各 3 次，五种停止）（见目录内 README） |
| `verified/dynamics_20261224/` | 2026-12-24 实验三推板推沙的 SPH 仿真：板受力的记录和与理论的对照表，砂参数为假设值（见目录内 README） |
| `verified/dynamics_20261225/` | 2026-12-25 按现在的推板（一块板、推进 100 mm）重算的四个工况和验收结果（见目录内 README） |
| `verified/sph_lib_v1/` | 实验三的仿真结果库：8 个工况板受力随推进距离的曲线（CSV）和 `index.json`，由 `python3 -m fr5lab.experiments.dynamics.run library` 生成，砂参数为假设值。同目录的 `sand/`（沙粒位置和速度，每个工况约 12 MB）不入库，要显示沙粒的电脑单独复制 |
| `remote_materials/` | 原开发机远程仿真的视频和截图（2026-11） |
| `samples/` | 示例轨迹文件 |

## 本机运行产物（不入库）

| 目录 | 由谁写入 |
| --- | --- |
| `desk/sessions/<日期>/<时刻>_<工位>_<组号或学号>_e1\|e2\|e3/` | 桌面软件的实验记录和报告；在软件的「教师维护 → 历史数据」里查看、导出、删除 |
| `desk/calibration/`、`desk/calibration_push/` | 教师的传感器标定（开孔板、推板） |
| `desk/.export/`、`desk/.deleted/` | 导出历史数据时暂存的 zip，退出教师维护时删除；正在删除的记录，删完后不留 |
| `desk_demo/` | 演示版的记录、设置和标定 |
| `logs/desk.log` | 桌面软件的日志 |
| `web_runs/`、`kinematics_results/`、`kinematics_job_logs/`、`sync_job_logs/`、`logs/web_8094.*` | 旧 8094 网页留下的（2026-12-30 停用，不再写入）；确认不需要后可以删除 |
| `fr5_web_input_trajectories/` | `web_input` 命令行生成的轨迹 `.txt` 与元数据 |
| `运动学实验结果/`、`运动学计算结果/`、`运动学实际结果/`、`运动学对比结果/`、`理想运动状况/`、`实际运动状况/`、`力矩数据与图像/` `fr5lab.experiments.kinematics`（原 `src/kinematics/`）与 `src/robot/` 的命令行脚本 |
| `robot_probe/`、`robot_motion/` | `src/robot/probe_robot_readonly.py`、`motion_smoke_test.py` |
| `sjtu01_runs/` | 从 sjtu01 拷回的实机运行输出 |
| `migration_packages/` | 旧版启动器导出的迁移包（现在的启动器不再生成） |
| `archive/` | 原始补充包 zip 等归档 |

需要长期保存的结果，请整理后放入 `verified/` 再提交，并在 [docs/sim_render/工作日志.md](../docs/sim_render/工作日志.md) 记录来源与验证情况。
