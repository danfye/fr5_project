# FR5 Chrono Kinematics Lab

面向法奥 FR5 机械臂的运动学实验与虚拟仿真工作台。项目提供轨迹生成、理论运动学、
虚拟仿真、误差对比和浏览器实验界面；同时保留原始实机控制脚本（本机未启用实机控制）。

2026-12-14 已从补充包 `fr5_missing_from_github_20261210.zip` 恢复 `fr5_rebuild/`，
并将 Project Chrono 8.0 的最小运行库和许可证纳入 `fr5_rebuild/vendor/chrono8/`；
理论计算、虚拟仿真和页面渲染均已在本机走通，虚拟仿真默认使用 Chrono 8 引擎，
如遇运行库加载错误，可指定 `FR5_SIM_ENGINE=preview`。

[2026-12-15 项目审查报告](sim_render_work/项目审查报告_20261215.md)记录了 13 项测试、方案 1 数值和页面截图。
**教学提示**　加速度题可能选中停转时的差分峰值。方案 1 讲解匀速圆周运动时请取 1–9 s 区间。

## 快速开始

在仓库根目录（`fr5_project/`）执行：

```bash
python3 -m pip install -r fr5_rebuild/requirements.txt   # 已有依赖时可跳过
FR5_BACKGROUND=1 fr5_rebuild/run_local.sh                 # 默认 127.0.0.1:8094
```

浏览器打开 <http://127.0.0.1:8094/>。页面提供理论计算和虚拟仿真，不会连接真实机械臂。
停止服务：

```bash
fr5_rebuild/stop_local.sh
```

也可以使用维护中的 8094 启动脚本或启动器（两者都会自动使用恢复版仿真适配器）：

```bash
frontend_kinematics_work/kinematics_web_8094/start_kinematics_web.sh
# 使用同目录的 stop_kinematics_web.sh 停止。也可选择以下启动器命令
python3 fr5_launcher/fr5_launcher.py start
python3 fr5_launcher/fr5_launcher.py status
python3 fr5_launcher/fr5_launcher.py stop
```

启动器配置 `fr5_launcher/config.json` 使用相对 `home_root`（`.`，按启动器脚本所在目录的父目录解析），
`web_project_rel` 指向 `kinematics_web_8094`，端口为 8094。启动脚本从自身位置推导仓库根目录，
无需修改代码中的绝对路径。

## 引擎与配置

- `FR5_SIM_ENGINE=auto`（默认）：`run_local.sh` 找不到 `pychrono` 包时使用预览。若找到包但原生库加载失败，脚本会退出，此时请显式指定 `preview`。
- `FR5_SIM_ENGINE=chrono` 或 `preview`：强制指定引擎。本机当前 `auto` 会选中 Chrono 8。
- `run_local.sh` 用 `FR5_WEB_PORT` 和 `FR5_PYTHON`，8094 的 `start_kinematics_web.sh` 用 `WEB_PORT` 和 `FR5_WEB_PYTHON`。两个入口均默认监听 `127.0.0.1:8094`。

仓库自带的 Chrono 8.0 运行库由启动脚本、仿真进程和测试自动加载，不需要全局安装或
修改 `.pth`；说明见 [fr5_rebuild/README.md](fr5_rebuild/README.md) 和
[fr5_rebuild/vendor/chrono8/README.md](fr5_rebuild/vendor/chrono8/README.md)。
如果运行库在当前平台无法加载，`preview` 引擎仍可完成理论计算、虚拟仿真和页面渲染；
它不需要 Docker、Xvfb、x11vnc 或 noVNC。

## 功能与入口

- 理论计算：页面执行模式选择“只生成理论结果”，或直接调用 `run_fr5_web_input_kinematics_experiment_sync_ready.py --mode theory-only`。
- 虚拟仿真：页面“开始实验”同时启动仿真和理论任务；仿真输出 `state.json`、`latest.jpg`、
  `kinematics.csv`、速度/加速度 CSV 和曲线图。
- 理论验证题：位置、速度、加速度三类 X/Z 分量题目及判定接口。
- 兼容网页版本：`kinematics_web_8094` 为当前维护版本；8090–8093 作为历史参考保留。
- 仿真与渲染交接记录：[sim_render_work/README.md](sim_render_work/README.md)、
  [sim_render_work/本机运行与复现手册.md](sim_render_work/本机运行与复现手册.md)。

## 测试与校验

```bash
cd fr5_rebuild
FR5_KINEMATICS_PROJECT_ROOT="$(cd .. && pwd)" python3 -m unittest discover -v
cd ..
python3 -m compileall -q .
python3 run_kinematics_experiment.py --help
python3 fr5_launcher/fr5_launcher.py check
```

本机使用上述命令，13 项测试全部通过。省略 `FR5_KINEMATICS_PROJECT_ROOT` 会跳过标定链差分测试。

## 依赖补全说明

| 依赖 | 本机状态 | 说明 |
| --- | --- | --- |
| numpy / matplotlib / pandas / Pillow / PyBullet | 已安装 | 记录在 `fr5_rebuild/requirements.txt`，可从 PyPI 安装 |
| Project Chrono release 8.0（PyChrono） | 最小核心运行库已随仓库提供 | 位于 `fr5_rebuild/vendor/chrono8/`（含 BSD-3-Clause 许可证，Linux x86_64/Python 3.12 构建）；不兼容时请指定 `FR5_SIM_ENGINE=preview`；源码重建步骤见 `fr5_rebuild/README.md` |
| Docker / Xvfb / x11vnc / noVNC | 未使用 | 恢复版本的网页适配器不需要；历史 C++ 容器链路才需要 |
| FreeCAD / OpenCASCADE Python 绑定 | 默认不安装 | 网格已从 STEP 导出并随仓库提供；仅重新提取网格（`extract_step.py`）时才需要 |
| 机械臂 SDK `akai_fr_xmlrpc` | 未安装，实机控制未启用 | 需要向厂商/原开发机获取；实机相关配置和接入条件见 [实机控制依赖与配置说明.md](实机控制依赖与配置说明.md) |

## 项目内容与目录

- `run_*.py`、`generate_*.py`、`calculate_*.py`、`compare_*.py`：轨迹、理论运动学和对比工具
- `frontend_kinematics_work/`：网页前端及历史版本副本
- `fr5_rebuild/`：恢复版仿真、Chrono 模型、PyBullet 渲染、网页适配器、测试与网格资源
- `fr5_rebuild/vendor/chrono8/`：随仓库分发的 Project Chrono 8.0 最小核心运行库和许可证
- `fr5_launcher/`：启动与迁移工具
- `simulation_assets/`：补充包中的 STEP 输入、远程素材、历史结果和归档清单
- `sim_render_work/`：仿真与渲染方向的现状、复现手册、工作日志和截图证据
- `机械臂控制规划日志.md`：项目总体规划与实验约束
- `frontend_kinematics_work/frontend_version_record.md`：前端版本记录

## 实机安全说明

项目保留了真实 FR5 机械臂控制脚本，但本机恢复服务明确拒绝同步实机控制和移动实机。
在安装厂商 SDK、确认机械臂周围无人无障碍、急停可用并核对关节限位和速度参数之前，
不要运行实机控制脚本。当前 `akai_fr_xmlrpc` 替身只用于让理论流程不依赖实机库。
所需 SDK、接口、网络/控制器配置和安全检查清单见
[实机控制依赖与配置说明.md](实机控制依赖与配置说明.md)。

## 版本库与运行产物

仓库纳入源码、配置、文档、网格/STEP 素材、Chrono 最小运行库（含许可证）、历史验证快照和 `fr5_rebuild/verified_*` 证据；
运行日志、`web_runs/`、`kinematics_results/`、缓存和临时文件由 `.gitignore` 忽略。
大型原始 C++ Chrono 工程、Docker 镜像和厂商机械臂 SDK 仍未纳入本仓库，属于已记录的外部依赖；
其中实机 SDK 的获取和配置要求见 [实机控制依赖与配置说明.md](实机控制依赖与配置说明.md)。
