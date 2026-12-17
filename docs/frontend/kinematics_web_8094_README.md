# Kinematics Web 8094

## 当前入口（2026-12-16）

8094 是当前维护的实验页面，代码位于 `src/web/`（原 `frontend_kinematics_work/kinematics_web_8094/`）。从仓库根目录执行
`scripts/run_local.sh`，访问 <http://127.0.0.1:8094/>。`scripts/start_kinematics_web.sh` 也默认调用恢复版适配器。
运行产物（`web_runs/`、`kinematics_results/`、`kinematics_job_logs/`、`sync_job_logs/`、`logs/`）统一写到 `work/`。
虚拟实验使用解析运动学、Chrono 8 刚体位姿和 PyBullet 离屏渲染。恢复版仅开放理论和虚拟实验。

[运行手册](../sim_render/本机运行与复现手册.md) · [审查结果及加速度题说明](../sim_render/项目审查报告_20261215.md)

以下“历史版本记录”及之后各节保留原开发机时期的说明，其中路径是当时的目录。

## 历史版本记录

以下为原开发环境和旧版设计记录。原机路径、Docker/noVNC、实机同步和旧版运行步骤仅供追溯。

从 `../kinematics_web_8093` 复制出来的简洁页面排布试验版。8094 用于单独调整网页布局和结果图展示，暂不影响 8093。

当前版本分工：

- `8090`：稳定版，继续保留当前可用状态。
- `8091`：第一次试验版，保留为已有统一实验入口和三曲线对比的可回退版本。
- `8092`：第二次大改试验版，用于继续推进理论力学实验教学平台。
- `8093`：当前 release0 基线对应的加速度/同步实机实验版。
- `8094`：页面排布简化试验版，默认只展示两张 J4 分量结果图。

## 边界
- 不修改 `/home/fengyeshan/fr5_project`。
- 不直接修改稳定版 `/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web`，除非明确要合回稳定版。
- 不直接修改第一次试验版 `/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev`，除非明确要从 8093 合回。
- Chrono 可执行文件和库从 `/home/fengyeshan/fr5_project` 只读使用。
- 新服务的运行结果写入本目录下的 `web_runs/`、`kinematics_results/` 和 `logs/`。
- 默认端口：`8094`，避免占用 8093 基线版本。
- 启动脚本使用 `FR5_CHRONO_DISPLAY=:104` 和 `FR5_VNC_PORT=5901`，复用或启动 noVNC 仿真画面服务。
- 如果 `/home/fengyeshan/fr5_project` 后续有修改，用户要求同步时，只同步原 FR5 仿真相关部分；必须保留本目录新增的运动学实验页面、API、脚本调用和结果展示。
- 永远不能修改 `/home/fengyeshan/fr5_project` 中的任何文件。

## 文件结构
- `templates/index.html`：页面结构。
- `static/styles.css`：页面样式。
- `static/app.js`：前端交互和 API 调用。
- `app.py`：后端 HTTP 服务、仿真 API、运动学 API、noVNC 代理。
- `trajectory_to_fr5_web_control.py`：把运动学 `trajectory.txt` 近似转换为 FR5 Chrono 网页仿真当前接受的恒速参数。
- `index_before_split.html`：拆分前的单文件页面备份，不参与服务。

## 运动学输入方式

实际实验页现在使用 FR5 前端风格输入：初始关节角、六关节角速度、开始时间、结束时间和总时长。后端会调用 `/home/fengyeshan/my_python_project/run_fr5_web_input_kinematics_experiment_sync_ready.py` 先生成 8ms 轨迹，再调用同步 ready 专用集合脚本输出理论结果；选择完整实际实验时才会进入机械臂执行和理论/实际/虚拟仿真对比流程。

## FR5 仿真同步

已同步 `/home/fengyeshan/fr5_project` 的仿真前端更新：仿真输入包含 `initialAngles`，后端会把它传给虚拟仿真程序的 `--initial-angles-deg`；仿真预览使用 `latest.jpg` 和 `/api/stream/<job_id>` 轻量帧流；速度面板优先显示 `joint_endpoint_speeds_mm_s` 关节端点线速度。

2026-06-02 已同步 FR5 最新运动学 CSV 输出：

- 后端状态新增 `kinematicsCsv` 和 `kinematicsCsvUrl`。
- 新增下载接口 `/api/kinematics_csv/<job_id>`。
- 前端新增 `下载虚拟仿真运动学 CSV`。
- `joint_velocity.csv` 图和实时速度统一显示为 `mm/s`。

## 8093 加速度模块

2026-07-09 新增 8093 加速度模块：

- 后端读取虚拟仿真输出的 `joint_acceleration.csv`。
- 后端新增 `joint_acceleration.png` 曲线生成。
- 后端新增 `/api/acceleration_plot/<job_id>` 和 `/api/acceleration_csv/<job_id>`。
- 前端新增独立的“虚拟仿真速度结果”区域。
- 前端新增独立的“虚拟仿真加速度结果”区域。
- 前端新增“下载虚拟仿真加速度 CSV”入口。
- 为节省界面空间，实时状态区不显示“关节加速度对照”；加速度只在结果区显示曲线和 CSV 下载。

注意：当前结果区中的关节中心位置、速度和加速度已切换到已确认关节中心点。虚拟仿真曲线优先使用 `kinematics.csv` 中 Chrono 直接输出的 `joint_point_*`、`joint_velocity_*`、`joint_acceleration_*` 字段；旧 CSV 缺少这些字段时才按关节角和已确认中心点模型回退重算。

## 下一阶段开发目标

后续大改开发只在本目录进行，不直接修改稳定版 `../kinematics_web` 或第一次试验版 `../kinematics_web_dev`。

### 统一仿真和实机输入

需要把虚拟仿真的主要运动输入和真实机械臂控制/实际实验的主要输入合并成同一套输入，避免用户重复填写。

共用输入应包括：

- 初始关节角 `J1-J6`
- 六关节角速度 `J1-J6`
- 每个关节开始时间 `J1-J6`
- 每个关节结束时间 `J1-J6`
- 总时长

仍然要保留各自特有参数：

- 仿真专用：画面刷新率、状态保存间隔、仿真步长、碰撞安全间隙等。
- 实机/实际实验专用：执行模式、跳过起点移动、真实机械臂确认等。全局速度、起点移动速度、平滑窗口等参数使用默认值，不在页面显示。

### 仿真 ready 后同步真实机械臂运动

目标流程：

1. 先控制真实机械臂移动到共用输入中的初始关节角。
2. 启动虚拟仿真准备。
3. 后端确认仿真已经准备完成并开始输出画面后，同步启动真实机械臂运动。

实现时不能用固定 sleep 代替 ready 信号；应使用可靠判据，例如首帧生成、`latestFrame=true`、状态文件可读等。若仿真准备失败、首帧超时、参数校验失败或碰撞检查失败，必须禁止真实机械臂开始运动。

真实机械臂运动仍必须保留安全确认；未连接真实机械臂时只能执行理论/仿真流程。

## 当前实现状态

2026-06-02 当前实现状态：

- 页面新增 `共用运动输入`，由仿真和运动学/实机共用。
- 页面不再使用 `虚拟仿真` / `实际实验` 页签切换。
- 虚拟仿真参数和实际实验参数显示在同一个界面中。
- 主按钮统一为 `开始实验`，停止按钮统一为 `停止实验`。
- theory-only 模式会启动虚拟仿真和理论结果生成，不连接真实机械臂。
- full 模式调用 `/api/sync/start`，用于编排 MoveJ 到初始角、实际实验 full 任务等待闸门、虚拟仿真首帧 ready 后释放实机轨迹。
- 底层运动学集合脚本支持 `--wait-for-start-file`，用于 ServoJ 开始前等待仿真 ready 信号。
- `move_to_joint_angle.py` 支持命令行目标角度，便于后端先移动到初始角。
- 完整实际实验结果可用时，后端会用虚拟仿真 `kinematics.csv` 生成 `simulation_comparison/` 三曲线图。

已验证 1 秒 theory-only smoke 和虚拟仿真 `kinematics.csv` 下载接口。同步实机流程仍需下一次连接真实机械臂后验证。

## 已确认关节中心对比状态

2026-07-21 开始，8093 的理论/虚拟仿真/实际对比链路已切到已确认关节中心模型。关节中心定义为关节旋转轴和连杆结构中心线交点；J3 内部符号约定继续与 Chrono web-control 保持一致。

关键文件：

- `/home/fengyeshan/my_python_project/calculate_fr5_joint_centers_chrono_cad.py`
- `/home/fengyeshan/my_python_project/run_joint_trajectory_with_actual_kinematics_chrono_cad.py`
- `/home/fengyeshan/my_python_project/compare_theoretical_actual_kinematics_chrono_cad.py`
- `/home/fengyeshan/my_python_project/run_kinematics_experiment_sync_ready.py`

当前对比版本号：

```text
2026-07-21_direct_chrono_joint_fields_v9
```

该版本使用已确认的 J1-J6 零位关节中心、原有旋转轴方向、J3 内部符号约定，以及 DH-to-Chrono 逆坐标变换。虚拟仿真位置/速度/加速度优先读取 Chrono 直接输出字段，避免由网页端二次差分引入速度和加速度噪声。旧输出目录里如果看到 `2026-06-04_chrono_cad_face_model_v7_no_actual_acceleration` 或更早版本，应视为历史结果，不要用来判断当前模型差异。

最近一次离线动态校验结果：使用最新虚拟仿真 `web_runs/5ef5e0c1bd854f33bb05dbb72e6e1909/kinematics.csv` 检查，J2 首帧转换为 `(0, -138, 152)` mm，J4 速度最大值读取为 Chrono 直接输出的 `28.460 mm/s`。

## 版本来源

2026-07-04 从第一次试验版 `../kinematics_web_dev` 复制创建本目录。复制时没有带入 8091 的运行产物：

- `logs/`
- `web_runs/`
- `kinematics_results/`
- `kinematics_job_logs/`
- `sync_job_logs/`
- `__pycache__/`

本版本已调整默认端口为 `8093`，启动/停止脚本中的工程路径也已改为本目录。

更多版本分工记录见：

```text
/home/fengyeshan/my_python_project/frontend_kinematics_work/frontend_version_record.md
```

## 仿真适配脚本

`trajectory_to_fr5_web_control.py` 不修改 `fr5_project`，只读取运动学轨迹并输出 FR5 网页仿真参数：

```bash
python3 src/web/trajectory_to_fr5_web_control.py work/kinematics_results/<实验目录>/trajectory.txt
```

当前 FR5 网页仿真接口接受每个关节一个角速度、开始时间、结束时间和初始关节角。因此该脚本仍是恒速近似适配，不是完整逐点轨迹复现。

## 关节角度合理性检查

当前项目里已经有后端关节角度限位校验，但本前端还没有独立的“检查关节角度是否合理”按钮或查询面板。

已存在的校验主要分布在：

- `generate_joint_trajectory_sync_trapezoid.py`：定义 FR5 六关节软限位，并检查生成轨迹的每一行是否越界。
- `move_to_joint_angle.py`：真实机械臂 MoveJ 到初始角度前，会先检查目标角度是否越过软限位。
- `run_fr5_web_input_kinematics_experiment.py`：会检查初始姿态、时间参数、角速度，并在生成整条轨迹后再次检查轨迹是否越界。

当前记录的 FR5 关节软限位：

```text
J1: -175 deg ~ 175 deg
J2: -265 deg ~ 85 deg
J3: -160 deg ~ 160 deg
J4: -265 deg ~ 85 deg
J5: -175 deg ~ 175 deg
J6: -175 deg ~ 175 deg
```

后续建议在 8093 前端增加一个显式检查入口，例如“检查关节角度”按钮或自动状态区。检查内容应包括初始角度是否越界、按当前速度/时间推算出的终点角度是否越界、整条 8ms 轨迹是否越界，并在启动仿真、运动学任务或同步实机前给出具体 J 几、当前值和允许范围。

## 启动

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093
./start_kinematics_web.sh
```

浏览器打开：

```text
http://127.0.0.1:8093/
```

第一次试验版保留在：

```text
http://127.0.0.1:8091/
```

稳定版仍在：

```text
http://127.0.0.1:8090/
```

两个前端可以同时打开，但不建议同时启动 Chrono 仿真任务，因为它们共用 `:104 / 5901` 显示服务。

## 停止

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093
./stop_kinematics_web.sh
```
