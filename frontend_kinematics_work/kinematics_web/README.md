# Kinematics Web Stable

当前可用稳定版前端，保留 `fr5_project` 现有 Chrono 仿真控制功能，并新增运动学实验入口。后续日常修改优先在开发版 `../kinematics_web_dev` 中进行，本目录用于保留当前已验证状态。

## 边界
- 不修改 `/home/fengyeshan/fr5_project`。
- Chrono 可执行文件和库从 `/home/fengyeshan/fr5_project` 只读使用。
- 新服务的运行结果写入本目录下的 `web_runs/`、`kinematics_results/` 和 `logs/`。
- 默认端口：`8090`，避免占用原 FR5 前端的 `8080`。
- 启动脚本使用 `FR5_CHRONO_DISPLAY=:104` 和 `FR5_VNC_PORT=5901`，复用或启动 noVNC 仿真画面服务。
- 本目录是当前稳定版；继续做前端实验时优先修改 `/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev`。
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

运动学实验页现在使用 FR5 前端风格输入：初始关节角、六关节角速度、开始时间、结束时间和总时长。后端会调用 `/home/fengyeshan/my_python_project/run_fr5_web_input_kinematics_experiment.py` 先生成 8ms 轨迹，再调用原有 `run_kinematics_experiment.py` 输出理论结果；选择完整实机实验时才会进入机械臂执行和理论/实际对比流程。

## FR5 仿真同步

已同步 `/home/fengyeshan/fr5_project` 在 2026-06-01 的仿真前端更新：仿真输入包含 `initialAngles`，后端会把它传给 Chrono 的 `--initial-angles-deg`；仿真预览使用 `latest.jpg` 和 `/api/stream/<job_id>` 轻量帧流；速度面板显示 `joint_endpoint_speeds_m_s` 关节端点线速度。

## 当前稳定版记录

2026-06-01 已验证当前版本可用：

- 默认六关节角速度为 `0`。
- 输入按钮加减使用正常步长，并对数字做归一化，避免长小数尾巴。
- 运动学结果区的 `清空当前显示` 只清除页面显示，不删除文件夹里的结果文件。
- 运动学结果展示只返回关节中心总速度对比图和 J1-J6 速度分量对比图相关结果。
- 仿真无画面问题已通过统一 `DISPLAY=:104`、`VNC_PORT=5901` 修复。
- 2 秒短仿真验证结果：`returnCode: 0`、`latestFrame: true`、`frame_index: 40`。

更多版本分工记录见：

```text
/home/fengyeshan/my_python_project/frontend_kinematics_work/frontend_version_record.md
```

## 仿真适配脚本

`trajectory_to_fr5_web_control.py` 不修改 `fr5_project`，只读取运动学轨迹并输出 FR5 网页仿真参数：

```bash
python3 trajectory_to_fr5_web_control.py kinematics_results/<实验目录>/trajectory.txt
```

当前 FR5 网页仿真接口只接受每个关节一个角速度、开始时间和结束时间，不能直接读取逐点轨迹，也没有显式初始关节角输入。因此该脚本第一版是恒速近似适配，不是完整逐点轨迹复现。

## 启动

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web
./start_kinematics_web.sh
```

浏览器打开：

```text
http://127.0.0.1:8090/
```

开发版地址：

```text
http://127.0.0.1:8091/
```

后续前端实验优先进入开发版目录：

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_dev
./start_kinematics_web.sh
```

## 停止

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web
./stop_kinematics_web.sh
```
