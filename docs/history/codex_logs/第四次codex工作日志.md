# 第四次 Codex 工作日志

> 主文档：[机械臂控制规划日志.md](./机械臂控制规划日志.md)

## 基本信息
- 项目目录：`/home/fengyeshan/my_python_project`
- 默认虚拟环境：`/home/fengyeshan/swzoo`
- 机械臂 IP：`192.168.58.2`
- 机械臂型号：`FR5-V1-002(V6.0)`
- 本阶段重点：读取并复制 FR5 前端、建立独立前端副本、保留 Chrono 仿真功能、增加运动学实验入口、明确不能修改原始 `fr5_project`。

## 当前工作边界
- 原始 FR5 项目目录：`/home/fengyeshan/fr5_project`
- 本项目工作目录：`/home/fengyeshan/my_python_project`
- 新前端副本目录：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web`
- 永远不能修改 `/home/fengyeshan/fr5_project`。该目录只能读取。
- 如后续用户要求同步 `fr5_project` 的新改动，只能同步到 `my_python_project/frontend_kinematics_work` 中的副本。
- 同步 FR5 改动时，必须保留本阶段新增的运动学实验面板、API、脚本和说明，不要覆盖掉本项目新增功能。
- 用户当前没有连接真实机械臂。默认不要运行实机控制，也不要默认选择完整实机实验。

## 本阶段新增或重点使用的目录和文件
- `frontend_kinematics_work/`：本阶段新增的前端工作目录。
- `frontend_kinematics_work/kinematics_web/`：从 FR5 前端复制出来并继续开发的独立前端副本。
- `frontend_kinematics_work/kinematics_web/app.py`：Web 后端，负责仿真启动、状态查询、运动学任务启动和结果文件展示。
- `frontend_kinematics_work/kinematics_web/templates/index.html`：前端页面模板。
- `frontend_kinematics_work/kinematics_web/static/app.js`：前端交互逻辑。
- `frontend_kinematics_work/kinematics_web/static/styles.css`：前端样式。
- `frontend_kinematics_work/kinematics_web/start_kinematics_web.sh`：启动当前前端副本的脚本。
- `frontend_kinematics_work/kinematics_web/README.md`：当前前端副本说明。
- `frontend_kinematics_work/fr5_frontend_readonly_analysis.md`：只读分析 FR5 原始前端后形成的记录。
- `run_fr5_web_input_kinematics_experiment.py`：本阶段新增的运动学实验脚本，用前端输入生成轨迹和理论/实际对比相关输出。

## 当前前端打开方式
- 前端地址：`http://127.0.0.1:8090/`
- 启动命令：
- `cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web && ./start_kinematics_web.sh`
- 如果浏览器已经打开，修改静态文件后通常刷新页面即可；如果后端 `app.py` 或启动脚本发生变化，再重启服务。
- 如果通过远程 SSH 端口转发访问，需要另外处理 SSH 登录和端口转发问题。本阶段曾遇到 `Host key verification failed`、`Permission denied` 等 SSH 问题，用户后来决定暂时不继续连接。

## 当前前端已有功能
- 保留原有 `Chrono 仿真` 页签。
- Chrono 仿真页签包括：
- J1-J6 初始角度输入。
- J1-J6 角速度输入。
- J1-J6 开始时间和结束时间输入。
- 总时长、仿真步长、状态保存间隔、画面刷新率、关节限位、碰撞安全间隙等输入。
- 仿真状态、结果、仿真时间、帧序号显示。
- noVNC 和轻量预览帧显示。
- 当前关节末端速度显示。
- 速度结果图和 CSV 下载入口。
- 保留原有碰撞检测和参数不可实现提示。

## 本阶段新增的运动学实验功能
- 新增 `运动学实验` 页签。
- 输入方式尽量贴近 FR5 风格输入：
- 实验名称。
- 执行模式：`只生成理论结果` 或 `完整实机实验`。
- 初始关节角 `J1-J6`。
- 关节角速度 `J1-J6`。
- 开始时间 `J1-J6`。
- 结束时间 `J1-J6`。
- 总时长。
- 启动平滑时间。
- 相对关节限位。
- 全局速度百分比。
- 起点移动速度百分比。
- 平滑窗口。
- 是否跳过 MoveJ 到轨迹起点。
- 真实机械臂确认勾选框。
- 运动学任务运行后，页面会展示任务状态、返回码、输出目录、日志和生成的结果文件。
- 默认应使用 `只生成理论结果`，因为用户当前没有连接真实机械臂。

## 与机械臂控制相关的安全规则
- `完整实机实验` 必须要求用户明确确认真实机械臂已连接。
- 用户没有连接机械臂时，只能生成理论结果和图片，不应执行实机运动。
- 新脚本应继续检查软限位、速度、轨迹起止姿态和用户确认。
- 本阶段新增内容不应破坏已有仿真功能。

## FR5 同步记录
- 曾重新读取 `/home/fengyeshan/fr5_project`，发现对方已经加入 `initialAngles` 和 `--initial-angles-deg` 等初始角相关改动。
- 我们的前端副本已经同步这些仿真侧改动，同时保留了本项目新增的运动学实验页签。
- 后续如果对方继续修改 FR5 原始前端，不能直接覆盖我们的副本，需要做差异比对后选择性同步。

## 输入框问题处理记录
- 用户反馈：总时长必须输入类似 `几.001` 的值，初始角度也存在奇怪限制；并指出角速度中只有 `J1/J2/J3` 的设置有问题。
- 已修改文件：
- `frontend_kinematics_work/kinematics_web/templates/index.html`
- `frontend_kinematics_work/kinematics_web/static/app.js`
- 已做改动：
- `运动学实验` 的 `kinematicsDuration` 从 `step="0.1" min="0.001"` 改为 `step="any" min="0.001"`，避免浏览器要求 `14.001` 这类值。
- `Chrono 仿真` 的 `.initial-angle` 改为 `step="any"`，允许任意小数初始角。
- `运动学实验` 的 `.kin-initial` 改为 `step="any"`，允许任意小数初始角。
- `运动学实验` 的角速度列增加 `speedStep`，只有 `J1/J2/J3` 使用 `step="any"`，`J4/J5/J6` 保持 `step="0.001"`。
- 修改后执行过 `node --check static/app.js`，结果通过。
- 用户随后反馈“修改后依旧还有问题”，本阶段没有继续修改，已要求把当前状态写入日志。

## 当前未解决问题
- 输入框异常仍未完全解决。
- 下一次接手时，不要默认认为输入框问题已经修好。
- 优先确认用户看到问题的具体字段、浏览器提示和当前页面是否已刷新到最新静态文件。
- 需要重点检查仍有固定 `step` 的字段：
- 运动学页签的 `开始时间`、`结束时间`：仍是 `step="0.1" min="0"`。
- 运动学页签的 `启动平滑时间`：仍是 `step="0.01"`。
- 仿真页签的 `总时长`、`仿真步长`、`状态保存间隔` 等仍有固定 `step`。
- 如果问题来自浏览器原生 number input 校验，应结合实际 DOM 和提交时报错定位，不要只看源码推测。

## 已验证事项
- `node --check static/app.js` 通过。
- 之前 `python3 -m py_compile app.py` 通过。
- 运动学 `theory-only` 测试曾通过。
- 短 Chrono 仿真曾接受 `initialAngles` 输入。
- Chrono 图形运行曾出现 `Failed to create the video driver - giving up`，更像是图形驱动或显示环境问题，不是前端 payload 问题。

## 重要注意事项
- `fr5_project` 是原始来源，不是本项目的修改位置。
- 本项目的新前端副本与 FR5 原始前端不是同一个文件夹，所以在副本里的修改不会影响原始 FR5 前端。
- 两个前端是否能同时打开，取决于它们监听的端口是否冲突；本项目副本默认使用 `8090`。
- 机械臂控制不是通过前端端口直接完成，而是由 Web 后端调用 Python 控制脚本，再由脚本与机械臂通信。
- 用户当前没有机械臂连接，不能进行真实运动验证。

## 后续建议
- 继续定位输入框异常，必要时统一把用户会手动输入的小数型字段改成 `step="any"`，只在后端做范围和安全校验。
- 给运动学页签增加更明确的输入校验提示，避免只依赖浏览器默认 number input 报错。
- 保持 `Chrono 仿真` 和 `运动学实验` 两条功能线共存，不要因为新增机械臂控制而删除原有仿真功能。
- 后续同步 FR5 改动时，先读取并比较差异，再只同步非冲突部分。
- 如果用户后续连接真实机械臂，再重新确认实机执行流程、机械臂状态、工作空间安全和急停条件。

## 后续补充记录（2026-06-01）

### 当前版本分工
- 稳定版前端：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web`
- 稳定版地址：`http://127.0.0.1:8090/`
- 开发版前端：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev`
- 开发版地址：`http://127.0.0.1:8091/`
- 后续前端新功能、新界面、新交互默认修改开发版，不直接改稳定版。
- 版本分工详见 `frontend_kinematics_work/frontend_version_record.md`。

### 输入框和结果显示问题的后续处理
- 默认六关节速度已统一为 `0`。
- 按钮加减步长已调整为更正常的值，并增加数字归一化，避免长小数尾巴。
- 总时长等输入项通过按钮调整时不再出现异常小数跳变。
- 运动学结果区新增 `清空当前显示`，只清除页面显示，不删除结果文件。
- 运动学结果图展示已过滤为关节中心总速度对比和 J1-J6 速度分量对比相关图片。

### 仿真画面问题的后续处理
- 仿真无画面的主要原因确认是 `DISPLAY` 不一致。
- 当前启动链路统一使用 `FR5_CHRONO_DISPLAY=:104`、`FR5_VNC_PORT=5901`。
- 已按 FR5 的启动方式更新本项目启动/停止脚本，但保留了运动学实验功能。
- 已用短仿真验证：`returnCode: 0`、`latestFrame: true`、`frame_index: 40`。

### 开发版创建
- 已从稳定版复制 `kinematics_web_dev`。
- 复制时排除了 `logs/`、`web_runs/`、`kinematics_results/`、`kinematics_job_logs/` 和 `__pycache__/`。
- 开发版默认端口为 `8091`，脚本路径已改为开发版目录。
- 8090 稳定版和 8091 开发版已验证可以同时运行。
