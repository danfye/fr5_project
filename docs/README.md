# 文档索引

仓库文档按用途分类。查找旧路径对应的新位置，请看文末的对照表。

## 分类

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `experiments/` | 实验指导书 v14（PDF/DOCX）、机械臂理论力学实验（DOCX）、8094 页面操作录屏 | 实验设计正文见仓库根目录 [机械臂理论力学实验.md](../机械臂理论力学实验.md) |
| `hardware/` | 实机接入依赖与安全检查、实机物理量手册、实机联调报告、法奥 SDK 与课程要点、SDK 各章示例（`akai_fr_sdk_cases/`）、课程本地镜像（不入库）、机械臂参数、关节轴尺寸草稿、关节中心标定（草稿/确认版 JSON/审核图）、教学工业机器人设备参数表 | [实机控制依赖与配置说明](hardware/实机控制依赖与配置说明.md) · [FR5实机物理量手册](hardware/FR5实机物理量手册.md) · [FR5实机联调报告](hardware/FR5实机联调报告_20261217.md) · [SDK与课程要点](hardware/法奥FR机械臂SDK与课程要点.md) · [机械臂相关参数](hardware/机械臂相关参数.md) |
| `sim_render/` | 仿真与渲染方向：现状与问题列表、本机运行与复现手册、工作日志、项目审查报告、仿真模块说明、补充包清单、页面截图 | [README](sim_render/README.md) · [运行手册](sim_render/本机运行与复现手册.md) |
| `frontend/` | 8094 页面说明与变更记录、前端版本记录、原 FR5 前端只读分析 | [8094 说明](frontend/kinematics_web_8094_README.md) |
| `planning/` | 正式研究准备与重构计划（当前执行依据）、项目主日志（待精简）、最终目标草稿、脚本功能说明 | [重构计划](planning/正式研究准备_重构计划.md) · [机械臂控制规划日志](planning/机械臂控制规划日志.md) · [脚本功能说明](planning/脚本功能说明.md) |
| `tools/` | 启动器与迁移包工具 | [fr5_launcher](tools/fr5_launcher.md) |
| `history/codex_logs/` | 第二至第八次 Codex 工作日志（历史记录，正文路径为当时的目录） | — |

## 阅读顺序建议

1. 仓库根目录 [README](../README.md)：项目概况、目录结构、启动与测试。
2. [sim_render/README.md](sim_render/README.md)：当前状态、已知问题 P-1 至 P-9、后续路线。
3. [sim_render/本机运行与复现手册.md](sim_render/本机运行与复现手册.md)：逐步复现与基准值。
4. 需要接实机时再读 [hardware/实机控制依赖与配置说明.md](hardware/实机控制依赖与配置说明.md)，实测结果见 [hardware/FR5实机联调报告_20261217.md](hardware/FR5实机联调报告_20261217.md)。
5. 做实验数据分析前读 [hardware/FR5实机物理量手册.md](hardware/FR5实机物理量手册.md)：每个量的含义、部位、单位和准确性。

## 维护约定

- 新的仿真/渲染工作记录追加到 [sim_render/工作日志.md](sim_render/工作日志.md)；现状与问题列表以 `sim_render/README.md` 为准。
- `history/`、各次工作日志和审查报告属于历史记录，其中的路径保留当时的写法，不再回改。
- 运行结果不放在 `docs/`，统一放在 `work/`（见 [work/README.md](../work/README.md)）。

## 旧路径对照（2026-12-16 重构）

重构前的完整快照保存在 Git tag `pre-restructure-20261216`。查看旧文件：`git show pre-restructure-20261216:<旧路径>`。

| 旧路径（`fr5_project/` 下或工作区外层） | 新路径 |
| --- | --- |
| `generate_*.py`、`calculate_*.py`、`compare_*.py`、`run_kinematics_experiment*.py`、`run_fr5_web_input_*.py`、`run_joint_trajectory_with_actual_kinematics*.py`、`rebuild_actual_kinematics_*.py` | `src/kinematics/` |
| `connectarm.py`、`duqujiaoduq.py`、`getinva.py`、`raw_8083_probe.py`、`read_torque*.py`、`test*.py`、`live_torque_monitor.py`、`move_to_joint_angle.py`、`run_joint_trajectory.py`、`run_joint_trajectory_with_torque_*.py`、`summarize_latest_torque_csv.py` | `src/robot/` |
| `getinva.py.save` | 已删除（`getinva.py` 的旧版无注释副本） |
| `fr5_rebuild/*.py`、`akai_fr_xmlrpc/`、`assets/`、`vendor/`、`requirements.txt`、`environment.yml` | `src/sim/` |
| `fr5_rebuild/run_local.sh`、`stop_local.sh`、`install_user_service.sh`、`fr5-8094.service`、`fr5-8094.env.example` | `scripts/` |
| `fr5_rebuild/README.md` | `docs/sim_render/仿真模块说明.md` |
| `fr5_rebuild/verified_web_run/`、`verified_chrono_run/`、`joint_check.png`、`FR5仿真演示.mp4` | `work/verified/web_run/`、`chrono_run/`、`joint_check.png`、`FR5仿真演示.mp4` |
| `frontend_kinematics_work/kinematics_web_8094/`（`app.py`、`static/`、`templates/`、`assets/` 等） | `src/web/` |
| `kinematics_web_8094/start_kinematics_web.sh`、`stop_kinematics_web.sh`、`start_viewer_services.sh`、`stop_viewer_services.sh` | `scripts/` |
| `kinematics_web_8094/README.md`、`change_log.md` | `docs/frontend/kinematics_web_8094_README.md`、`kinematics_web_8094_change_log.md` |
| `kinematics_web_8094/web_runs/`、`kinematics_results/`、`kinematics_job_logs/`、`sync_job_logs/`、`logs/` | `work/` 下同名目录 |
| `frontend_kinematics_work/kinematics_web/`、`kinematics_web_8092/`、`kinematics_web_8093/`、`kinematics_web_dev/`、`fr5_reference/` | 已从工作树移除，见 tag `pre-restructure-20261216` |
| `frontend_kinematics_work/frontend_version_record.md`、`fr5_frontend_readonly_analysis.md` | `docs/frontend/` |
| `fr5_launcher/fr5_launcher.py`、`config.json` | `src/launcher/` |
| `fr5_launcher/fr5ctl.sh` | `scripts/fr5ctl.sh` |
| `fr5_launcher/README.md` | `docs/tools/fr5_launcher.md` |
| `sim_render_work/` | `docs/sim_render/` |
| `simulation_assets/source_inputs/*.STEP` | `src/sim/assets/step/` |
| `simulation_assets/remote_materials/` | `work/remote_materials/` |
| `simulation_assets/additional_results/运动学计算结果/` | `work/verified/additional_results/运动学计算结果/` |
| `simulation_assets/MANIFEST.txt`、`README_打包说明.md` | `docs/sim_render/补充包_MANIFEST.txt`、`补充包_README_打包说明.md` |
| `机械臂控制规划日志.md`、`最终目标草稿.txt`、`脚本功能说明.md` | `docs/planning/` |
| `实机控制依赖与配置说明.md`、`机械臂相关参数.md`、`关节轴尺寸草稿.txt`、`joint_center_*` | `docs/hardware/` |
| `第二次`…`第八次codex工作日志.md` | `docs/history/codex_logs/` |
| `joint_trajectory_generated.txt` | `work/samples/joint_trajectory_generated.txt` |
| `fr5_web_input_trajectories/`、`运动学实验结果/` 等运行输出目录 | `work/` 下同名目录 |
| 外层 `实验指导书_…_v14_….pdf/.docx`、`机械臂理论力学实验.docx` | `docs/experiments/` |
| 外层 `c87f467977141615edf0c554e3643546.mp4` | `docs/experiments/8094页面操作录屏.mp4` |
| 外层 `fb7374d8…243fb5896cd6240e7ed5c75676e8463f.xlsx` | `docs/hardware/教学工业机器人设备参数表.xlsx` |
| 外层 `fr5_missing_from_github_20261210.zip` | `work/archive/`（不入库，内容已整合进仓库） |
