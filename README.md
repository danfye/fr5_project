# FR5 机械臂理论力学实验平台

面向法奥 FR5 六轴协作机械臂的理论力学教学实验平台。项目提供轨迹生成、理论运动学、
虚拟仿真（Project Chrono 8 求解电机驱动的 CAD 装配体运动学 + PyBullet 离屏渲染）、理论与仿真对比，以及浏览器实验页面（端口 8094）；
实机部分已在实验室主机 sjtu01 上接通真实 FR5，并完成了一次运动学实验（见 [FR5实机联调报告](docs/hardware/FR5实机联调报告_20261217.md)）；
可以读出的物理量及其含义、单位和准确性见 [FR5实机物理量手册](docs/hardware/FR5实机物理量手册.md)。

实验总纲见 [机械臂理论力学实验.md](机械臂理论力学实验.md)（发给学生的正式文档），三个实验的实验手册在 [docs/experiments/实验手册/](docs/experiments/实验手册/)，三个实验、标定和桌面软件的当前规划见 [实验设计与软件规划](docs/planning/实验设计与软件规划.md)，全部文档见 [docs/README.md](docs/README.md)。

## 实验与实现状态

| 实验 | 内容 | 仓库现状 |
| --- | --- | --- |
| 实验一（静力学） | 开孔板挂砝码，末端平行力系的简化与平衡验证（六维力传感器） | 桌面软件已有 9 步：选工况、手算、理论、Chrono 静力仿真、传感器标定（学生做）、挂砝码读数、三方对照、报告；教师的标定在软件的教师维护里做（[标定规程](docs/hardware/六维力传感器标定规程.md)）。目前只用模拟的机械臂和传感器验证过，开孔板、转接件和挂钩到位后再做实测；实验手册已写 |
| 实验二（运动学） | 机械臂上给定点 J4 的位置、速度、加速度 | 桌面软件「机械臂理论力学实验平台」（`src/desk/`）已有实验二的 8 步：选工况、手算、理论、Chrono 仿真、按住运行实机、三方对照、报告；2026-12-20 在 sjtu01 上经桌面软件跑了工况 A、B 各 3 次，全部合格。8094 页面仍可用（理论、仿真、答题），下一轮退役 |
| 实验三（动力学） | 推板推沙：不同深度、倾角、速度下的推沙阻力与力矩 | 理论和 SPH 仿真已完成（2026-12-24，砂参数为假设值），软件中 8 个工况的平均水平阻力与理论相差 −2% 到 +21%（5 mm 间距；3.33 mm 间距算过的四种为 0 到 +15%），见 [推板推沙理论与仿真对照](docs/experiments/推板推沙理论与仿真对照.md)；桌面软件已有 8 步：选两个工况、手算、理论、看仿真（三维沙粒可转可剖）、按住推沙、对照、报告。目前只用模拟的机械臂、传感器和沙验证过，推板、沙箱和沙参数到位后再做实测；实验手册已写 |

**教学提示**：理论加速度是解析值，方案 1 的加速度题取匀速段 t = 5.072 s 的法向加速度（问题 P-1 已修复，见[仿真 README](docs/sim_render/README.md) 的已知问题表）。实测加速度不能直接读出，由关节角拟合得到，见[物理量参考](docs/experiments/理论仿真实测物理量参考.md)第 4 节。

## 目录结构

```text
.
├── README.md                 本文件
├── 机械臂理论力学实验.md      实验总纲（正式文档，docx 由它生成）
├── AGENTS.md                 编码代理（Codex/Claude 等）的仓库约定
├── pyproject.toml            fr5lab 包的安装描述（依赖文件会以可编辑方式安装它）
├── src/                      代码
│   ├── fr5lab/               核心包：关节中心模型与正运动学、基点法（指导书 §4.2）、轨迹与解析角速度、差分与 CSV
│   │   ├── robot/            实机接口：20004 状态读取（控制器时间）、XMLRPC 指令与预检、控制器地址和工具参数
│   │   ├── ft.py             六维力传感器：坐标系、清零与板重补偿、读数的统计
│   │   ├── experiments/statics/     实验一：理论、工况、手算、三方对照、传感器标定的计算
│   │   ├── experiments/kinematics/  实验二：理论、实测、数据记录表 4.2-1～4.2-7、理论与平台对比，运行入口 run / web_input
│   │   └── experiments/dynamics/    实验三：推板推沙的理论、手算、推板路径、SPH 结果库与对照
│   ├── robot/                实机工具：只读探针、小幅运动检查、MoveJ 到指定角度
│   │   └── vendor/akai_fr_xmlrpc/  厂商 SDK（MIT，案例包 V20260424，与控制器 v3.9.4 匹配，含本地补丁）
│   ├── sim/                  虚拟仿真：simulate.py、Chrono 模型与运动学求解（chrono_solve.py）、渲染、碰撞、单元测试
│   │   ├── assets/           STL 网格、geometry.json；step/ 为原始 STEP 模型
│   │   └── vendor/chrono8/   随仓库分发的 Project Chrono 8.0 最小运行库（BSD-3-Clause）
│   ├── desk/                 桌面软件：app.py（PySide6 外壳）、fr5desk/（aiohttp 后端、运动线程、门控）、static/（前端）
│   ├── web/                  8094 实验页面：app.py 为服务入口，fr5web/ 为服务端包，templates/、static/、assets/ 为页面
│   └── launcher/             启动器 fr5_launcher.py（check / start / stop / status / logs / desk）
├── scripts/                  启停与安装脚本：start_desk.sh、start_desk_demo.sh（演示）、start_web.sh / stop_web.sh、systemd 用户服务模板、install_robot_sdk.sh、build_chrono8_runtime.sh
├── tests/                    仓库级测试：fr5lab 单元测试、模型/轨迹黄金值、theory-only 输出、8094 与桌面软件的接口契约
├── docs/                     分类文档：experiments、hardware、sim_render、frontend、planning、tools，配图与生成脚本在 figures/
└── work/                     结果：verified/、remote_materials/、samples/ 入库；其余运行产物不入库
```

## 快速开始

### 1. 环境要求

- Linux x86_64，glibc ≥ 2.17，libstdc++ 来自 GCC 9 或更新版本（Ubuntu 20.04、22.04、24.04 和 Debian 11、12 都满足）；Turing（Ubuntu 22.04）和 sjtu01（Ubuntu 20.04）已实测。
- CPython 3.12：随仓库提供的 Chrono 8 运行库只为 3.12 编译。Ubuntu 22.04 自带 Python 3.10，请用下面的 conda 方式；
  Ubuntu 24.04 自带 3.12，两种方式都可以。
- 其他平台或 Python 版本只能用 `FR5_SIM_ENGINE=preview`（PyBullet 预览，不含 Chrono 模型），未实测。

### 2. 安装 Python 依赖（二选一，在仓库根目录执行）

方式 A：conda（推荐）。全部是 conda-forge 预编译包，不需要编译器，新建环境约 1 分钟。

```bash
conda env create -f src/sim/environment.yml
conda activate fr5-local
```

方式 B：pip + venv。PyPI 没有 Python 3.12 的 pybullet 预编译包，pip 会从源码编译，
需要 gcc/g++ 和 Python 3.12 头文件（12 核机器编译约 1 分钟）。

```bash
sudo apt install build-essential python3.12-dev python3.12-venv   # Ubuntu 24.04 示例
python3.12 -m venv ~/.venvs/fr5 && . ~/.venvs/fr5/bin/activate
python3 -m pip install -r src/sim/requirements-lock.txt
```

两种方式都会一并安装仓库自带的机械臂 SDK `akai_fr_xmlrpc`，并以可编辑方式安装本仓库的 `fr5lab` 包（之后改动 `src/fr5lab` 无需重装）。已有环境只需在仓库根目录补装一次：`python3 -m pip install --no-deps -e .`。依赖文件的分工见下文[依赖](#依赖)。

### 3. 启动

桌面软件（需要 PySide6、qt6-webengine、aiohttp、tomli-w，`environment.yml` 已列入）：

```bash
scripts/start_desk.sh                  # 打开「机械臂理论力学实验平台」窗口；也可用 python3 src/launcher/fr5_launcher.py desk
scripts/start_desk_demo.sh             # 演示：同一个软件，机械臂、传感器、砝码和沙都是模拟的，不会连接真实机械臂
```

没有工位配置（`~/.config/fr5/station.toml`，模板 `src/desk/station.example.toml`）时软件只做理论和仿真；实机一步需要 `robot.enabled = true`。
会话记录在 `work/desk/sessions/`（演示的在 `work/desk_demo/`），日志追加到 `work/logs/desk.log`。界面与安全设计见[界面规格](docs/frontend/桌面实验软件界面规格.md)。

8094 页面：

```bash
scripts/start_web.sh                   # 后台启动，默认监听 127.0.0.1:8094；--foreground 在前台运行
scripts/stop_web.sh                    # 停止
python3 src/launcher/fr5_launcher.py check    # 检查环境；还有 start / stop / status / logs
```

脚本使用当前环境的 `python3`；不激活环境时，用 `FR5_PYTHON=/path/to/python` 指定解释器。日志在 `work/logs/web_8094.log`。
用浏览器打开 <http://127.0.0.1:8094/>。页面默认只提供理论计算和虚拟仿真，不会连接真实机械臂；
在连接机械臂的主机上设置 `FR5_ENABLE_REAL_ROBOT=1` 后，页面才出现"完整实机实验"（仍需勾选确认）。
长期运行可用 systemd 用户服务：`scripts/install_user_service.sh`（模板 `scripts/fr5-8094.service`）。

不经过网页，也可以直接在命令行跑理论计算（theory-only 不需要 SDK）：

```bash
python3 -m fr5lab.experiments.kinematics.web_input \
  --experiment-name cli_check --mode theory-only \
  --initial 0,-90,90,0,20,0 --joint-speeds 0,0.0523599,0,0,0,0 \
  --start-times 0,0,0,0,0,0 --end-times 0,1,0,0,0,0 --duration 2
```

结果默认写入 `work/运动学实验结果/`：理论 CSV 与图，以及指导书 §4.2 的数据记录表 `tables_4_2.md`（表 4.2-1～4.2-7，默认目标点 J4，`--point`、`--table-time` 可改）。加 `--chrono` 时再用 Chrono 8 求解同一轨迹，写出 `chrono_joint_centers.csv`，在 `comparison/` 中与理论对比，没有实测时数据记录表的平台列取仿真值；Chrono 需要 Linux x86_64、glibc ≥ 2.17、CPython 3.12，失败只给出警告。`run --profile cycloidal --total-time T` 生成加速度连续的摆线轨迹，用于加速度的理论-仿真-实测对照；实测结果另有局部二次拟合的 `actual_joint_centers_filtered.csv`（`--accel-window`，默认 ±144 ms，按 2026-12-19 实机结果选定），`comparison/acceleration_compare.png` 画出目标点加速度的各条曲线，`python3 -m fr5lab.experiments.kinematics.acceleration_check RUN_DIR...` 比较滤波窗口和重复运行（见[物理量参考](docs/experiments/理论仿真实测物理量参考.md)）。完整的复现步骤和基准值见[本机运行与复现手册](docs/sim_render/本机运行与复现手册.md)。

## 引擎与配置

- `FR5_SIM_ENGINE=auto`（默认）：能加载随仓库提供的 Chrono 8 时用 `chrono`（运动学求解），否则用 `preview`（基点法解析值，PyBullet 渲染）。
  指定 `chrono` 而加载失败时服务直接退出并说明原因。页面标题显示实际使用的引擎。
- `FR5_WEB_HOST`、`FR5_WEB_PORT`（默认 `127.0.0.1:8094`）、`FR5_PYTHON`、`FR5_KINEMATICS_PYTHON`（理论与实验子进程的解释器，默认同服务）。
- `FR5_ENABLE_REAL_ROBOT=1`：允许页面发起实机运动（默认关闭）。控制器地址仍由 `FR5_ROBOT_IP` 或 `fr5lab.robot.config` 决定。

## 测试与校验

```bash
python3 -m unittest discover -s tests -v
(cd src/sim && python3 -m unittest discover -v)
python3 -m compileall -q src
python3 -m fr5lab.experiments.kinematics.run --help
python3 src/launcher/fr5_launcher.py check
```

`tests/` 共 550 项：文档一致性（入库 Markdown 的相对链接；正式 docx 与总纲 md 一致；三份实验手册的 docx 与 md 一致，公式、图、表编号和引用完整，算例与表中的数字和 `fr5lab` 相同；未装 python-docx 时跳过），fr5lab 单元测试（基点法与正运动学差分、手算结果对照，解析角速度，摆线轨迹，ServoJ 逐步速度检查，局部多项式拟合与实测加速度检查，文件读写，数据记录表的手算对照，理论与平台的滞后和误差，三方对照图（论文风格、误差与滞后汇总、rcParams 不外泄），`--chrono` 的对比、失败处理和参数冲突，20004 分帧与读取、按控制器时间的实测运动学、ServoJ 定时与停顿、跨会话的 ServoJ 计数，用本地虚拟控制器跑通的 full 模式流程，SDK 补丁的有限重试与超时，网页任务命令与实机开关，均不需要机械臂），以及重构必须保持的行为——模型和轨迹黄金值、theory-only 输出与方案 1 基准、8094 网页接口契约（在空闲端口启动临时服务，含理论与仿真的显式关联、实机开关和重启后恢复，约 15 s，结束后删除写到 `work/` 的产物）；实验一、三的理论、手算、标定、推沙路径、读数换算和仿真结果库（`test_statics`、`test_dynamics_*`、`test_arm_path`）；桌面软件（`test_desk_*`：三个实验各经 HTTP 和离屏窗口走完全程，站点配置、门控、运动层的上膛与停止斜坡、心跳与外壳断开、后端 HTTP/WS 契约、关闭不等待已开的连接，用虚拟控制器；Qt 页面测试在 offscreen 下启动外壳并模拟「按住运行」，缺 PySide6、aiohttp 或 SDK 时跳过）。`src/sim` 有 21 项单元测试，其中 Chrono 求解 7 项（与基点法理论对照、快速运动、大位姿、不收敛报错、命令行输出）；未能导入 PyChrono 时 8 项 Chrono 测试跳过（`tests/` 中 1 项）。
`src/robot/` 里的脚本是实机工具（只读探针、冒烟测试、MoveJ），不属于单元测试，不要在未连接并清空工作空间的机械臂时运行。

## 依赖

| 依赖 | 状态 | 说明 |
| --- | --- | --- |
| numpy / matplotlib / Pillow / PyBullet | 必需 | 安装方式见[快速开始](#快速开始)，依赖文件分工见下表 |
| Project Chrono 8.0（PyChrono） | 随仓库提供 | `src/sim/vendor/chrono8/`，Linux x86_64 + CPython 3.12；不兼容时用 `preview` 引擎，重建方法见[仿真模块说明](docs/sim_render/仿真模块说明.md) |
| FreeCAD / OpenCASCADE | 可选 | 只有用 `src/sim/extract_step.py` 从 STEP 重新导出网格时才需要 |
| `fr5lab`（本仓库 `src/fr5lab`） | 随仓库提供 | 由三个依赖文件以可编辑方式安装（`pyproject.toml`）；网页、仿真和运行脚本都从它导入模型与运动学 |
| 厂商 SDK `akai_fr_xmlrpc` | 随仓库提供 | `src/robot/vendor/akai_fr_xmlrpc/`（MIT，与控制器 v3.9.4 匹配），随上面的依赖一起安装；单独重装用 `scripts/install_robot_sdk.sh`。见[实机控制依赖与配置说明](docs/hardware/实机控制依赖与配置说明.md) |

Python 依赖文件都在 `src/sim/`，覆盖整个仓库（fr5lab、sim、web、robot）：

| 文件 | 内容 | 用途 |
| --- | --- | --- |
| `environment.yml` | conda-forge 预编译包，Python 固定 3.12 | conda 安装，不需要编译器 |
| `requirements-lock.txt` | 实测通过的全部包的精确版本（含间接依赖） | pip 安装，结果可复现 |
| `requirements.txt` | 直接依赖及最低版本 | 升级依赖时重新生成锁定文件的输入 |

新增或升级依赖时，三个文件一起改：先改 `requirements.txt` 和 `environment.yml`，再按 `requirements-lock.txt`
开头的方法在干净的 Python 3.12 venv 中重新生成锁定文件，跑通单元测试和[本机运行与复现手册](docs/sim_render/本机运行与复现手册.md)
中的网页检查后一起提交。

## 实机安全

`src/robot/` 中的部分脚本和 `python3 -m fr5lab.experiments.kinematics.run --mode full` 会驱动真实 FR5 机械臂（默认 IP `192.168.58.2`）。
8094 网页默认拒绝实机运动，只有以 `FR5_ENABLE_REAL_ROBOT=1` 启动服务时才放行，且仍要在页面上勾选确认。运行实机脚本前，必须安装厂商 SDK，确认机械臂周围无人、无障碍、
急停可用，并核对关节限位、速度参数和工具坐标；建议先做理论计算和虚拟仿真，再上实机。
先用只读探针 `src/robot/probe_robot_readonly.py` 检查状态，运行前检查清单见
[实机控制依赖与配置说明](docs/hardware/实机控制依赖与配置说明.md)。

## 版本库

- 主分支 `main`。远程仓库为 GitHub [danfye/fr5_project](https://github.com/danfye/fr5_project)（`origin`）
  和 Gitee [mrwanghy_5fcb/robot_arm_exp](https://gitee.com/mrwanghy_5fcb/robot_arm_exp)（`gitee`）。
- 2026-12-16 仓库重构为 `src/`、`scripts/`、`docs/`、`work/` 四个目录。重构前的完整快照保存在 tag
  `pre-restructure-20261216`，旧路径与新路径的对照见 [docs/README.md](docs/README.md)。
- 入库内容：源码、脚本、文档、STL/STEP 模型、Chrono 最小运行库（含许可证），以及 `work/verified` 中的验证证据。
  运行日志、仿真帧、理论结果、缓存和迁移包都不入库。
- 厂商 SDK 和各章示例（MIT）已入库：`src/robot/vendor/akai_fr_xmlrpc/`、`docs/hardware/akai_fr_sdk_cases/`。
- 原始 C++ Chrono 工程、Docker 镜像和法奥课程文章不在仓库中，属于已记录的外部依赖；课程文章受版权条款约束，只保留在本机（见 [docs/hardware/akai_fr_course/README.md](docs/hardware/akai_fr_course/README.md)）。
