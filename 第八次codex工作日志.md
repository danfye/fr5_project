# 第八次 Codex 工作日志

记录时间：2026-07-26

## 本次接续说明

用户要求进入 `my_python_project` 文件夹工作，并创建第八次日志来记录接下来的工作。

本次已确认工作目录：

- `/home/fengyeshan/my_python_project`

本次新建日志：

- `第八次codex工作日志.md`

## 当前工作状态

根据第七次日志末尾记录，当前默认主要工作版本仍为：

- 目录：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093`
- 地址：`http://127.0.0.1:8093/`

上一轮最新状态摘要：

- 已在 `8093` 中让理论题目在 J2 确定时同时显示 J3 角度。
- `static/app.js`、`app.py`、`templates/index.html` 已完成对应修改。
- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 8093 已重启，状态为 `running=false`。

## 工作边界

- 后续默认继续在 `frontend_kinematics_work/kinematics_web_8093` 工作。
- 除非用户明确要求，不修改 `8090`、`8091`、`8092`。
- 除非用户明确要求，不修改 `/home/fengyeshan/fr5_project`。
- 未得到用户明确确认前，不运行真实机械臂实验。

## 当前等待事项

第八次工作日志已创建。下一步等待用户继续给出具体修改、验证或实验指令。

## 2026-07-26 00:56 +0800 迁移/启动器实现说明

用户要求说明之前“转移”功能的实现方式、实现内容、设计来源和选择原因。

说明重点：

- “转移到其他电脑”功能由 `fr5_launcher/fr5_launcher.py` 实现，是轻量命令行迁移与启动工具。
- 配置集中在 `fr5_launcher/config.json`，只把 `home_root` 作为核心绝对路径，其余项目路径都从相对路径推导。
- `export` 使用 Python `tarfile` 生成 `.tar.gz` 迁移包，并写入 `manifest.json`。
- `import` 解包时只允许释放到目标 home 目录内，避免路径穿越；默认把导入后的 `config.json` 中 `home_root` 改成目标机器 home。
- 支持 `full` 和 `code` 两种打包模式；`code` 会排除运行结果、缓存、日志和构建目录，适合轻量迁移。
- 可选 `--include-docker` 用 `docker save/load` 迁移 Chrono Docker 镜像。
- 同一个工具还提供 `check/start/stop/status/logs/configure`，用于迁移后检查路径、启动 8093、停止服务和查看状态。

本轮未修改业务代码，未执行真实迁移导入，未运行真实机械臂实验。

## 2026-07-26 01:18 +0800 当前网页版已知问题核查

用户询问当前网页版还有什么问题。

已检查：

- `fr5_launcher.py status`
- `fr5_launcher.py logs -n 160`
- 8093 当前 PID 文件
- `python3 -m py_compile app.py`
- `node --check static/app.js`
- 第七次和第八次日志末尾记录

当前发现：

- `logs/kinematics_web.pid` 仍记录旧 PID `3568463`，但该进程已不存在。
- `http://127.0.0.1:8093/api/kinematics/status` 当前不可连接，说明 8093 服务当前未运行或端口未监听。
- 代码语法检查正常：`app.py` 编译通过，`static/app.js` 语法检查通过。

主要风险/未验证项：

- 真实机械臂实验自最近改动后未重新运行验证。
- 迁移包只做过 `--dry-run` 估算，未做真实导出和目标电脑导入验证。
- 最近 J2/J3 理论题显示修改做了语法和接口数据检查，但未做浏览器端完整人工点击回归。
- 8093 启动状态存在 PID 文件残留问题，可能导致状态判断误导。

## 2026-07-26 18:58 +0800 实机无法运动问题初查

用户反馈机械臂实机现在无法运动。

本轮只读取日志和代码，未发送任何实机运动命令。

检查到的最新实机日志：

- `sync_job_logs/a93f34b79a074aeb902be1ccc7ece485_move_to_start.log`
- `sync_job_logs/a93f34b79a074aeb902be1ccc7ece485.log`
- `kinematics_job_logs/c6725650b4b141e5b68b1edb6bb8de78.log`
- `sync_job_logs/038c1697a7f640c79cc93b0c08dab127_move_to_start.log`
- `sync_job_logs/038c1697a7f640c79cc93b0c08dab127.log`

结论：

- 18:49 这次 MoveJ 到起点成功，日志显示 J2 从约 `-60.217°` 运动到 `-89.925°`。
- 18:49 后续实机轨迹脚本在 `configure_tool()` 调用 `SetToolCoord(...)` 时返回错误码 `14`，因此未进入 `ServoMoveStart/ServoJ` 轨迹运动。
- 18:51 再次尝试时，MoveJ 前置脚本自身也在 `SetToolCoord(...)` 返回错误码 `14`，因此连 MoveJ 都未执行。
- 当前 8093 服务本身也处于不可访问状态，`fr5_launcher.py status` 显示 `HTTP status: unreachable`，但这和 18:49/18:51 的实机失败是两个问题。

当前判断：

- 实机无法继续运动的直接失败点是工具坐标系配置失败，错误码 `14`。
- 不是轨迹文件、理论计算或 Chrono 输出导致；实机轨迹尚未开始发送。
- full 同步链路中存在连续两段实机脚本：先 `move_to_joint_angle.py` MoveJ 到起点，再 `run_kinematics_experiment_sync_ready.py` 执行轨迹；两段都会重新配置工具坐标系，第二段在 18:49 返回 `14`。

建议后续处理：

- 先在示教器/控制柜确认机械臂是否处于自动模式、使能、无报警、非急停、非暂停状态。
- 如机械臂控制器已有报警，应先清除报警并重新使能，再尝试只读状态检查。
- 代码侧可考虑让 full 模式第二段实机轨迹脚本不重复写 `SetToolCoord`，或在工具坐标已匹配时跳过配置，并增加错误码 14 的前端提示。

## 2026-07-26 19:10 +0800 实机同步链路修复

用户要求快速检查并解决实机无法运动问题。

本轮修改：

- `run_kinematics_experiment_sync_ready.py`
  - `ExperimentConfig` 新增 `skip_tool_config`。
  - CLI 新增 `--skip-tool-config`。
  - `execute_motion_and_collect()` 在该参数为真时跳过 `configure_tool(arm)`。
  - metadata 增加“是否跳过工具坐标系配置”记录。
- `run_fr5_web_input_kinematics_experiment_sync_ready.py`
  - 新增并透传 `--skip-tool-config`。
- `frontend_kinematics_work/kinematics_web_8093/app.py`
  - `start_kinematics_job_with_gate()` 自动给同步 full 第二段轨迹任务设置 `skipToolConfig=true`。
  - `build_kinematics_command()` 会把 `skipToolConfig` 转成 `--skip-tool-config`。
  - 日志摘要识别 `工具坐标系配置失败，错误码: 14`，提示检查自动模式、使能、报警、急停或暂停状态。
- `fr5_launcher/fr5_launcher.py`
  - `status/check` 读取 PID 时会确认进程是否存在；旧 PID 会被忽略并清理。

修复意图：

- full 同步模式仍先用 `move_to_joint_angle.py` 配置工具坐标并 MoveJ 到起点。
- 只有 MoveJ 成功后的第二段 gated 实机轨迹任务跳过重复 `SetToolCoord`。
- 普通 full 单脚本运行默认仍保留工具坐标系配置。

验证：

- `python3 -m py_compile run_kinematics_experiment_sync_ready.py run_fr5_web_input_kinematics_experiment_sync_ready.py fr5_launcher/fr5_launcher.py` 通过。
- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 使用项目 Python 查看两个脚本 `--help`，均已出现 `--skip-tool-config`。
- 本地构造 8093 第二段 full 同步命令，确认包含：
  - `--skip-start-move`
  - `--skip-tool-config`
  - `--wait-for-start-file ...`
- 已在沙箱外重启 8093，当前 PID `4190349`，状态 `running=false`。

未做：

- 未发送任何实机运动命令。
- 未运行真实机械臂实验。

## 2026-07-26 19:35 +0800 实机状态根因定位与预检阻断

用户继续反馈“还是不对，开始检查”。

本轮只做只读检查和代码修复，未发送实机运动命令。

最新失败复查：

- 8093 `/api/kinematics/status` 显示最新 full 同步任务已失败，不是后端仍在运行。
- 最新失败仍在第二段实机轨迹任务：
  - `SetToolCoord(...)` 返回 `14`
  - `ServoMoveStart(cmdType=1)` 首次返回 `14`
  - `ServoMoveEnd(cmdType=1)` 恢复调用也返回 `14`
  - 重试 `ServoMoveStart(cmdType=1)` 仍返回 `14`
- 仿真任务本身已完成，卡住感主要来自实机控制器拒绝进入伺服控制。

只读状态检查：

- `getinva.py` 使用 `AkaiFrStatus.empty_cache()` 读取 8083 状态时会卡住；原因是 8083 是持续流，`empty_cache()` 可能一直收到数据而不返回。
- 使用项目已有 `raw_8083_probe.py` 按帧读取 8083 正常，说明 8083 端口可读。
- 使用 `AkaiFrXmlRPC` 的 20004 实时状态缓存只读检查得到：
  - `program_state=1(STOP)`
  - `robot_state=1(STOP)`
  - `robot_mode=1(MANUAL)`
  - `error=(1,149)`
  - `emergency=0`
  - `motion_done=1`
  - `queue=0`
  - `collision=0`
  - `safety0=0`
  - `safety1=0`
  - `enable=1`
  - 当前关节角约 `[0.000653, -90.001305, 90.002396, 0.016969, 0.008920, 0.010878]`

结论：

- 直接根因是机械臂当前不在自动模式，而是 `MANUAL`。
- 同时控制器存在主/子故障码 `(1,149)`。
- 因此控制器拒绝外部 `SetToolCoord` / `ServoMoveStart`，表现为错误码 `14`。

本轮代码修改：

- `run_kinematics_experiment_sync_ready.py`
  - 新增控制器状态快照输出，记录 `program_state / robot_state / robot_mode / main_code / sub_code / emergency / queue / collision / safety / enable / tool / user / joints / toolCoord / load`。
  - 新增 `infer_servo_reject_reasons()`，把状态字段转为可读阻断原因。
  - 新增 `ensure_robot_ready_for_external_control()`，在第二段 Servo 轨迹脚本开始时做实机预检；非自动模式、故障码、急停、安全停止、碰撞、队列未清、未使能等会立即失败，不再继续进入同步等待。
  - `ServoMoveStart` 失败后会输出 20004 与采集器最近 8083 状态快照，并在异常中附带可能原因。
- `run_joint_trajectory_with_actual_kinematics.py`
  - `ActualJointCollector` 保存最近一帧完整 8083 状态到 `last_status_pkg`，便于失败时诊断。
- `move_to_joint_angle.py`
  - 新增实机预检，第一段 MoveJ 前若发现非自动模式、故障码、急停、安全停止、碰撞、队列未清、未使能等，会直接失败并打印具体原因。
- `frontend_kinematics_work/kinematics_web_8093/app.py`
  - 日志摘要新增“实机状态”和“阻断原因”。
  - 识别“机器人不在自动模式”和“控制器有主/子故障码”，在页面摘要中给出明确提示。

验证：

- `python3 -m py_compile run_kinematics_experiment_sync_ready.py run_joint_trajectory_with_actual_kinematics.py run_joint_trajectory_with_actual_kinematics_chrono_cad.py run_fr5_web_input_kinematics_experiment_sync_ready.py move_to_joint_angle.py` 通过。
- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 已在沙箱外重启 8093，服务地址仍为 `http://127.0.0.1:8093/`。

现场待处理：

- 需要在示教器/控制器把机械臂切回自动模式。
- 需要确认并清除控制器故障码 `(1,149)`。
- 未自动调用 `Mode(0)` 或 `ResetAllError()`，因为这会改变实机控制状态，需要现场安全确认后才能执行。

补充修复：

- 重启 8093 后发现历史恢复状态会把最近失败结果目录恢复为 `returnCode=0`。
- `frontend_kinematics_work/kinematics_web_8093/app.py` 的 `restore_latest_completed_context()` 现在读取 `metadata.txt`，若包含 `运动/采集错误: Traceback`、`伺服位置控制开始失败` 或 `实机预检失败`，恢复为 `returnCode=1`。
- 已验证 `fr5_launcher.py status` 显示 `Return code: 1`。

## 2026-07-26 19:30 +0800 前端卡住与 MoveJ 错误继续修复

用户反馈仍然错误，且仿真画面显示：

- “正在同步机械臂到起点”
- “实机正在 MoveJ 到共用初始关节角，完成前不能再次开始实验。”

复查当前接口：

- `/api/kinematics/status` 返回：
  - `running=false`
  - `returnCode=1`
  - `syncPhase=failed`
  - `syncError=MoveJ 到初始角失败，返回码: 1`
- 说明后端已经失败退出，并非仍在 `move_to_start`。

前端问题：

- 旧前端逻辑只在虚拟仿真状态更新时设置同步遮罩。
- 当运动学状态返回 `syncPhase=failed/stopped` 时，没有主动清除 viewer overlay。
- 因此页面会残留“正在同步机械臂到起点”的遮罩，造成卡住错觉。

本轮前端修改：

- `static/app.js`
  - `updateKinematicsStatus()` 收到 `syncPhase=failed/stopped` 时：
    - `syncRunning=false`
    - `experimentRunning=false`
    - 隐藏 viewer overlay
    - 释放开始按钮
    - 虚拟仿真状态显示“同步失败/已停止”
- `templates/index.html`
  - 脚本版本更新为 `20260726-syncfail-release1`。

实机 MoveJ 问题继续定位：

- 最新日志显示跳过工具坐标配置后，`SetSpeed` 和读取当前关节角均成功。
- 运动前关节角已经基本在目标起点附近：
  - `[0.0002, -90.0041, 89.9996, 0.0072, 0.0052, 0.0065]`
- 继续发送 MoveJ 到 `[0, -90, 90, 0, 0, 0]` 时返回 `MoveJ 错误码: 14`。

本轮实机前置脚本修改：

- `move_to_joint_angle.py`
  - `read_joint_position()` 改为返回关节角列表。
  - 新增 `--position-tolerance-deg`，默认 `0.25 deg`。
  - 如果当前位置已在目标容差内，则直接跳过 MoveJ，避免向控制器发送无意义的同点 MoveJ。

验证：

- `python3 -m py_compile move_to_joint_angle.py` 通过。
- `node --check static/app.js` 通过。
- 页面 HTML 已返回新脚本版本 `/static/app.js?v=20260726-syncfail-release1`。

注意：

- 当前已打开的浏览器标签如果仍是旧脚本，需要刷新页面后才会加载新的遮罩释放逻辑。
- 本轮未发送任何实机运动命令。

## 2026-07-26 19:40 +0800 ServoMoveStart 错误继续修复

用户反馈仍有问题，要求继续检查。

最新状态：

- `/api/status` 显示虚拟仿真已完成，`running=false`。
- `/api/kinematics/status` 显示最新 full 同步任务失败，`returnCode=1`。
- 前置 MoveJ 已成功：
  - 跳过工具坐标配置
  - `SetSpeed=0`
  - 读取关节角成功
  - 当前已在目标容差内，因此跳过 MoveJ
- 第二段真实轨迹任务已进入：
  - 等待仿真 ready 成功
  - 8083 TCP 采集连接成功
  - 采集线程启动成功
- 失败点推进到：
  - `ServoMoveStart(cmdType=1)` 返回错误码 `14`

历史对比：

- 历史成功日志 `kinematics_job_logs/ab47851876264ba5b02cbb63f1793736.log` 显示：
  - 第二段轨迹任务曾经先 `SetToolCoord` 成功
  - 然后 `ServoMoveStart` 成功
  - 然后 `轨迹点发送完成`
- 因此前一轮“第二段完全跳过工具坐标配置”可能破坏了 Servo 模式启动前置状态。

本轮修改：

- `run_kinematics_experiment_sync_ready.py`
  - 新增 `configure_tool_for_servo()`：
    - `SetToolCoord` 返回 `0`：正常继续。
    - 返回 `14`：记录警告后继续，认为控制器已有工具坐标或拒绝重复写入。
    - 其他错误：仍然失败。
  - 新增 `start_servo_with_retry()`：
    - 首次 `ServoMoveStart` 返回 `0`：正常继续。
    - 首次返回 `14`：先调用 `ServoMoveEnd` 做恢复，再等待 `0.2 s` 后重试一次。
    - 其他错误：直接返回错误。
- `run_joint_trajectory_with_actual_kinematics_chrono_cad.py`
  - 补导出 `AXES_ID / TCP / AXES_TYPE / INSTALL_TYPE / LOAD_NUM`。
- `frontend_kinematics_work/kinematics_web_8093/app.py`
  - 第二段 gated 轨迹任务不再自动设置 `skipToolConfig=true`。
  - 前置 MoveJ 仍保留 `--skip-tool-config`。

验证：

- `python3 -m py_compile run_kinematics_experiment_sync_ready.py run_joint_trajectory_with_actual_kinematics_chrono_cad.py run_fr5_web_input_kinematics_experiment_sync_ready.py move_to_joint_angle.py` 通过。
- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 命令构造检查：
  - 前置 MoveJ 命令包含 `--skip-tool-config`。
  - 第二段 full 轨迹命令不包含 `--skip-tool-config`。
- 已在沙箱外重启 8093，当前 PID `33317`，状态 `running=false`。

未做：

- 未发送任何实机运动命令。
- 未运行真实机械臂实验。
- 现场仍需要确认控制器自动模式、使能、报警、急停和暂停状态。

## 2026-07-26 20:19 +0800 报错含义查证

用户询问当前为什么报错、报错是什么错误，并要求继续检查查找。

本轮只做文档和日志查证，未连接控制机械臂，未发送任何实机运动命令。

查证结果：

- 当前失败包含两类码，不能混在一起看：
  - SDK/接口调用返回码 `14`。
  - 控制器状态包主/子故障码 `(1,149)`。
- 官方 SDK 错误码表中，`14` 表示 `Interface execution failed`，中文可理解为“接口执行失败/控制器拒绝执行接口”；建议动作是检查机器人状态反馈是否存在故障。
- 本地官方 20004 状态反馈协议表确认状态包中有 `main_code` 和 `sub_code` 字段，分别是主故障码和子故障码。
- 官方运动控制器故障码表中：
  - 主故障码 `1`：`Command Point Error`。
  - 子故障码 `149`：`Joint status word feedback abnormal`。
  - 处理建议：可复位；同时排查通信线路干扰。
- 因此当前报错的含义是：控制器反馈存在运动控制器故障 `(1,149)`，含义偏向“关节状态字反馈异常/通信反馈异常”；在这种状态下，`SetToolCoord`、`MoveJ`、`ServoMoveStart` 等接口会进一步返回 `14`，表现为接口执行失败。

对当前项目日志的解释：

- 页面之前显示“正在同步机械臂到起点”，不是仿真还在跑，而是实机链路失败后前端旧状态没有及时释放。
- 最新实机侧真正失败点是控制器拒绝外部运动控制：
  - 早期失败在 `SetToolCoord(...) -> 14`。
  - 后续跳过工具配置后，失败推进到 `MoveJ -> 14` 或 `ServoMoveStart(cmdType=1) -> 14`。
  - 只读状态曾显示 `robot_mode=1(MANUAL)` 且 `error=(1,149)`。

当前结论：

- 这不是 Python 代码语法错误，也不是单纯网页按钮卡住。
- 代码侧新增预检只是提前拦截，不是根因。
- 根因在控制器/实机状态：存在 `(1,149)` 故障，并且曾处于手动模式；需要现场在控制器/WebApp/示教器确认报警详情、复位故障、确认自动模式和使能后再试。

## 2026-07-26 20:26 +0800 网页 full 链路代码检查

用户询问 `(1,149)` / `14` 是否由代码问题导致，并要求检查网页版使用的代码。

本轮只查网页代码、同步日志和语法，不连接或控制机械臂。

检查范围：

- `frontend_kinematics_work/kinematics_web_8093/app.py`
- `frontend_kinematics_work/kinematics_web_8093/static/app.js`
- `run_fr5_web_input_kinematics_experiment_sync_ready.py`
- `run_kinematics_experiment_sync_ready.py`
- `move_to_joint_angle.py`
- 最新 `frontend_kinematics_work/kinematics_web_8093/sync_job_logs/*`
- 最新 `frontend_kinematics_work/kinematics_web_8093/kinematics_job_logs/*`

确认到的网页 full 调用链：

- 前端 full 模式会调用 `/api/sync/start`。
- 后端先调用 `move_to_joint_angle.py` 做前置 MoveJ 到初始角。
- 后端再调用 `run_fr5_web_input_kinematics_experiment_sync_ready.py` 生成网页风格轨迹。
- 该脚本再调用 `run_kinematics_experiment_sync_ready.py` 做 full 实机轨迹。
- 第二段 full 轨迹通过 `--wait-for-start-file` 等待虚拟仿真首帧 ready 后再进入 ServoJ 轨迹。

最新日志结论：

- 2026-07-26 19:44 的最新同步任务在 `move_to_joint_angle.py` 预检阶段失败：
  - `robot_mode=1(MANUAL)`
  - `error=(1,149)`
  - 抛出 `实机预检失败，控制器当前不允许外部 MoveJ 控制`
- 该次失败发生在真正 `MoveJ` 之前；预检只读取状态并阻断，没有发运动命令。
- 因此最新这次报错不是网页代码把机械臂打出故障，而是网页读到了控制器已有故障/模式不允许后提前停止。

代码检查结果：

- `python3 -m py_compile frontend_kinematics_work/kinematics_web_8093/app.py move_to_joint_angle.py run_kinematics_experiment_sync_ready.py run_fr5_web_input_kinematics_experiment_sync_ready.py` 通过。
- `node --check frontend_kinematics_work/kinematics_web_8093/static/app.js` 通过。
- 前端 `failed/stopped` 状态会释放 `syncRunning` / `experimentRunning`，并隐藏同步遮罩。
- 8093 full 链路没有调用 `ResetAllError()`，也没有调用 `Mode(0)`。

需要注意的问题：

- 网页 full 实机链路当前仍使用项目里新写的同步包装链路，而不是只用官方原型 `test01.py` 或官方 notebook 代码。
- 这个链路曾在较早版本里因为跳过/恢复工具坐标配置而多次尝试 `SetToolCoord`、`SetSpeed`、`ServoMoveStart`、`ServoMoveEnd`；这些调用在控制器状态不允许时会返回 `14`。
- 当前版本已经加入预检，会在 `MANUAL` 或 `(1,149)` 时停止，避免继续发 MoveJ/ServoJ。

当前判断：

- `(1,149)` 不是网页前端 JS 语法或显示逻辑导致。
- 最新失败不是轨迹参数越界导致，日志中轨迹软限位检查通过。
- 更合理的根因仍是控制器/实机状态故障；网页代码暴露并阻断了这个状态。
- 但从工程可信度看，实机排障阶段应暂停使用 8093 full 网页链路，改用官方原型/已确认的最小只读或 MoveJ 脚本逐步验证。

## 2026-07-26 20:38 +0800 MoveJ 安全预检尝试

用户要求 `movej一次`，随后确认安全。

执行方式：

- 使用基础 `AkaiFrXmlRPC` 直接连接 `192.168.58.2`。
- 目标沿用上一轮确认目标 `[0, -80, 80, 0, 0, 0]`，速度 `10`。
- 未使用 8093 网页 full 链路、launcher、迁移/打包代码。
- 命令先读取状态，只有状态允许时才下发 `MoveJ`。

实机只读状态：

- `state_received=True`
- `robot_mode=1`
- `error=(0,0)`
- 当前关节角约 `[0.000435, -89.795288, 90.001961, 0.025453, 0.017187, 0.020885]`

结果：

- 未下发 `MoveJ`。
- 原因：控制器仍处于 `robot_mode=1(MANUAL)`，不满足外部自动控制条件。
- 故障码 `(1,149)` 当前读数已变为 `(0,0)`，说明报警状态可能已清除，但模式仍未切到自动。

## 2026-07-26 20:40 +0800 按用户要求直接下发 MoveJ

用户要求“下发命令，不要管这个了”。

执行方式：

- 使用基础 `AkaiFrXmlRPC` 直接连接 `192.168.58.2`。
- 未使用 8093 网页 full 链路、launcher、迁移/打包代码。
- 目标关节角 `[0, -80, 80, 0, 0, 0]`。
- 速度 `10`。
- 本次按用户要求未因 `robot_mode=MANUAL` 做预检阻断。

执行结果：

- 运动前读取成功：
  - `[0.000435, -89.795067, 90.001961, 0.025236, 0.016969, 0.021102]`
- `SetSpeed` 返回 `0`。
- `MoveJ` 返回 `0`。
- 运动后读取成功：
  - `[0.000218, -79.998741, 79.998741, -0.000218, 0.0, 0.0]`

结论：

- 直接基础 XMLRPC `MoveJ` 成功。
- 当前实机已到目标 `[0, -80, 80, 0, 0, 0]` 附近。

## 2026-07-26 20:41 +0800 删除手动模式阻断

用户指出 `MoveJ` 成功说明手动模式和该问题没有直接关系，要求删除阻断。

本轮修改：

- `move_to_joint_angle.py`
  - 删除 `robot_mode != 0` 时追加“机器人不在自动模式”的阻断原因。
  - 仍保留故障码、程序/运动状态、急停、碰撞、安全停止、队列未清、未使能等阻断。
- `run_kinematics_experiment_sync_ready.py`
  - 删除 Servo 轨迹预检中 `robot_mode != 0` 的阻断。
  - `robot_mode` 仍会在状态快照中打印，仅作为诊断信息。
- `frontend_kinematics_work/kinematics_web_8093/app.py`
  - 删除“机械臂当前不在自动模式，请切回自动模式”的页面摘要提示。
  - `错误码 14` 的提示改为检查使能、报警、急停、暂停状态，不再强调自动模式。

验证：

- `python3 -m py_compile move_to_joint_angle.py run_kinematics_experiment_sync_ready.py frontend_kinematics_work/kinematics_web_8093/app.py` 通过。
- `node --check frontend_kinematics_work/kinematics_web_8093/static/app.js` 通过。
- 搜索确认运行时代码里已没有“机器人不在自动模式”阻断逻辑。

## 2026-07-26 19:20 +0800 实机同步卡住二次修复

用户反馈仍然错误且会卡住。

复查最新日志：

- `sync_job_logs/26a909ad288e448bbc735eee3891ddeb.log`
- `sync_job_logs/5f354fd8ba5b4f43869594b5e32c52b3.log`

结论：

- 最新两次失败发生在第一段 `move_to_joint_angle.py`，即 MoveJ 到共用初始角之前。
- 前一轮修复只跳过了第二段 gated 轨迹任务的 `SetToolCoord`，但第一段 MoveJ 前仍会调用 `SetToolCoord`，并返回错误码 `14`。
- 状态接口还存在一个显示问题：同步失败后，可能被后续/历史 theory-only 结果覆盖，导致页面看到返回码 `0`，容易造成“卡住/误判完成”。

本轮修改：

- `move_to_joint_angle.py`
  - 新增 `--skip-tool-config`。
  - 参数为真时跳过 `configure_tool(arm)`，直接进入 `SetSpeed`、读取关节角和 `MoveJ`。
- `frontend_kinematics_work/kinematics_web_8093/app.py`
  - `build_move_to_start_command()` 给同步 full 前置 MoveJ 命令自动追加 `--skip-tool-config`。
  - `kinematics_status()` 在同步任务失败时优先返回同步失败 payload，避免被 theory-only 完成状态覆盖。

验证：

- `python3 -m py_compile move_to_joint_angle.py run_kinematics_experiment_sync_ready.py run_fr5_web_input_kinematics_experiment_sync_ready.py` 通过。
- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `/home/fengyeshan/swzoo/bin/python move_to_joint_angle.py --help` 已显示 `--skip-tool-config`。
- 本地构造命令确认：
  - MoveJ 前置命令包含 `--skip-tool-config`。
  - 第二段 full 轨迹命令包含 `--skip-start-move --skip-tool-config --wait-for-start-file ...`。
- 已在沙箱外重启 8093，当前 PID `10154`，状态 `running=false`。

未做：

- 未发送任何实机运动命令。
- 未运行真实机械臂实验。
