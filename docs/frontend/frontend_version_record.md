# FR5 运动学前端版本记录

> 2026-12-16 说明：本文件是历史记录。当前只维护 8094，代码在 `src/web/`，启停脚本在 `scripts/`；8090–8093、dev 和 fr5_reference 副本已从工作树移除，可用 `git show pre-restructure-20261216:frontend_kinematics_work/<目录>/<文件>` 或 `git checkout pre-restructure-20261216 -- frontend_kinematics_work/<目录>` 找回。

记录时间：2026-06-01

## 当前目录分工

- 稳定版：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web`
- 稳定版地址：`http://127.0.0.1:8090/`
- 第一次试验版：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev`
- 第一次试验版地址：`http://127.0.0.1:8091/`
- 第二次大改试验版：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8092`
- 第二次大改试验版地址：`http://127.0.0.1:8092/`
- 加速度模块试验版：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093`
- 加速度模块试验版地址：`http://127.0.0.1:8093/`
- 只读参考工程：`/home/fengyeshan/fr5_project`

后续教学平台、学生模式、理论计算验证、报告系统等较大改动默认修改 `kinematics_web_8092`。`kinematics_web_8093` 用于观察虚拟仿真加速度模块接入效果。`kinematics_web_dev` 作为第一次试验版保留，`kinematics_web` 作为当前可用稳定版保留；除非明确要求合回，不直接改动前两个保留版本。

## 当前稳定版状态

`kinematics_web` 当前状态较稳定，已经保留并验证以下功能：

- `Chrono 仿真` 与 `运动学实验` 两个页面入口。
- Chrono 仿真支持 SJTU logo 预览叠层。
- 默认六关节角速度为 `0`。
- 按钮加减使用正常步长，并对数字做归一化，避免出现长小数尾巴。
- 总时长等数字输入不会因为按钮操作出现异常小数跳变。
- 速度显示文案为 `关节末端线速度`。
- 运动学结果区有 `清空当前显示` 按钮；该按钮只清除前端显示，不删除文件夹里的结果文件。
- 运动学结果展示已过滤，只显示关节中心总速度对比和 J1-J6 速度分量对比相关图。

## 仿真画面修复记录

此前仿真无画面的主要原因是后端 Chrono 使用的 `DISPLAY` 与实际 VNC 显示服务不一致。

当前统一为：

```bash
FR5_CHRONO_DISPLAY=:104
FR5_VNC_PORT=5901
```

相关脚本已经更新：

- `start_kinematics_web.sh`：启动后端时传入 `FR5_CHRONO_DISPLAY` 和 `FR5_VNC_PORT`。
- `start_viewer_services.sh`：复用或启动 `:104 / 5901` 的 Xvfb/x11vnc 显示服务。
- `stop_kinematics_web.sh`：只清理当前工程目录下的 `python3 app.py`，避免误杀 `fr5_project`。
- `stop_viewer_services.sh`：记录并使用默认 `:104 / 5901`。

已用 2 秒短仿真验证：

- `returnCode: 0`
- `latestFrame: true`
- `frame_index: 40`
- 预览帧、速度图、SJTU logo 均可访问。

## 2026-06-04 补充记录：Chrono cad-face 对比链路

近期排查发现，8091 开发版的理论/虚拟仿真对比已经切到 Chrono cad-face 几何定义，旧的 `2026-06-03_chrono_yz_swap_j3sign_v2` 只应视为历史版本。

当前 8091 的关键状态：

- `SIMULATION_COMPARISON_VERSION = "2026-06-04_chrono_cad_face_model_v5"`。
- `run_kinematics_experiment_sync_ready.py` 已改为写入 cad-face 版对比元数据。
- Chrono 首帧静态点位对比已验证为零残差量级。
- 最近一次动态近似校验显示，理论与虚拟仿真差异已降到很小范围，不再是旧草稿模型造成的明显偏差。

如果后续再次看到明显偏差，优先检查是否仍在看旧目录下的 `simulation_comparison/` 缓存图，而不是当前版本重新生成的结果。

## 开发版创建记录

`kinematics_web_dev` 是从稳定版复制出来的开发副本。

复制时没有复制这些运行产物：

- `logs/`
- `web_runs/`
- `kinematics_results/`
- `kinematics_job_logs/`
- `__pycache__/`

开发版已调整：

- 默认端口改为 `8091`。
- 启动/停止脚本中的工程路径改为 `kinematics_web_dev`。
- 保留与稳定版相同的前端功能和后端 API。
- 仍复用 `:104 / 5901` 显示服务。

## 8092 第二次大改试验版创建记录（2026-07-04）

`kinematics_web_8092` 是从第一次试验版 `kinematics_web_dev` 复制出来的第二次大改试验版。

创建原因：

- 用户希望把 8091 作为第一次试验版保留，因为后续教学平台方向的更改会比较大。
- 后续学生模式、理论计算验证、实验模板、报告系统等大改动优先在 8092 中实现。

复制时没有带入这些运行产物：

- `logs/`
- `web_runs/`
- `kinematics_results/`
- `kinematics_job_logs/`
- `sync_job_logs/`
- `__pycache__/`

8092 已调整：

- 默认端口改为 `8092`。
- 启动/停止脚本中的工程路径改为 `kinematics_web_8092`。
- `README.md` 已更新为第二次大改试验版说明。
- 继续复用 `FR5_CHRONO_DISPLAY=:104` 和 `FR5_VNC_PORT=5901`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 8092 已启动，`http://127.0.0.1:8092/` 返回 `200`。
- `http://127.0.0.1:8092/api/status` 返回 `200`，状态为 `{"running": false, "jobId": null}`。

## 使用注意事项

- `fr5_project` 只作为参考，不修改其中任何文件。
- `8090` 是当前稳定版，尽量保持可用状态。
- `8091` 是第一次试验版，保留已有统一实验入口和三曲线对比状态。
- `8092` 是第二次大改试验版，后续较大教学平台改动优先在这里修改。
- 多个前端可以同时打开，但不建议同时启动 Chrono 仿真任务，因为它们共用 `:104 / 5901` 显示服务，画面和运行状态可能互相干扰。
- 如果 8092 改到满意，再按需考虑合回 8091 或稳定版。

## 开发版下一阶段需求记录

记录时间：2026-06-01

后续修改目标只针对 `kinematics_web_dev`，不要直接修改稳定版 `kinematics_web`。

### 统一输入

用户希望把 `Chrono 仿真` 的输入和控制真实机械臂运动的输入合并为同一套主要输入。

统一后的核心输入应至少包含：

- 初始关节角 `J1-J6`。
- 六关节角速度 `J1-J6`。
- 每个关节开始时间 `J1-J6`。
- 每个关节结束时间 `J1-J6`。
- 总时长。

同时需要保留两边各自特有参数：

- 仿真专用参数仍保留，例如画面刷新率、状态保存间隔、仿真步长、碰撞安全间隙等。
- 真实机械臂/运动学实验专用参数仍保留，例如执行模式、全局速度百分比、起点移动速度、是否跳过起点移动、真实机械臂确认等。
- UI 上应避免让用户重复填写同一组关节输入；共用输入只填写一次，再分别用于仿真 payload 和实机/运动学 payload。

### 仿真与真实机械臂同步启动

用户希望实现以下流程：

1. 先把真实机械臂移动到统一输入中的初始关节角。
2. 启动 Chrono 仿真准备流程。
3. 当仿真准备完成并开始输出画面时，同步开始真实机械臂执行运动。

该需求涉及真实机械臂运动，后续实现时必须保留安全确认：

- 未连接真实机械臂时，不执行真实运动，只能做理论/仿真。
- 执行真实机械臂运动前必须要求用户明确确认机械臂已连接、环境安全、急停可用。
- 后端需要有明确的仿真 ready 判据，例如首帧 `latestFrame=true`、状态文件可读或其他可靠信号。
- 真实机械臂的启动应以仿真 ready 信号为触发点，而不是简单按固定延迟启动。
- 如果仿真准备失败、碰撞检查失败、参数校验失败或画面首帧超时，禁止启动真实机械臂运动。

## 开发版实现记录

记录时间：2026-06-01

已在 `kinematics_web_dev` 中实现第一版：

- 页面左侧新增 `共用运动输入`，统一填写初始关节角、角速度、开始时间、结束时间和总时长。
- `Chrono 仿真` 页签只保留仿真专用参数和开始/停止仿真按钮。
- `运动学实验` 页签只保留实验名称、执行模式、实机/运动学专用参数和任务按钮。
- 普通仿真和普通运动学任务都从同一套共用输入生成 payload。
- 新增 `仿真 ready 后同步实机` 按钮，对应后端 `/api/sync/start`。
- 同步流程第一版为：真实机械臂先 MoveJ 到共用初始角；运动学 full 任务随后启动并在 ServoJ 轨迹开始前等待闸门文件；Chrono 生成首帧后后端写入闸门文件，释放实机轨迹。
- 运动学集合脚本新增 `--wait-for-start-file` 和 `--wait-timeout`，默认不使用，不影响原有命令。
- `move_to_joint_angle.py` 新增 `--target`、`--robot-ip`、`--speed` 命令行参数，同时保留原交互输入方式。
- 同步接口没有真实机械臂确认时会拒绝启动，不会执行 MoveJ。

已验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `run_kinematics_experiment.py`、`run_fr5_web_input_kinematics_experiment.py`、`move_to_joint_angle.py` 语法检查通过。
- 8091 页面已显示 `共用运动输入` 和 `仿真 ready 后同步实机`。
- 普通 theory-only 运动学任务完成，返回码 `0`。
- 普通 2 秒 Chrono 仿真完成，`returnCode: 0`、`latestFrame: true`、`frame_index: 40`。
- `/api/sync/start` 在 `confirmRealRobot=false` 时会拒绝启动。

## 关节角度合理性检查记录（2026-06-01）

当前项目已有后端关节角度限位校验，但 8091 前端还没有独立的“检查关节角度是否合理”查询按钮或逐关节提示区。

现有后端校验位置：

- `generate_joint_trajectory_sync_trapezoid.py` 定义 FR5 六关节软限位，并校验起点、终点和整条轨迹。
- `move_to_joint_angle.py` 在真实机械臂 MoveJ 到目标角度前校验目标角度。
- `run_fr5_web_input_kinematics_experiment.py` 会校验初始姿态、时间参数、角速度，并在生成轨迹后再次调用轨迹越界检查。

当前记录的 FR5 软限位：

```text
J1: -175 deg ~ 175 deg
J2: -265 deg ~ 85 deg
J3: -160 deg ~ 160 deg
J4: -265 deg ~ 85 deg
J5: -175 deg ~ 175 deg
J6: -175 deg ~ 175 deg
```

前端现状和待办：

- 8091 前端目前只有基础输入范围检查，仿真侧主要按 `jointLimitDeg` 做粗略判断，不是逐关节 FR5 软限位判断。
- 后续应增加“检查关节角度”按钮或自动检查面板。
- 检查结果应明确显示初始角度、预计终点角度、整条轨迹是否合理。
- 若不合理，应显示具体关节编号、输入/推算值和允许范围。
- 仿真、运动学任务、同步实机启动前都应复用这套检查逻辑；同步实机在检查失败时必须禁止 MoveJ 和 ServoJ。

## 同步 ready 后采集时间轴修复记录（2026-06-01）

用户反馈 8091 同步实机流程的理论/实际对比图存在明显时间差异。排查后确认，原同步链路中实际关节角采集会在等待 Chrono ready 闸门文件之前启动，导致等待仿真首帧 ready 的静止时间进入实际 CSV；对比图又会把实际数据第一帧平移到 `0 s`，因此理论曲线从轨迹开始计时，实际曲线从等待 ready 开始计时。

本次按用户要求保留原集合脚本不动，新增同步 ready 专用副本：

- `run_kinematics_experiment_sync_ready.py`
- `run_fr5_web_input_kinematics_experiment_sync_ready.py`

新链路的时序为：

1. 实机任务先等待 ready 闸门文件。
2. Chrono 首帧 ready 后，后端写入闸门文件。
3. 新集合脚本收到 ready 后再启动 `ActualJointCollector`。
4. 随后启动 `ServoMoveStart` 并发送 ServoJ 轨迹。

当前 8091 开发版后端已改为调用：

```text
run_fr5_web_input_kinematics_experiment_sync_ready.py
  -> run_kinematics_experiment_sync_ready.py
```

稳定版 8090 仍保持原调用链：

```text
run_fr5_web_input_kinematics_experiment.py
  -> run_kinematics_experiment.py
```

已验证：

- 新增两个脚本和 8091 `app.py` 通过 `python3 -m py_compile`。
- 8091 已重启并确认页面可访问。
- 按用户要求，8091 随后已关闭。

待验证：

- 需要下一次连接真实机械臂后重新跑一次同步实机任务，确认实际 CSV 不再包含等待 ready 的前置静止时间，并检查对比图时间轴是否明显改善。

## 8091 简单 UI 清理记录（2026-06-02）

当前只修改开发版 `kinematics_web_dev`，稳定版 8090 不变。

已完成：

- 页面标题和页签从 `Chrono 仿真` / `运动学实验` 调整为 `虚拟仿真` / `实际实验`。
- 相关按钮和状态文案同步调整为 `开始虚拟仿真`、`停止虚拟仿真`、`开始实际实验`、`停止实际实验`。
- 实际实验面板隐藏了 `相对关节限位`、`全局速度`、`起点移动速度`、`平滑窗口` 四个输入。
- 前端 payload 仍传入默认值，后端校验链路不删除：
  - `jointLimitDeg = 180`
  - `globalSpeed = 100`
  - `moveToStartSpeed = 100`
  - `smoothWindow = 15`

已验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 8091 页面可访问。

注意：

- 全局速度前端默认已变为 `100%`，执行真实机械臂前仍必须依赖执行模式、真实机械臂确认和后端安全校验。
- 此轮没有实现“开始实验合并虚拟仿真和实际实验”，也没有实现三曲线对比图。

## 8091 单开始实验入口记录（2026-06-02）

当前只修改开发版 `kinematics_web_dev`，稳定版 8090 不变。

已完成：

- 删除 `虚拟仿真` / `实际实验` 页签切换。
- 虚拟仿真参数和实际实验参数合并显示在同一个左侧输入界面。
- 虚拟仿真参数区域使用标题 `虚拟仿真参数` 区分。
- 实际实验参数区域使用标题 `实际实验参数` 区分。
- 主操作按钮统一为 `开始实验`。
- 停止按钮统一为 `停止实验`。

`开始实验` 当前逻辑：

- 执行模式为 `只生成理论结果` 时，前端同时启动虚拟仿真和 theory-only 运动学结果生成，不执行真实机械臂。
- 执行模式为 `完整实际实验` 时，前端调用 `/api/sync/start`，复用原“仿真 ready 后同步实机”链路。
- 完整实际实验仍要求真实机械臂确认；未确认时不会启动真实机械臂流程。

已验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 8091 页面可访问。

未完成：

- 尚未实现三曲线对比图。
- 尚未调整后端 API 名称；当前主要是前端布局和前端编排逻辑调整。

## 8091 FR5 最新运动学 CSV 同步与三曲线记录（2026-06-02）

当前只修改开发版 `kinematics_web_dev`，稳定版 8090 不变。

已从 `/home/fengyeshan/fr5_project` 的最新修改中选择性同步：

- 新增虚拟仿真完整运动学 CSV 下载入口：
  - 后端状态字段：`kinematicsCsv`、`kinematicsCsvUrl`
  - 下载接口：`/api/kinematics_csv/<job_id>`
  - 前端链接：`下载虚拟仿真运动学 CSV`
- 速度显示和速度图统一使用 `mm/s`：
  - 优先读取 `joint_endpoint_speeds_mm_s`
  - 兼容旧 `joint_endpoint_speeds_m_s`
  - 速度 CSV 绘图优先读取 `J*_mm_s`
- 页面移除已默认化输入：
  - `关节限位`：固定 `180`
  - `启动平滑时间`：固定 `0.2`
  - `全局速度`：固定 `100`
  - `起点移动速度`：固定 `100`
  - `平滑窗口`：固定 `15`
- 保持统一 `开始实验` 入口：
  - theory-only：启动虚拟仿真和理论结果生成，不连接真实机械臂。
  - full：走 `/api/sync/start`，等待虚拟仿真首帧 ready 后释放实机轨迹。

三曲线对比实现：

- 不修改原 `run_kinematics_experiment.py`。
- 8091 后端在完整实际实验结果可用后，读取：
  - `theoretical_joint_centers.csv`
  - `actual_joint_centers_and_velocities.csv`
  - 当前虚拟仿真的 `web_runs/<job_id>/kinematics.csv`
- 自动生成 `simulation_comparison/` 下的新对比图。
- 新图包含理论、虚拟仿真、实际原始、实际平滑四类曲线。
- theory-only 没有实际 CSV 时，继续显示理论图。

已验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `/tmp/fr5_three_way_plot_check` 后处理自测生成 9 张 PNG。
- 8091 已重启并确认页面/API 正常。
- 1 秒 theory-only smoke 验证虚拟仿真 `kinematics.csv` 下载接口可用，运动学任务未触发真实机械臂。

待验证：

- 下一次连接真实机械臂后，需要执行一次低速 full 同步实验，确认 `simulation_comparison/` 三曲线图能自动生成并展示。

## 8091 实时速度对照、角速度图和日志精简（2026-06-03）

范围仍是开发版 `kinematics_web_dev`，稳定版 `kinematics_web` 不变。

新增/调整：

- 右侧虚拟仿真画面下方的速度表改为三行来源：
  - 理论
  - 虚拟仿真
  - 实际
- 虚拟仿真速度继续实时读取 `/api/status` 中的 `joint_endpoint_speeds_mm_s`。
- 理论/实际速度读取 `/api/kinematics/status` 中的 `speedSummary`，来源是结果 CSV 最新行；没有 CSV 时显示 `-`。
- 实际实验日志默认显示后端 `logSummary`，完整 `log` 放到折叠的“详细日志”中。
- 后端摘要提取状态、轨迹起点/终点、软限位、机械臂连接、ready/同步执行和异常信息。
- 三方后处理新增力臂绝对角速度图：
  - `simulation_comparison/link_absolute_angular_velocity_compare.png`
- 关节角速度图继续作为优先展示项：
  - `simulation_comparison/joint_angle_velocity_compare.png`
- 仿真 `kinematics.csv` 的 `absolute_omega_*` 字段支持可选读取；缺失时由关节角速度和关节轴派生。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `/tmp/fr5_three_way_plot_check` 后处理烟测成功生成 10 张 PNG 和 metadata。

## 8091 去掉仿真运行信息、修正理论速度和 theory-only 仿真对比（2026-06-03）

调整：

- 去掉右侧可见的“运行信息”日志栏，页面不再显示虚拟仿真日志框。
- 保留关节末端速度结果区和虚拟仿真 CSV 下载入口。
- 速度对照中的理论速度改为按当前虚拟仿真时间从理论 CSV 匹配最近行。
- theory-only 模式在虚拟仿真完成后，也可生成“理论/虚拟仿真”两曲线图。
- full 模式有实际 CSV 后继续生成“理论/虚拟仿真/实际”三方图。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `/tmp/fr5_two_way_plot_check` 无实际 CSV 后处理烟测生成 10 张 PNG 和 metadata。
- 8091 已重启并确认页面/API 正常。

## 8091 Chrono Y/Z 坐标交换后处理（2026-06-03）

调整：

- 用户确认 Chrono 输出中的 Y/Z 相对理论/实际坐标需要反过来。
- 8091 后端读取 `kinematics.csv` 时，对仿真向量字段做坐标转换：
  - `x = chrono_x`
  - `y = chrono_z`
  - `z = chrono_y`
- 转换范围：
  - 关节中心位置 `joint_point_*`
  - 关节中心速度 `joint_velocity_*`
  - 连杆绝对角速度 `absolute_omega_*`
- norm 字段保持原值，因为交换 Y/Z 不改变范数。
- `simulation_comparison` metadata 加入版本号 `2026-06-03_chrono_yz_swap_v1`，旧缓存会自动重算。

验证：

- `python3 -m py_compile app.py` 通过。
- `/tmp/fr5_yz_swap_three_way` 生成 10 张 PNG。
- `/tmp/fr5_yz_swap_two_way` 生成 10 张 PNG。

## 8091 J3 仿真关节角符号修正（2026-06-03）

原因排查：

- 最新输出中 J3 的 Chrono 仿真角度与理论角度符号相反。
- 未修正前，J3 在起点就是 `-90°` 对 `+90°`，因此关节角度对比图天然差约 `180°`。
- 这不是普通数值误差，而是 Chrono 关节角定义和理论侧定义的符号约定差异。

调整：

- 后端读取 Chrono `kinematics.csv` 时，对 J3 的 `q_deg` 和 `qd_deg_s` 取反。
- 版本号更新为 `2026-06-03_chrono_yz_swap_j3sign_v2`，旧图缓存自动重算。

验证：

- `python3 -m py_compile app.py` 通过。
- 最新输出修正后，J3 在 `t=0`、`t=2`、结束时与理论角度基本重合。
- `/tmp/fr5_j3sign_check` 生成 10 张 PNG。

## 验证命令

稳定版：

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web
./start_kinematics_web.sh
```

开发版：

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev
./start_kinematics_web.sh
```

第二次大改试验版：

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8092
./start_kinematics_web.sh
```

加速度模块试验版：

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093
./start_kinematics_web.sh
```

语法检查：

```bash
python3 -m py_compile app.py
node --check static/app.js
bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh
```
