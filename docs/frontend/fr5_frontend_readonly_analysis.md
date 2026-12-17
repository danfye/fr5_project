# fr5_project 前端只读分析

## 来源与限制
- 只读参考目录：`/home/fengyeshan/fr5_project`
- 前端页面：`/home/fengyeshan/fr5_project/index.html`
- 后端服务：`/home/fengyeshan/fr5_project/app.py`
- 启动脚本：`/home/fengyeshan/fr5_project/start_fr5_web_live.sh`
- 本次分析不修改 `fr5_project` 中任何文件。
- 后续运动学前端相关工作放在：`/home/fengyeshan/my_python_project/frontend_kinematics_work`

## 当前本地前端分支

截至 2026-06-01，`frontend_kinematics_work` 下已分成两个本地前端：

- 稳定版：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web`，端口 `8090`。
- 开发版：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev`，端口 `8091`。

后续前端实验优先修改开发版。稳定版用于保留当前已验证状态。`fr5_project` 仍然只读，不作为修改目标。

## 整体结构
该前端不是 React、Vue 或 Vite 工程，而是一个单文件 HTML 前端配合 Python HTTP 服务的页面。

主要结构：
- `index.html`：包含页面结构、CSS 样式和 JavaScript 逻辑。
- `app.py`：用 `ThreadingHTTPServer` 提供页面、API、noVNC 资源和 WebSocket-VNC 代理。
- `start_fr5_web_live.sh`：启动 noVNC/Chrono 相关服务，再启动 `python3 app.py`。

## 页面实现了什么
页面标题为 `FR5 Chrono 仿真控制页面`，核心用途是通过浏览器控制 FR5 Chrono 仿真，并查看仿真过程和结果。

当前前端实现的功能：
- 展示 FR5 Chrono 控制说明。
- 输入六个关节 J1-J6 的角速度、开始时间和结束时间。
- 输入仿真总时长、仿真步长、状态保存间隔、画面刷新率、关节限位和碰撞安全间隙。
- 点击“开始仿真”后，把表单参数通过 `POST /api/start` 发给后端。
- 点击“停止仿真”后，通过 `POST /api/stop` 停止当前仿真。
- 每 1 秒请求 `GET /api/status`，刷新仿真状态。
- 每 3 秒请求 `GET /api/log`，读取运行日志。
- 在右侧显示当前状态、结果、仿真时间和帧序号。
- 显示当前六个关节速度。
- 通过 iframe 加载 noVNC 页面，显示 Chrono 仿真画面。
- 支持“新窗口打开画面”和“重新连接画面”。
- 当后端检测到碰撞或参数不可实现时，在页面上显示错误原因、实体对和距离。
- 仿真结束后显示关节速度曲线图片。
- 仿真结束后提供关节速度 CSV 下载链接。

## 前端输入参数
前端收集的主要参数：
- `speeds`：六个关节角速度，单位 `rad/s`。
- `starts`：六个关节开始运动时间，单位 `s`。
- `ends`：六个关节结束运动时间，单位 `s`。
- `duration`：仿真总时长。
- `stepDt`：仿真步长。
- `frameInterval`：状态保存间隔。
- `renderFps`：画面刷新率。
- `jointLimitDeg`：关节限位角度。
- `collisionCheckInterval`：碰撞检测间隔，前端固定传 `0.02`。
- `collisionClearance`：碰撞安全间隙。

## 后端接口
`app.py` 提供的主要接口：
- `GET /`：返回 `index.html`。
- `GET /novnc/...`：返回 noVNC 页面资源。
- `GET /websockify`：WebSocket 到 VNC 的代理。
- `GET /api/status`：返回当前仿真运行状态、最新帧、速度图、CSV 链接和 `state.json` 内容。
- `GET /api/log`：返回当前仿真日志末尾内容。
- `GET /api/frame/<job_id>`：返回当前仿真最新画面 `latest.png`。
- `GET /api/velocity_plot/<job_id>`：返回关节速度曲线图。
- `GET /api/velocity_csv/<job_id>`：返回关节速度 CSV。
- `POST /api/start`：接收前端 JSON 参数并启动 Chrono 仿真。
- `POST /api/stop`：停止当前仿真。

## 后端启动仿真的方式
`POST /api/start` 后，后端会：
- 校验六个关节速度、开始时间、结束时间。
- 校验总时长、步长、刷新率、关节限位和碰撞安全间隙。
- 选择 `build_web` 下的 Chrono 可执行文件，若不存在则使用 `build` 下的备用可执行文件。
- 在 `web_runs/<job_id>` 下创建本次运行目录。
- 通过 `docker run` 启动 Chrono 可执行程序。
- 将参数转换为命令行参数传给 Chrono，例如 `--joint-speeds`、`--start-times`、`--end-times`、`--duration`、`--step-dt`、`--frame-dir`。
- 运行过程中写入日志、状态文件、最新帧图片、关节速度 CSV。

## 对运动学前端的参考价值
该前端目前偏向 Chrono 仿真控制，不是现有 `my_python_project` 运动学实验流程的前端，但有很强参考价值。

可复用的设计思路：
- 左侧输入参数，右侧显示状态和结果。
- 用表格输入 J1-J6 参数。
- 用 `fetch` 调用后端 API。
- 用定时轮询刷新状态。
- 用状态卡片显示当前运行状态。
- 用日志框显示运行信息。
- 用图片区域显示计算结果图。
- 用下载链接提供 CSV 结果。
- 后端以运行目录组织每次实验结果。

需要为运动学前端新增或改造的方向：
- 把输入从“角速度、开始时间、结束时间”扩展为运动学实验所需的起点、终点、轨迹类型、加速时间、匀速时间、减速时间等参数。
- 增加理论运动学计算入口，调用 `calculate_fr5_joint_centers_draft.py` 或后续稳定模型。
- 增加实际运动学实验入口，关联 `run_kinematics_experiment.py`。
- 展示理论关节角、实际关节角、关节角速度、关节中心速度和 XYZ 分量对比图。
- 显示实验元数据，包括轨迹文件、模型来源、草稿模型说明、起终点误差。
- 保留机械臂实机运动前的安全确认逻辑。
- 明确区分“只生成理论结果”和“执行完整实机实验”两种模式。

## 当前结论
`fr5_project` 中已有前端已经实现了一个完整的仿真控制闭环：参数输入、启动仿真、停止仿真、状态轮询、日志读取、noVNC 画面显示、碰撞提示、速度曲线和 CSV 下载。

它还没有直接实现 `my_python_project` 中运动学实验的前端流程。下一步应在 `frontend_kinematics_work` 中基于这个结构设计新的运动学前端，而不是修改 `fr5_project`。
