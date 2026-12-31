# 仿真与渲染工作区（docs/sim_render，原 sim_render_work）

本目录记录 FR5 项目“仿真与渲染工具”方向的现状、复现方法和后续计划。
上游仓库：<https://github.com/danfye/fr5_project>，初始基线为 `29b8f18`，本轮审查版本为 `6910c7a`。

- 最近更新：2026-12-30（8094 网页停用，仿真改由桌面软件和命令行调用；网页的代码在 Git 标签 `pre-8094-retirement-20261230`）
- 一句话状态：Project Chrono 8.0 最小核心运行库随仓库分发，桌面软件用它求解实验二的运动学（`chrono_solve.py`）和实验一的静力（`chrono_statics.py`）；
  带 PyBullet 渲染的 `simulate.py` 只在命令行用；原始 C++ 工程仍未恢复。

## 归档整合记录

`fr5_missing_from_github_20261210.zip` 已解压并纳入 Git 工作树（2026-12-14）。下列为当时的目录名，括号内为 2026-12-16 重构后的位置；原 zip 存于 `work/archive/`（不入库）：

- `fr5_rebuild/`（`src/sim/`；验证产物在 `work/verified/`）：恢复版仿真、渲染、网页适配器（2026-12-19 并入 `src/web` 后删除）、网格、测试和验证产物。
- `simulation_assets/source_inputs/`（`src/sim/assets/step/`）：FR5 STEP 与 70 cm 基座 STEP 输入。
- `simulation_assets/remote_materials/`（`work/remote_materials/`）：远程仿真视频和截图。
- `simulation_assets/additional_results/`（`work/verified/additional_results/`）：补充的关节中心结果。
- 本目录和 `src/sim/environment.yml`、`requirements.txt` 等本机配置由本地补充。

## 文档索引

| 文件 | 用途 |
| --- | --- |
| [项目审查报告 · 2026-12-15](项目审查报告_20261215.md) | 补充包逐文件核对、13 项测试、方案 1 复验和风险分级（历史记录） |
| `README.md`（本文件） | 现状、仿真渲染链路、已知问题、后续路线 |
| [本机运行与复现手册](本机运行与复现手册.md) | 本机启动、理论/仿真验证、基准值和清理方法 |
| [工作日志](工作日志.md) | 本方向按日期记录的工作日志（历史记录） |
| [仿真模块说明](仿真模块说明.md) | `src/sim` 的启动参数、Chrono 运行库与重建、测试和 STEP 重新提取（原 `fr5_rebuild/README.md`） |
| `evidence/` | [2026-12-15 旧网页截图](evidence/20261215_8094_chrono8_review.png)和早期基线 |

## 1. 现状（2026-12-30）

| 环节 | 状态 | 说明 |
| --- | --- | --- |
| Chrono 8 运动学求解 | 可用 | `chrono_solve.py`；与基点法理论一致（`test_chrono_solve`）。桌面软件实验二的仿真步骤和 `run --chrono` 用它，Turing 和 sjtu01 都能运行 |
| Chrono 静力求解 | 可用 | `chrono_statics.py`，取传感器处的约束反力（`test_chrono_statics`）。桌面软件实验一的仿真步骤用它 |
| 带渲染的虚拟仿真 | 可用 | `simulate.py`，命令行运行，见[运行手册](本机运行与复现手册.md)第 3 节；PyChrono 无法导入时可用 `--engine preview` |
| 推沙仿真的视频 | 可用 | `push_video/`，Blender 渲染，见[推板推沙SPH方案](../experiments/推板推沙SPH方案.md)第 10 节末尾 |
| 理论计算（theory-only） | 可用 | 不导入厂商 SDK，不连接机械臂 |
| 原始 C++ Chrono 工程 | 未恢复 | 不在仓库中，代码已不再引用 |
| FreeCAD/OpenCASCADE | 默认不安装 | 仅重新提取 STEP 网格时需要；STL 与 geometry.json 已导出并随仓库提供 |

## 2. 仿真链路

```text
桌面软件（src/desk/fr5desk）
  ├─ 实验二 kinematics ──> 子进程 src/sim/chrono_solve.py --trajectory --rates --out（基坐标系，109 列 CSV）
  │                        碰撞筛查用 collision.py，三维画面由前端用 STL 网格画
  ├─ 实验一 statics    ──> 子进程 src/sim/chrono_statics.py
  └─ 实验三 dynamics   ──> 读 work/verified/sph_lib_v1/（事先算好的 SPH 结果）

命令行
  ├─ python3 -m fr5lab.experiments.kinematics.run|web_input --chrono ──> chrono_solve.py
  └─ python3 src/sim/simulate.py --engine chrono|preview
       ├─ chrono：chrono_solve.py + chrono_model.py；preview：fr5lab 基点法解析值
       ├─ collision.py（用预先导出的有向包围盒筛查重叠）、render.py（PyBullet 软件渲染 960×540 画面）
       └─ 输出 state.json, latest.jpg, kinematics.csv（Chrono 坐标系）, joint_velocity.csv, joint_acceleration.csv；
          chrono 引擎另写 chrono_joint_centers.csv（基坐标系，109 列）
```

Chrono 引擎在每个采样时刻按关节角、角速度和角加速度驱动六个转角电机，求解位置和速度约束，加速度取 t ± 2 ms、t ± 4 ms 求得速度的四点差分（四阶精度）；这是运动学求解，不做动力学积分（惯量是占位参数）。关节角速度不超过 180°/s 时，与基点法理论相差在 1e-4 mm、2e-4 mm/s、1e-3 mm/s² 以内。
渲染是离屏的，不需要图形界面。

## 3. 复现基准值

测试输入用方案1：初始角 `[0,-90,90,0,20,0]`，J2 以 3°/s 运动，时间 0–10 s，speed ramp 0.15 s。
本机运行结果与指导书、视频和上游日志一致。2026-12-17 起理论速度和加速度改为基点法解析值（`fr5lab.rigid_body`），
上游日志和补充包记录的是位置差分值，两者在下表并列。

| 量 | 结果 | 对照 |
| --- | --- | --- |
| 位置题触发点 | t = 5.072 s，J2 = -75.009°，J3 = 90° | 指导书第 2 页、第 11 页 |
| J4 位置 (x, y, z) | (-491.490, 0.000, 460.362) mm | 独立核对：\|r\| = 580.21 mm，扫过角度 14.99° |
| J4 速度 (vx, vz) | (-16.146, -25.734) mm/s | 解析值 ω·(k×r)；原差分值 (-16.151, -25.731) |
| J4 最大速度 | 30.380 mm/s | ω·√(425²+395²)；原差分值 30.381 |
| 匀速段 J4 加速度 (ax, az) | (1.347, -0.845) mm/s²，大小 1.5907 | ω²r = 1.5907 |
| 轨迹终点 J2 | -60.224987° | 指导书加速度题中的“J2 = -60.225°” |
| 理论与仿真误差（仅历史日志记录） | 位置 0.061 mm，速度 0.0032 mm/s | 第七次 Codex 日志 07-25（已删除，git 历史可查） |

2026-12-14 本机复验：2 秒 run（`ends=[0,1,...]`）理论、Chrono 仿真、页面和截图均成功；
理论轨迹终点 J2 = -87.224999°，与运动学积分一致。

## 4. 已知问题

P-1、P-3、P-6 至 P-9 说的是 8094 网页，网页停用后只作记录。

| 编号 | 严重度 | 状态 | 问题 |
| --- | --- | --- | --- |
| P-1 | 高 | 已修复 | 原来题目对理论速度做差分，选中 10.008 s 停转处的伪峰（约 1,899 mm/s²）。现在理论 CSV 自带解析加速度，方案 1 选中 t = 5.072 s 的向心加速度 1.591 mm/s²；允许误差下限从 20 改为 0.1 mm/s²，题目附带各关节角加速度 |
| P-2 | 中 | 已关闭 | 理论脚本曾在文件开头强制导入 `akai_fr_xmlrpc`。现在网页服务、理论和仿真路径都不导入 SDK（只有实机路径导入），仓库内的 SDK 替身已删除（2026-12-19） |
| P-3 | 中 | 已修复 | 前端曾在仿真启动失败时取消理论计算。现在仿真启动失败只提示错误，理论计算照常进行，只是没有仿真曲线（2026-12-19） |
| P-4 | 中 | 部分解决 | 恢复版仿真、素材和验证产物已纳入 Git；原始 C++ 工程及其容器镜像仍缺失，代码已不再引用 |
| P-5 | 低 | 已处理 | 运行代码和启动脚本中的 `/home/fengyeshan` 硬路径已清除，配置改为相对路径/环境变量 |
| P-6 | 低 | 已处理 | 页面文案（如“实验参数”“完整实机实验”）直接写在 `src/web` 源文件中，不再在运行时替换（2026-12-19） |
| P-7 | 低 | 已关闭 | 8090–8093 的前端副本已删除，只维护 `src/web`（8094） |
| P-8 | 中 | 已修复 | 原启动脚本在 PyChrono 包存在但原生库加载失败时退出。现在 `FR5_SIM_ENGINE=auto` 先试导入，失败即用 `preview`，页面标题注明；显式 `chrono` 而不可用时服务退出并说明原因（2026-12-19） |
| P-9 | 中 | 已修复 | 理论任务曾默认关联最近一次仿真，重启后的恢复也不剔除无效记录。现在页面把仿真任务编号随理论任务提交（`simulationJobId`，写入 `work/web_runs/<id>/theory_link.json`），对比和重启后恢复只用关联且有效（`finished` 且非 `invalid`）的仿真（2026-12-19） |

## 5. 后续路线

1. 如需原始动力学，继续寻找原 C++ 工程、CCD 模型和完整惯量参数；当前 Chrono 模型不能替代。
2. 沙的参数实测后重算实验三的结果库（步骤见[实施计划](../planning/实验三可视化界面实施计划.md)阶段 6）。
3. 实机方向的依赖、控制器配置和运行前检查见 [docs/hardware/实机控制依赖与配置说明.md](../hardware/实机控制依赖与配置说明.md)；厂商 SDK 已随仓库提供，其 XMLRPC 调用有次数和时间上限（`src/robot/vendor/akai_fr_xmlrpc/VENDOR.md`）。

## 6. 工作边界

- 未经用户明确批准，不向真实机械臂（默认配置 `192.168.58.2`）发送任何运动指令。
- 项目执行/修改记录见 `工作日志.md`；运行产物放在被 `.gitignore` 忽略的目录。
- 历史日志里出现的 `/home/fengyeshan/fr5_project` 是原开发机参考路径，不代表当前配置。
