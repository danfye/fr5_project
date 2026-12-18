# Kinematics Web 8094

8094 是当前维护的实验页面，代码在 `src/web/`。从仓库根目录执行 `scripts/run_local.sh`（停止用 `scripts/stop_local.sh`），
或执行 `scripts/start_kinematics_web.sh`，然后访问 <http://127.0.0.1:8094/>。两种方式都通过 `src/sim/web_server.py` 适配器
加载 `src/web/app.py`。运行产物（`web_runs/`、`kinematics_results/`、`kinematics_job_logs/`、`sync_job_logs/`、`logs/`）都写到 `work/`。

虚拟实验使用解析运动学、Chrono 8 刚体位姿和 PyBullet 离屏渲染。目前只开放理论和虚拟实验，网页的实机（`full`）流程被适配器禁用。

[运行手册](../sim_render/本机运行与复现手册.md) · [审查结果及加速度题说明](../sim_render/项目审查报告_20261215.md) ·
[重构计划](../planning/正式研究准备_重构计划.md)（阶段 6 会拆分 `app.py`、去掉适配器的运行时替换，并恢复实机流程）

## 文件结构

- `templates/index.html`：页面结构。
- `static/styles.css`：页面样式。
- `static/app.js`：前端交互和 API 调用。
- `app.py`：后端 HTTP 服务、仿真 API、运动学 API。
- `trajectory_to_fr5_web_control.py`：独立命令行工具，把运动学 `trajectory.txt` 近似转换为网页仿真接受的恒速参数，没有被其他代码引用。
- `index_before_split.html`：拆分前的单文件页面备份，不参与服务，阶段 6 删除。

## 运动学输入

页面输入初始关节角、六关节角速度、开始时间、结束时间和总时长。后端调用
`src/kinematics/run_fr5_web_input_kinematics_experiment_sync_ready.py` 生成 8 ms 轨迹，再由它调用
`src/kinematics/run_kinematics_experiment_sync_ready.py` 输出理论结果。理论速度和加速度由 `fr5lab` 的基点法解析计算，
加速度题取理论 CSV 中的解析加速度，题目附带各关节角速度和角加速度。

## 关节软限位

页面本身没有单独的检查入口。以下三处会做软限位检查：

- `run_fr5_web_input_kinematics_experiment_sync_ready.py`（经 `fr5lab.trajectory`）：检查初始姿态、时间参数和角速度，生成整条轨迹后再逐行检查。
- `run_kinematics_experiment_sync_ready.py`：检查轨迹起点、终点和每一行。
- `src/robot/move_to_joint_angle.py`：实机 MoveJ 到起点前检查目标角度。

软限位的数值见 [实机控制依赖与配置说明](../hardware/实机控制依赖与配置说明.md) 第 3 节。

8090–8093 时期的版本记录、变更日志和原开发机说明已删除，需要时从 git 历史（tag `pre-restructure-20261216` 之前的提交）查看。
