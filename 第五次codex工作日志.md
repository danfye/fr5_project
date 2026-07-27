# 第五次 Codex 工作日志

> 主文档：[机械臂控制规划日志.md](./机械臂控制规划日志.md)

## 基本信息
- 记录时间：2026-06-01
- 项目目录：`/home/fengyeshan/my_python_project`
- 本阶段重点：保留当前可用前端版本，创建开发版前端副本，修复 Chrono 仿真画面显示链路，补全前端相关 Markdown 文档。

## 工作边界
- `/home/fengyeshan/fr5_project` 仍然只作为只读参考，不修改其中任何文件。
- 当前稳定版前端保留在：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web`
- 后续开发版前端放在：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev`
- 后续继续改前端时，默认修改开发版 `kinematics_web_dev`，不要直接改稳定版。
- 只有用户明确要求合回稳定版时，才把开发版成果同步回 `kinematics_web`。

## 当前前端版本分工
- 稳定版地址：`http://127.0.0.1:8090/`
- 开发版地址：`http://127.0.0.1:8091/`
- 稳定版用于保留当前已经验证可用的状态。
- 开发版用于后续界面、新交互、新功能实验。
- 两个前端可以同时打开，但不建议同时启动 Chrono 仿真任务，因为它们共用 `:104 / 5901` 显示服务。

## 稳定版当前保留的功能
- 页面包含 `Chrono 仿真` 和 `运动学实验` 两个入口。
- 默认六关节角速度为 `0`。
- 按钮加减已使用更正常的步长，并通过数字归一化避免长小数尾巴。
- 总时长等输入项通过按钮调整时不再出现异常小数跳变。
- 速度文案统一为 `关节末端线速度`。
- 运动学结果区有 `清空当前显示` 按钮；该按钮只清除页面显示，不删除结果文件夹中的图片。
- 运动学结果展示已过滤，只显示关节中心总速度对比图和 J1-J6 速度分量对比相关图片。
- Chrono 仿真预览区保留 SJTU logo 叠层。

## 仿真画面修复记录
- 之前仿真无画面的主要原因是后端 Chrono 使用的 `DISPLAY` 与实际 x11vnc/noVNC 显示服务不一致。
- 当前统一使用：

```bash
FR5_CHRONO_DISPLAY=:104
FR5_VNC_PORT=5901
```

- `start_kinematics_web.sh` 已在启动后端时传入上述环境变量。
- `start_viewer_services.sh` 已按 FR5 启动方式增强，会检查 X socket 并复用或启动 `:104 / 5901` 的 Xvfb/x11vnc。
- `stop_kinematics_web.sh` 只清理当前工程目录下的 `python3 app.py`，避免误杀 `fr5_project` 的服务。
- 已用 2 秒短仿真验证：`returnCode: 0`、`latestFrame: true`、`frame_index: 40`。
- 已验证预览帧、速度图和 SJTU logo 都能正常访问。

## 2026-06-04 补充记录：理论/虚拟仿真偏差排查

用户反馈理论和虚拟仿真曲线存在明显差异，并怀疑 Chrono 坐标系或角度存在偏差。

本轮排查结论：

- 旧输出目录中的 `simulation_comparison/metadata.txt` 仍可能显示 `2026-06-03_chrono_yz_swap_j3sign_v2`，这属于历史对比结果。
- 当前 8091 代码已经使用 `SIMULATION_COMPARISON_VERSION = "2026-06-04_chrono_cad_face_model_v5"`。
- 新理论模型基于 `calculate_fr5_joint_centers_chrono_cad.py`，与 Chrono web-control 的 cad-face 关节种子和 J3 符号约定一致。
- Chrono 点/向量字段现在使用完整的 DH-to-Chrono 逆坐标变换，不再只做简单 Y/Z 交换。
- 使用最近一次理论 CSV 与 Chrono `kinematics.csv` 做近似动态校验，最大关节角差约 `0.044 deg`，最大关节中心差约 `0.64 mm`，首帧关节中心残差为零量级。

本轮小修正：

- `run_kinematics_experiment_sync_ready.py` 的理论/实际对比元数据写入已改为使用 `compare_theoretical_actual_kinematics_chrono_cad.py`，避免 8091 同步 ready 链路继续写旧的“草稿模型”说明。

注意：

- 如果页面仍显示明显差异，优先确认是否在查看旧输出目录或浏览器缓存下的旧图。
- 新运行结果应以 `2026-06-04_chrono_cad_face_model_v5` metadata 为准。

## 开发版创建记录
- 已从稳定版复制出 `kinematics_web_dev`。
- 复制时排除了运行产物和缓存：
  - `logs/`
  - `web_runs/`
  - `kinematics_results/`
  - `kinematics_job_logs/`
  - `__pycache__/`
- 开发版默认端口已改为 `8091`。
- 开发版启动/停止脚本中的绝对路径已改为 `kinematics_web_dev`。
- 已启动并验证开发版 8091 服务。
- 已确认 8090 稳定版和 8091 开发版可以同时监听。

## 本阶段修改过的前端脚本
- `frontend_kinematics_work/kinematics_web/start_kinematics_web.sh`
- `frontend_kinematics_work/kinematics_web/start_viewer_services.sh`
- `frontend_kinematics_work/kinematics_web/stop_kinematics_web.sh`
- `frontend_kinematics_work/kinematics_web/stop_viewer_services.sh`
- `frontend_kinematics_work/kinematics_web_dev/start_kinematics_web.sh`
- `frontend_kinematics_work/kinematics_web_dev/start_viewer_services.sh`
- `frontend_kinematics_work/kinematics_web_dev/stop_kinematics_web.sh`
- `frontend_kinematics_work/kinematics_web_dev/stop_viewer_services.sh`
- `frontend_kinematics_work/kinematics_web_dev/app.py`

## 本阶段新增或更新的 Markdown
- 新增 `frontend_kinematics_work/frontend_version_record.md`，集中记录稳定版/开发版分工、端口、仿真画面修复和后续注意事项。
- 更新 `frontend_kinematics_work/kinematics_web/README.md`，标记为稳定版说明。
- 更新 `frontend_kinematics_work/kinematics_web_dev/README.md`，标记为开发版说明。
- 更新 `frontend_kinematics_work/fr5_frontend_readonly_analysis.md`，补充当前本地前端分支状态。
- 更新根目录 `README.md`，加入前端入口。
- 更新 `脚本功能说明.md`，加入前端相关目录与脚本说明。
- 更新 `机械臂控制规划日志.md`，加入稳定版/开发版更新记录。
- 更新 `第四次codex工作日志.md`，追加后续补充记录。

## 验证记录
- 稳定版 `app.py` 通过 `python3 -m py_compile app.py`。
- 稳定版 `static/app.js` 通过 `node --check static/app.js`。
- 稳定版 4 个启动/停止脚本通过 `bash -n`。
- 开发版 `app.py` 通过 `python3 -m py_compile app.py`。
- 开发版 `static/app.js` 通过 `node --check static/app.js`。
- 开发版 4 个启动/停止脚本通过 `bash -n`。
- 稳定版监听：`*:8090`。
- 开发版监听：`*:8091`。
- VNC 显示服务监听：`127.0.0.1:5901`，进程为 `x11vnc -display :104`。

## 后续建议
- 后续前端修改默认进入 `kinematics_web_dev`。
- 如果开发版改到满意，再按需把变更合回稳定版。
- 合回前应至少执行：

```bash
python3 -m py_compile app.py
node --check static/app.js
bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh
```

- 继续保持 `/home/fengyeshan/fr5_project` 只读。
- 未连接真实机械臂时，运动学实验默认使用 `只生成理论结果`，不要执行完整实机实验。

## 8091 开发版新增需求记录（2026-06-01）

用户提出下一阶段希望修改 8091 开发版前端：

- 把 Chrono 仿真的运动输入和真实机械臂控制/运动学实验的运动输入合并为同一套主要输入。
- 共用输入包括初始关节角、六关节角速度、每关节开始时间、每关节结束时间和总时长。
- 仿真特有参数继续保留，例如画面刷新率、状态保存间隔、仿真步长、碰撞安全间隙等。
- 实机/运动学特有参数继续保留，例如执行模式、全局速度百分比、起点移动速度、跳过起点移动、真实机械臂确认等。
- 希望流程支持先把真实机械臂移动到初始关节角。
- 然后启动仿真准备。
- 当仿真准备完成并开始输出画面时，同步启动真实机械臂运动。

实现注意事项：

- 不要用固定 sleep 代替仿真 ready 判据。
- ready 判据应来自后端可靠状态，例如首帧生成、`latestFrame=true` 或状态文件可读。
- 如果仿真准备失败、首帧超时、碰撞检查失败或参数校验失败，禁止启动真实机械臂。
- 涉及真实机械臂运动时必须保留安全确认；未连接真实机械臂时只允许理论/仿真流程。

## 8091 开发版实现记录（2026-06-01）

已开始实现上述需求，当前完成第一版：

- 左侧页面新增 `共用运动输入`，统一输入初始关节角、角速度、开始时间、结束时间和总时长。
- `Chrono 仿真` 页签移除重复运动输入，只保留仿真专用参数。
- `运动学实验` 页签移除重复运动输入，只保留运动学/实机专用参数。
- 普通 `开始仿真` 和普通 `开始运动学任务` 都从共用输入读取参数。
- 新增 `仿真 ready 后同步实机` 按钮。
- 后端新增 `/api/sync/start`，用于同步任务编排。
- 同步流程为：MoveJ 到共用初始角；启动运动学 full 任务并让其在 ServoJ 前等待闸门文件；启动 Chrono；检测到首帧 ready 后写入闸门文件释放真实轨迹运动。
- `run_kinematics_experiment.py` 新增 `--wait-for-start-file` 和 `--wait-timeout` 参数。
- `run_fr5_web_input_kinematics_experiment.py` 会把上述等待参数继续传给集合脚本。
- `move_to_joint_angle.py` 新增 `--target`、`--robot-ip`、`--speed` 命令行参数。

验证结果：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `run_kinematics_experiment.py`、`run_fr5_web_input_kinematics_experiment.py`、`move_to_joint_angle.py` 语法检查通过。
- 8091 已重启并正常监听。
- 8090 保持关闭。
- 普通 theory-only 运动学任务完成，返回码 `0`。
- 普通 2 秒 Chrono 仿真完成，`returnCode: 0`、`latestFrame: true`、`frame_index: 40`。
- 同步实机接口在未勾选真实机械臂确认时会拒绝启动。

未执行真实机械臂同步运动验证；后续连接实机后必须先低速、小幅度测试。

## 补充记录：关节角度合理性查询

用户询问是否有“关节角度是否合理”的查询。当前结论如下：

- 有后端校验，但暂时没有前端独立查询按钮。
- `generate_joint_trajectory_sync_trapezoid.py` 中记录 FR5 六关节软限位，并会检查轨迹每一行是否越界。
- `move_to_joint_angle.py` 在真实机械臂 MoveJ 到初始角度前，会检查目标角度是否越界。
- `run_fr5_web_input_kinematics_experiment.py` 会检查初始姿态、时间参数、速度参数，并在轨迹生成后再次检查整条轨迹。
- 当前 8091 前端只做基础范围检查，仿真侧主要按 `jointLimitDeg` 粗略判断，不是逐关节真实软限位查询。

当前记录的 FR5 软限位：

```text
J1: -175 deg ~ 175 deg
J2: -265 deg ~ 85 deg
J3: -160 deg ~ 160 deg
J4: -265 deg ~ 85 deg
J5: -175 deg ~ 175 deg
J6: -175 deg ~ 175 deg
```

后续建议在 8091 前端增加一个“检查关节角度”按钮或自动检查区域，在启动仿真、运动学任务和同步实机前统一检查初始角、预计终点角和整条轨迹，并明确提示具体越界关节、当前值和允许范围。

## 补充记录：本轮文档更新

本轮按照用户要求，把“关节角度是否合理的查询/校验”记录进前端相关 `.md` 文档。

已更新文档：

- `frontend_kinematics_work/kinematics_web_dev/README.md`
- `frontend_kinematics_work/frontend_version_record.md`
- `第五次codex工作日志.md`
- `机械臂控制规划日志.md`

记录内容：

- 当前后端已有 FR5 关节角度软限位校验。
- 当前 8091 前端还没有独立的“检查关节角度”按钮或逐关节提示面板。
- 记录了当前使用的 FR5 六关节软限位。
- 记录了后续建议：在 8091 前端增加角度合理性检查入口，检查初始角、预计终点角和整条轨迹；若失败，需要提示具体关节、当前值和允许范围，并阻止同步实机流程继续执行。

本轮没有修改前端代码、后端代码或启动服务状态。

## 补充记录：同步 ready 后实际对比图时间偏差修复

用户反馈：同步实机流程生成的理论/实际结果对比图存在明显时间差异，怀疑原因是实机任务需要等待 Chrono 仿真 ready。

排查结论：

- 当前同步流程中，实机运动学任务会先启动，并在 ServoJ 轨迹开始前等待 ready 闸门文件。
- 原 `run_kinematics_experiment.py` 的实际关节角采集器在等待 ready 文件之前启动。
- 对比图生成时会把实际数据第一帧时间平移为 `0 s`，因此等待 Chrono ready 的静止时间也被包含在实际曲线开头。
- 这会导致理论曲线从轨迹运动开始计时，而实际曲线从等待 ready 开始计时，进而出现明显时间偏差。

按用户要求，本轮没有修改原 `run_kinematics_experiment.py`，而是采用保留原脚本、新建同步 ready 专用副本的方案。

新增脚本：

- `run_kinematics_experiment_sync_ready.py`
- `run_fr5_web_input_kinematics_experiment_sync_ready.py`

新增脚本的关键变化：

- `run_kinematics_experiment_sync_ready.py` 中，先执行 `wait_for_start_file(config)` 等待仿真 ready。
- 收到 ready 后，再启动 `ActualJointCollector` 采集实际关节角。
- 随后启动 `ServoMoveStart` 并发送 ServoJ 轨迹。
- 这样实际数据时间零点更接近真实轨迹开始，避免把等待仿真 ready 的静止段画进对比图开头。

8091 开发版调用链变更：

- 仅修改 `frontend_kinematics_work/kinematics_web_dev/app.py`。
- 8091 现在调用 `run_fr5_web_input_kinematics_experiment_sync_ready.py`。
- 该脚本再调用 `run_kinematics_experiment_sync_ready.py`。
- 8090 稳定版仍调用原 `run_fr5_web_input_kinematics_experiment.py` 和原 `run_kinematics_experiment.py`。

验证记录：

- `python3 -m py_compile run_kinematics_experiment_sync_ready.py run_fr5_web_input_kinematics_experiment_sync_ready.py frontend_kinematics_work/kinematics_web_dev/app.py` 通过。
- 已重启 8091 开发版并确认 `http://127.0.0.1:8091/` 可访问。
- 随后按用户要求关闭了 8091 开发版。

未完成验证：

- 尚未重新执行一次真实机械臂同步实验验证新对比图。
- 下一次连接实机后，应在 8091 开发版中再次执行低速、小幅度同步任务，重点检查实际 CSV 的时间范围和对比图是否仍存在 ready 等待导致的前置静止段。

## 补充记录：8091 简单 UI 清理第一轮（2026-06-02）

按用户要求，先完成简单界面清理，仅修改 8091 开发版：

- `Chrono 仿真` 改名为 `虚拟仿真`。
- `运动学实验` 改名为 `实际实验`。
- `开始仿真`、`停止仿真` 改为 `开始虚拟仿真`、`停止虚拟仿真`。
- `开始运动学任务`、`停止运动学任务` 改为 `开始实际实验`、`停止实际实验`。
- 从实际实验面板删除以下前端输入：
  - `相对关节限位`
  - `全局速度`
  - `起点移动速度`
  - `平滑窗口`
- 上述参数没有从后端链路删除，而是在 `static/app.js` 中保留默认值：
  - `jointLimitDeg = 180`
  - `globalSpeed = 100`
  - `moveToStartSpeed = 100`
  - `smoothWindow = 15`
- 保留 `启动平滑时间`、执行模式、跳过 MoveJ、真实机械臂确认等输入。
- 8090 稳定版未修改。

修改文件：

- `frontend_kinematics_work/kinematics_web_dev/templates/index.html`
- `frontend_kinematics_work/kinematics_web_dev/static/app.js`

验证记录：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 已确认 `http://127.0.0.1:8091/` 可访问。

注意：

- 浏览器中如仍看到旧页面，需要刷新 8091 页面。
- 全局速度默认已改为 `100%`，但真实机械臂执行仍必须保留确认勾选和安全检查。

## 补充记录：8091 单开始实验入口（2026-06-02）

按用户要求，进一步调整 8091 开发版前端：

- 不再用页签把 `虚拟仿真` 和 `实际实验` 分开。
- 删除 `虚拟仿真` / `实际实验` 切换按钮。
- 虚拟仿真专用参数和实际实验专用参数现在在同一个界面中显示。
- 虚拟仿真专用参数前增加 `虚拟仿真参数` 标题，用于区分参数归属。
- 实际实验专用参数前增加 `实际实验参数` 标题。
- 页面只保留一个主按钮：`开始实验`。
- 页面只保留一个停止按钮：`停止实验`。

当前 `开始实验` 的行为：

- 如果执行模式是 `只生成理论结果`：
  - 启动虚拟仿真。
  - 同时启动 theory-only 运动学结果生成。
  - 不执行真实机械臂运动。
- 如果执行模式是 `完整实际实验`：
  - 复用原 `仿真 ready 后同步实机` 流程。
  - 即先 MoveJ 到初始角，再启动虚拟仿真，等首帧 ready 后释放真实轨迹运动。
  - 仍要求真实机械臂确认。

修改文件：

- `frontend_kinematics_work/kinematics_web_dev/templates/index.html`
- `frontend_kinematics_work/kinematics_web_dev/static/app.js`

验证记录：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 已确认 `http://127.0.0.1:8091/` 可访问。

未做内容：

- 尚未实现三曲线对比图。
- 尚未改后端 API，仅调整前端编排逻辑。

## 补充记录：8091 同步 FR5 最新运动学 CSV 与三曲线后处理（2026-06-02）

按用户要求，只读取 `/home/fengyeshan/fr5_project` 的最新修改作为参考，不修改该目录；实际改动仍限制在 8091 开发版：

- `frontend_kinematics_work/kinematics_web_dev/app.py`
- `frontend_kinematics_work/kinematics_web_dev/templates/index.html`
- `frontend_kinematics_work/kinematics_web_dev/static/app.js`
- `frontend_kinematics_work/kinematics_web_dev/static/styles.css`

同步到 8091 的 FR5 最新内容：

- 后端状态新增 `kinematicsCsv` 和 `kinematicsCsvUrl`。
- 新增下载接口 `/api/kinematics_csv/<job_id>`，用于下载虚拟仿真输出的 `web_runs/<job_id>/kinematics.csv`。
- 前端结果区新增 `下载虚拟仿真运动学 CSV`。
- 关节末端速度显示优先读取 `joint_endpoint_speeds_mm_s`。
- 旧的 `joint_endpoint_speeds_m_s` 仍兼容，前端会自动乘以 1000 后显示。
- `joint_velocity.csv` 曲线图优先读取 `J*_mm_s`，旧 `J*_m_s` 或旧 `J*` 字段会转换为 mm/s。
- 页面速度单位改为 `mm/s`。

本轮继续保留用户要求的统一入口：

- 页面只有一个主按钮 `开始实验`。
- `只生成理论结果` 模式：启动虚拟仿真 + theory-only 理论结果生成，不连接真实机械臂。
- `完整实际实验` 模式：调用 `/api/sync/start`，复用“虚拟仿真首帧 ready 后同步实机”的流程。
- 完整实际实验仍保留真实机械臂确认，不确认不会启动实机链路。

本轮删除/默认化的前端输入：

- 从页面移除 `关节限位` 输入，前端固定传 `jointLimitDeg = 180`。
- 从页面移除 `启动平滑时间` 输入，前端固定传 `speedRamp = 0.2`。
- 之前已默认化的 `globalSpeed = 100`、`moveToStartSpeed = 100`、`smoothWindow = 15` 保持不显示。

三曲线对比实现方式：

- 不修改原 `run_kinematics_experiment.py`。
- 不修改同步 ready 专用脚本。
- 在 8091 后端新增后处理逻辑：当完整实际实验已有 `theoretical_joint_centers.csv`、`actual_joint_centers_and_velocities.csv`，且当前虚拟仿真已有 `kinematics.csv` 时，自动生成：
  - `simulation_comparison/joint_angle_compare.png`
  - `simulation_comparison/joint_angle_velocity_compare.png`
  - `simulation_comparison/joint_center_speed_compare.png`
  - `simulation_comparison/joint_center_velocity_components_compare/J1-J6_velocity_components_compare.png`
- 新图包含理论曲线、虚拟仿真曲线、实际原始曲线、实际平滑曲线。
- 若当前任务只是 theory-only，没有实际 CSV，则继续显示理论图，不强行生成三曲线对比。

验证记录：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 使用 `/tmp/fr5_three_way_plot_check` 做后处理自测，成功生成 9 张三曲线 PNG。
- 已重启 8091，并确认 `http://127.0.0.1:8091/` 可访问。
- 已确认页面不再包含 `jointLimitDeg` 和 `kinematicsSpeedRamp` 输入。
- 已确认 `/api/status` 正常返回。
- 已执行一个 1 秒 theory-only smoke：
  - 虚拟仿真返回 `returnCode: 0`。
  - `/api/status` 返回 `kinematicsCsv: true` 和 `/api/kinematics_csv/<job_id>`。
  - 下载接口返回 FR5 新长表字段，包括 `joint_velocity_norm_mm_s` 等。
  - theory-only 运动学任务返回 `returnCode: 0`，未连接真实机械臂。

注意：

- 三曲线最终需要下一次完整实际实验验证，因为只有 full 模式才会产生实际 CSV。
- 本轮没有修改 8090 稳定版。

## 补充记录：8091 新增角速度图、实时速度对照和日志精简（2026-06-03）

本轮继续只修改 8091 开发版 `frontend_kinematics_work/kinematics_web_dev`，稳定版 8090 和 `/home/fengyeshan/fr5_project` 未修改。

按用户新要求完成：

- 结果图新增 `simulation_comparison/link_absolute_angular_velocity_compare.png`，用于理论/虚拟仿真/实际力臂绝对角速度对比。
- 原有 `simulation_comparison/joint_angle_velocity_compare.png` 保持展示，用于关节角速度对比。
- 三方后处理现在会同时生成：
  - 关节角度对比
  - 关节角速度对比
  - 力臂绝对角速度对比
  - 关节中心总速度对比
  - J1-J6 关节中心速度分量对比
- 虚拟仿真画面下方速度区从单行改为三行：
  - 理论速度
  - 虚拟仿真速度
  - 实际速度
- 虚拟仿真速度继续读取实时状态 `joint_endpoint_speeds_mm_s`。
- 理论速度和实际速度读取对应 CSV 最新行；运行初期 CSV 尚未生成时显示 `-`。
- 实际实验反馈窗口默认只显示摘要日志，重点保留状态、起点/终点、限位、机械臂连接、ready/同步执行、异常信息。
- 完整原始日志移动到“详细日志”折叠区，避免默认窗口信息过多。
- 仿真 CSV 的 `absolute_omega_*` 字段改为可选读取；如果旧 CSV 没有这些字段，则使用关节角速度和草稿关节轴方向派生，避免整套对比图生成失败。

验证记录：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 使用 `/tmp/fr5_three_way_plot_check` 后处理烟测，成功生成 10 张 PNG 和 `metadata.txt`。

## 补充记录：8091 去掉仿真运行信息、修正理论速度取值和 theory-only 仿真曲线（2026-06-03）

本轮继续只修改 8091 开发版。

已完成：

- 右侧“仿真的运行信息”可见栏已删除，不再显示虚拟仿真日志框。
- 保留关节末端速度结果和虚拟仿真 CSV 下载入口。
- 关节速度对照中的理论值不再读取理论 CSV 最后一行，改为按当前虚拟仿真时间匹配最近一行，因此运动期间不会一直显示停止后的 `0`。
- theory-only 模式下，只要虚拟仿真 CSV 和理论 CSV 都已完成，也会生成“理论/虚拟仿真”两曲线对比图。
- full 模式下，如果实际 CSV 已生成，仍会生成“理论/虚拟仿真/实际”三方对比图。

验证记录：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 按 `2.0 s` 读取历史理论 CSV，得到非零理论速度；按 `10.0 s` 读取停止末尾，得到 0，符合预期。
- `/tmp/fr5_two_way_plot_check` 无实际 CSV 烟测成功生成 10 张 PNG 和 `metadata.txt`。
- 8091 已重启，页面和 `/api/status`、`/api/kinematics/status` 可访问。

## 补充记录：8091 Chrono Y/Z 坐标分量交换（2026-06-03）

用户指出 Chrono 中的 Z 轴和 Y 轴相对当前理论/实际坐标应当反过来处理。本轮继续只修改 8091 开发版后处理，不修改 `/home/fengyeshan/fr5_project`。

实现：

- 在读取 Chrono `kinematics.csv` 时，把仿真向量字段转换到理论/实际坐标系：
  - `x` 保持不变
  - `y` 使用 Chrono `z`
  - `z` 使用 Chrono `y`
- 转换作用于后处理读取到的仿真字段：
  - `joint_point_*`
  - `joint_velocity_*`
  - `absolute_omega_*`
- 速度范数和绝对角速度范数保持读取原始 norm 字段，数值不受 Y/Z 交换影响。
- 新增 `SIMULATION_COMPARISON_VERSION = 2026-06-03_chrono_yz_swap_v1`，让旧坐标生成的 `simulation_comparison/` 缓存自动重算。

验证：

- `python3 -m py_compile app.py` 通过。
- 样例 `kinematics.csv` 读取后确认 Y/Z 已交换。
- `/tmp/fr5_yz_swap_three_way` 三方后处理生成 10 张 PNG 和带版本号 metadata。
- `/tmp/fr5_yz_swap_two_way` 两方后处理生成 10 张 PNG 和带版本号 metadata。

## 补充记录：仿真/理论差距原因排查与 J3 符号修正（2026-06-03）

用户反馈仿真和理论差距较大。本轮检查最近两次 8091 theory-only 输出：

- `fr5_web_input_5d3d1944_20260603_210029`
- `fr5_web_input_915d1462_20260603_200102`

排查结论：

- 差距主要不是普通数值积分误差。
- 最新结果中 J3 仿真角度与理论角度符号相反：
  - 起点：仿真 `q3=-90°`，理论 `q3=+90°`
  - 因此未修正前关节角度图中 J3 会天然差约 `180°`
- 对 J3 取反后，最新结果在 `0 s`、`2 s`、结束时的 J3 角度差接近 `0°`。
- 关节中心位置/速度仍可能有差距，因为 Chrono CAD/JointSeed 模型与理论 DH/草稿运动学模型不是同一个坐标/轴定义；FR5 项目文档中已有 “Chrono model does not use official DH axes as same-name world axes” 的说明。

实现：

- `SIMULATION_COMPARISON_VERSION` 更新为 `2026-06-03_chrono_yz_swap_j3sign_v2`。
- 读取 Chrono `kinematics.csv` 时，对 J3 的 `q_deg` 和 `qd_deg_s` 取反后再进入对比图。
- 旧图缓存会因版本号变化自动重算。

验证：

- `python3 -m py_compile app.py` 通过。
- 最新结果修正后 J3 角度差：
  - `t=0`: `0°`
  - `t=2`: 约 `0.014°`
  - 结束时：`0°`
- `/tmp/fr5_j3sign_check` 后处理成功生成 10 张 PNG，metadata 版本为 `2026-06-03_chrono_yz_swap_j3sign_v2`。

## 补充记录：速度分量坐标映射复核（2026-06-04）

用户观察到速度分量图像像是 `x/y` 交换并同时取负后会和另一组曲线一致。本轮先核对数据和当前 8091 后端状态，未修改前端或坐标映射。

结论：

- 当前 8091 代码版本为 `2026-06-04_chrono_cad_face_model_v5`。
- 当前 Chrono 向量到理论/实际运动学坐标系的转换仍应为：
  - `x = -chrono_z`
  - `y = -chrono_x`
  - `z = chrono_y`
- 对旧结果 `fr5_web_input_963478ff_20260603_222605` 做数值对比时，当前 v5 映射整体速度分量 RMS 约 `2.51 mm/s`。
- 如果按用户视觉猜测改成 `x = -chrono_y, y = -chrono_x, z = chrono_z`，整体 RMS 约 `66.04 mm/s`，明显更差。
- 因此暂不把映射改成 `x/y` 交换取负；用户看到的现象更可能来自旧版图像/旧缓存。

重要发现：

- 2026-06-04 19:04 至 19:09 附近生成的几个最新 `simulation_comparison/metadata.txt` 仍显示旧版本 `2026-06-03_chrono_yz_swap_j3sign_v2`。
- 说明这些图还不是当前 v5 后端重新生成的结果，继续判断前应先从 8091 页面重新跑一次实验，并确认新 metadata 中版本为 `2026-06-04_chrono_cad_face_model_v5`。
- 8091 已重新启动，当前服务地址仍为 `http://127.0.0.1:8091/`。

## 补充记录：完整实验教学平台推荐方向（2026-07-04）

用户希望后续把当前 8091 从演示工具进一步发展为完整实验教学平台。本记录仅作为后续可修改方向，不代表已经实现。

推荐方向：

- 课堂交互设计：让学生完成“理解任务、设置参数、预测结果、运行理论/虚拟仿真、对比分析、必要时观察实机、提交报告”的完整实验闭环，而不是只观看 demo。
- 学生实验模式：隐藏输出目录、详细日志、CSV 下载、完整实际实验、真实机械臂确认等工程细节，只保留实验任务、必要参数、开始实验、结果图、误差指标和结论填写区。
- 教师/调试模式：保留 8091 当前完整控制能力，包括 theory-only、full、输出目录、详细日志、下载、metadata、真实机械臂确认和后处理状态。
- 实验模板系统：提供单关节运动、多关节同步运动、分时启动、启动平滑时间影响、理论/虚拟仿真误差观察、接近限位但安全、碰撞/不可实现参数观察等模板。
- 自动分析模块：计算理论/虚拟仿真的 RMS 误差、最大误差、最大误差时间点、最大误差关节、速度峰值；有实际实验时扩展为理论/虚拟仿真/实际三方指标。
- 实验报告生成：自动汇总实验名称、学生或小组名称、参数表、结果图、metadata、误差指标，以及学生填写的预测、观察、误差原因和实验结论。
- 教师实机控制：学生主要运行 theory-only 和虚拟仿真；完整实际实验由教师模式触发或二次授权，实机结果可回填到学生报告。
- 后续课堂管理：可进一步扩展小组列表、实验任务列表、提交状态和教师查看报告等功能。

建议实现路线：

- 第一阶段：学生模式 MVP，包括模式切换、实验模板、预测/结论填写区和 theory-only 结果展示。
- 第二阶段：自动误差指标，后端读取理论 CSV 和虚拟仿真 CSV 后生成定量分析结果。
- 第三阶段：报告系统，生成网页报告并保存学生填写内容，后续再考虑导出 Markdown/HTML/PDF。
- 第四阶段：教师实机控制，让教师选择安全参数执行 full 实际实验，并把实机结果回填到对应报告。
- 第五阶段：课堂管理，增加小组、任务、提交状态和报告查看。

## 补充记录：理论力学实验的理论计算验证模块设想（2026-07-04）

用户提出：由于本实验定位为理论力学实验，希望网站后续增加一个模块，让学生不是直接观看理论曲线，而是先根据运动学公式完成某个时间、某个点的速度计算。学生提交计算结果并通过验证后，再显示带理论曲线的对比图。

该想法可行，并且很适合把当前演示系统改造成理论力学实验教学平台。建议第一版不要让学生自由输入完整公式，因为公式解析、等价表达式判断和错误提示都比较复杂；更稳妥的方式是“公式或公式框架已给出，学生填参数、中间量或最终数值”。

推荐第一版交互：

- 新增模块名称可暂定为“理论计算验证”或“理论计算闯关”。
- 学生先设置参数并运行实验，但页面先不显示理论曲线，只显示虚拟仿真曲线，必要时也可显示实际曲线。
- 系统指定一个检查任务，例如：
  - 时间：`t = 3.00 s`
  - 目标点：`J3 关节中心`
  - 要求：计算该点速度大小，单位 `mm/s`
- 页面给出理论力学公式框架，例如：
  - `v_P = omega x r`
  - 或多关节速度叠加形式：`v_J3 = omega1 x r1 + omega2 x r2 + omega3 x r3`
- 学生输入自己的计算结果，例如“J3 关节中心速度大小 = ___ mm/s”。
- 点击“验证并显示理论曲线”。
- 后端读取理论 CSV 中对应时间点和对应关节的标准理论速度，与学生输入比较。
- 若误差在容许范围内，例如 `±5%` 或 `±2 mm/s`，则显示“计算通过”，并解锁理论曲线，使结果图从“不带理论曲线”切换为“理论/虚拟仿真/实际”对比。
- 若不通过，则不直接给标准答案，只给提示，例如：
  - 检查角速度单位是否正确。
  - 检查位置矢量方向。
  - 检查是否漏掉前一级关节贡献。
  - 检查速度单位是否为 `mm/s`。

技术实现建议：

- 当前系统已经生成 `theoretical_joint_centers.csv`，其中包含：
  - `time_s`
  - `J1_speed_mm_s` 到 `J6_speed_mm_s`
  - 关节中心位置和速度分量
- 第一版验证可以直接用理论 CSV 作为标准答案：
  - 前端提交检查时间、目标点和学生答案。
  - 后端读取理论 CSV。
  - 找到最接近该时间的行。
  - 取对应 `J*_speed_mm_s` 作为标准理论值。
  - 返回是否通过、学生误差和允许误差。
- 通过前，前端结果图隐藏理论曲线或只显示虚拟仿真/实际曲线。
- 通过后，再显示理论曲线和完整对比图。

可扩展的题型：

- 单关节速度计算：只动 J1，让学生用 `v = omega x r` 计算某个关节中心速度。
- 多关节叠加速度：J1/J2/J3 同时运动，让学生计算 J3 或 J4 关节中心速度，理解速度叠加。
- 启动平滑时间影响：改变启动平滑时间，让学生预测速度峰值和曲线形状变化。
- 同一时刻不同点速度比较：比较 J2、J3、J4 等关节中心速度，理解距转轴距离和多关节贡献。

后续分级实现路线：

- 第一档：公式固定，学生只填最终速度数值，系统检查答案并解锁理论曲线。
- 第二档：公式固定，学生填写中间量，例如角速度、位置矢量、叉乘结果、速度大小，系统逐步检查。
- 第三档：学生自由输入公式，系统解析并判断公式或结果。这一档复杂度最高，不建议第一版实现。

建议优先实现第一档：“固定公式 + 数值验证 + 解锁理论曲线”。这能最快把当前系统从“看 demo”转成“学生先计算、再验证、再对比分析”的理论力学实验流程。

## 补充记录：创建 8092 第二次大改试验版（2026-07-04）

用户提出：后续更改会比较大，希望开始 `8092`，并将 `8091` 作为第一次试验版保留。

本轮已执行：

- 从 `frontend_kinematics_work/kinematics_web_dev` 复制创建 `frontend_kinematics_work/kinematics_web_8092`。
- 复制时排除了 `logs/`、`web_runs/`、`kinematics_results/`、`kinematics_job_logs/`、`sync_job_logs/` 和 `__pycache__/` 等运行产物。
- 8092 后端默认端口改为 `8092`。
- 8092 启动/停止脚本中的工程路径改为 `kinematics_web_8092`。
- 8092 README 已标记为第二次大改试验版。
- 项目根 README 和 `frontend_version_record.md` 已更新版本分工。

当前版本分工：

- `8090`：稳定版。
- `8091`：第一次试验版，保留已有统一实验入口、ready 同步和三曲线对比状态。
- `8092`：第二次大改试验版，后续教学平台、学生模式、理论计算验证、报告系统等较大改动优先在这里实现。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 已在沙箱外启动 8092，`http://127.0.0.1:8092/` 可访问并返回 `200`。
- `/api/status` 可访问并返回空闲状态：`{"running": false, "jobId": null}`。

注意：

- 8092 仍与 8090/8091 共用 `:104 / 5901` 显示服务；多个页面可同时打开，但不建议同时启动 Chrono 仿真任务。
- 后续默认不要在 8091 上继续做大改，除非用户明确要求合回或修复第一次试验版。
