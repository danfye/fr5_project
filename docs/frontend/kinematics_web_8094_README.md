# 8094 运动学实验页面

8094 是当前维护的实验页面，对应实验二（运动学）：输入关节运动，得到理论结果、虚拟仿真画面和对比图，回答 J4 的位置、速度、加速度题；
在连接机械臂的主机上开启后，还可以从页面发起完整实机实验。代码在 `src/web/`，页面由 `src/web/app.py` 直接提供（2026-12-19 起，不再经过适配器）。

启动：在仓库根目录执行 `scripts/start_web.sh`（停止用 `scripts/stop_web.sh`），然后访问 <http://127.0.0.1:8094/>。
也可以用启动器 `python3 src/launcher/fr5_launcher.py start` 或 systemd 用户服务，见 [fr5_launcher](../tools/fr5_launcher.md)。

[运行手册](../sim_render/本机运行与复现手册.md) · [仿真现状与已知问题](../sim_render/README.md) ·
[审查结果及加速度题说明](../sim_render/项目审查报告_20261215.md) · [重构计划](../planning/正式研究准备_重构计划.md)

## 文件结构

- `app.py`：入口，只调用 `fr5web.server.main()`。
- `fr5web/`：服务端包。下表按依赖顺序排列，每个模块只从排在它前面的模块导入。
- `templates/index.html`：页面结构，含服务端填入的占位符（引擎标题、实机选项）。
- `static/app.js`、`static/styles.css`：前端交互和样式；`assets/sjtu_logo.png`：页面标志。

| 模块 | 内容 |
| --- | --- |
| `config` | 路径、环境变量、引擎选择（`FR5_SIM_ENGINE`）与标题、答题阈值和绘图样式等常量 |
| `runs` | 当前的仿真、理论、同步三类任务，输出目录的查找，理论与仿真的关联（`theory_link.json`） |
| `series` | 把理论、仿真、实测 CSV 读成时间序列，含 Chrono 坐标系到基坐标系的换算 |
| `plots` | matplotlib 对比图和观察图 |
| `outputs` | 一次理论任务的观察图集（`student_observation/`）和理论对比图集（`simulation_comparison/`） |
| `theory_check` | 位置、速度、加速度题的出题、判分和标注图 |
| `artifacts` | 按解锁状态列出页面可显示的图 |
| `simulation` | 虚拟仿真任务：参数检查、启动 `src/sim/simulate.py`、状态和实时速度 |
| `kinematics` | 理论（或实机）任务：构造 `fr5lab.experiments.kinematics.web_input` 命令、启动和停止、日志摘要、重启后的恢复 |
| `synchronized` | 同步实机任务：MoveJ 到起点，仿真出首帧后再放行实机轨迹 |
| `server` | HTTP 路由、页面占位符替换、服务入口 `main()` |

## 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `FR5_WEB_HOST` / `FR5_WEB_PORT` | `127.0.0.1` / `8094` | 监听地址 |
| `FR5_SIM_ENGINE` | `auto` | `auto` 在随仓库的 PyChrono 能导入时用 `chrono`，否则用 `preview`；指定 `chrono` 而不可用时服务启动即退出并说明原因 |
| `FR5_PYTHON` | `python3` | 启动脚本用的解释器；仿真子进程与服务用同一个 |
| `FR5_KINEMATICS_PYTHON` | 同服务 | 理论/实机任务和 MoveJ 子进程的解释器 |
| `FR5_ENABLE_REAL_ROBOT` | `0` | 设为 `1` 时页面提供“完整实机实验”，服务端才接受 `full` 和同步任务 |
| `FR5_MAX_ABS_JOINT_SPEED` | `1.0` | 服务端允许的关节角速度上限（rad/s） |

页面标题显示实际使用的引擎：`Chrono 8 运动学求解` 或 `基点法解析预览（未检测到 PyChrono）`。

## 页面使用的接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/`、`/static/<文件>`、`/assets/sjtu_logo.png` | 页面和静态资源 |
| GET | `/api/status` | 当前仿真任务的状态；没有任务时先恢复最新的理论结果及其关联仿真 |
| GET | `/api/log` | 仿真日志末尾 |
| GET | `/api/frame/<jobId>`、`/api/stream/<jobId>` | 最新一帧 JPEG、MJPEG 画面流 |
| GET | `/api/kinematics/status` | 理论/实机任务状态、日志摘要、图片列表、题目和解锁状态 |
| GET | `/api/kinematics/artifact/<jobId>/<相对路径>` | 理论任务输出目录中的文件 |
| POST | `/api/start`、`/api/stop` | 启动、停止虚拟仿真 |
| POST | `/api/kinematics/start`、`/api/kinematics/stop` | 启动、停止理论（或实机）任务；同步任务运行时 stop 停止同步任务 |
| POST | `/api/sync/start` | 同步实机任务（需要实机开关） |
| POST | `/api/theory/check` | 提交答案并判分 |

页面不调用的 `/api/velocity_plot`、`/api/velocity_csv`、`/api/acceleration_plot`、`/api/acceleration_csv`、`/api/kinematics_csv`
及状态中的对应字段已于 2026-12-19 删除，现在返回 404。接口行为由 `tests/test_web_contract.py` 固定。

## 一次理论计算

1. 页面先发 `POST /api/start` 启动虚拟仿真，得到仿真任务编号。
2. 无论仿真是否启动成功，页面都接着发 `POST /api/kinematics/start`（`mode=theory-only`），带上 `simulationJobId`（仿真启动失败时为空，理论照常计算，只是没有仿真曲线；P-3 已修复）。
   勾选“理论计算时同时用 Chrono 求解”时带 `chrono=true`，理论任务加 `--chrono`，误差表写入输出目录的 `comparison/`；这个选项只在 `chrono` 引擎下可用，也不能用于实机任务。
3. 服务端检查编号格式和仿真目录是否存在，把关联写进 `work/web_runs/<jobId>/theory_link.json`（理论任务编号和实验名前缀）。
   对比图和答题标注图只用这个仿真，不再取“最近一次”仿真（P-9 已修复）。
4. 服务重启后，状态接口恢复最新的理论结果（`metadata.txt` 中标有“已确认关节中心模型”的），再按 `theory_link.json` 找与它关联、
   已完成且未检测到碰撞（`invalid` 为假）的仿真；找不到就只显示理论。确认模型之前写出的结果不再迁移，恢复时忽略。

理论任务以 `python3 -m fr5lab.experiments.kinematics.web_input` 生成 8 ms 轨迹，再由它在同一进程里调用
`fr5lab.experiments.kinematics.run` 输出理论结果和数据记录表 `tables_4_2.md`（表 4.2-1～4.2-7）。理论速度和加速度由 `fr5lab` 的基点法解析计算，
加速度题取理论 CSV 中的解析加速度，题目附带各关节角速度和角加速度。

## 实机开关

- 默认关闭：页面没有“完整实机实验”选项，“跳过 MoveJ”和“我确认执行真实机械臂运动”两个复选框不可用并注明“（本服务未开启实机控制）”；
  服务端对 `full` 任务和 `/api/sync/start` 返回错误“本服务未开启实机控制……”。
- 在连接机械臂的主机上设置 `FR5_ENABLE_REAL_ROBOT=1` 并重启服务后，页面出现“完整实机实验”，仍需勾选确认。
  同步流程：`src/robot/move_to_joint_angle.py` MoveJ 到初始角 → 启动等待 ready 文件的实机任务（`run --mode full --wait-for-start-file`）
  → 启动虚拟仿真 → 仿真出首帧后写 ready 文件，实机轨迹开始；仿真 30 s 内没有首帧则停止实机任务。
- 控制器地址由 `FR5_ROBOT_IP` 或 `fr5lab.robot.config` 决定。运行前的检查见[实机控制依赖与配置说明](../hardware/实机控制依赖与配置说明.md)。
- 网页的同步实机流程尚未在实机上运行（2026-12-19）；命令行 `full` 模式已于 2026-12-17 在 sjtu01 跑通。

## 输出位置

| 目录（都在 `work/` 下，不入库） | 内容 |
| --- | --- |
| `web_runs/<jobId>/` | 虚拟仿真：`state.json`、`latest.jpg`、`kinematics.csv`、`joint_velocity.csv`、`joint_acceleration.csv`、`chrono.log`；chrono 引擎另有 `chrono_joint_centers.csv`；关联后另有 `theory_link.json` |
| `kinematics_results/<实验名>_<任务编号前 8 位>_<时间戳>/` | 理论（及实测）结果、数据记录表、`metadata.txt`，以及服务端生成的 `student_observation/`、`simulation_comparison/` 等图 |
| `kinematics_job_logs/<jobId>.log` | 理论/实机任务日志 |
| `sync_job_logs/` | 同步任务日志、MoveJ 日志和 ready 文件 |
| `fr5_web_input_trajectories/` | 网页输入生成的轨迹 `.txt`、`_rates.csv` 与元数据 |
| `logs/web_8094.log`、`logs/web_8094.pid` | `scripts/start_web.sh` 的服务日志和 PID |

## 关节软限位

页面本身没有单独的检查入口。网页服务先检查时间参数和角速度（`FR5_MAX_ABS_JOINT_SPEED`），以下三处做软限位检查：

- `fr5lab.experiments.kinematics.web_input`（经 `fr5lab.trajectory`）：检查初始姿态、时间参数和角速度，生成整条轨迹后再逐行检查。
- `fr5lab.experiments.kinematics.run`：检查轨迹起点、终点和每一行。
- `src/robot/move_to_joint_angle.py`：实机 MoveJ 到起点前检查目标角度。

软限位的数值见 [实机控制依赖与配置说明](../hardware/实机控制依赖与配置说明.md) 第 3 节。

8090–8093 时期的版本记录、变更日志和原开发机说明已删除，需要时从 git 历史（tag `pre-restructure-20261216` 之前的提交）查看。
