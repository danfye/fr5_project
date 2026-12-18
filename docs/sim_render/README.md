# 仿真与渲染工作区（docs/sim_render，原 sim_render_work）

本目录记录 FR5 项目“仿真与渲染工具”方向的现状、复现方法和后续计划。
上游仓库：<https://github.com/danfye/fr5_project>，初始基线为 `29b8f18`，本轮审查版本为 `6910c7a`。

- 最近更新：2026-12-16（仓库重构为 `src/`、`scripts/`、`docs/`、`work/`，旧路径对照见 [docs/README.md](../README.md)）
- 一句话状态：补充包内容已纳入 Git，恢复版仿真（现 `src/sim/`）已在本机跑通；Project Chrono 8.0
  最小核心运行库已随仓库分发，8094 页面默认使用 Chrono 8 刚体/FK 引擎；原始 C++ 工程仍未恢复。

## 归档整合记录

`fr5_missing_from_github_20261210.zip` 已解压并纳入 Git 工作树（2026-12-14）。下列为当时的目录名，括号内为 2026-12-16 重构后的位置；原 zip 存于 `work/archive/`（不入库）：

- `fr5_rebuild/`（`src/sim/`；验证产物在 `work/verified/`）：恢复版仿真、渲染、网页适配器、网格、测试和验证产物。
- `simulation_assets/source_inputs/`（`src/sim/assets/step/`）：FR5 STEP 与 70 cm 基座 STEP 输入。
- `simulation_assets/remote_materials/`（`work/remote_materials/`）：远程仿真视频和截图。
- `simulation_assets/additional_results/`（`work/verified/additional_results/`）：补充的关节中心结果。
- 本目录和 `src/sim/environment.yml`、`requirements.txt`、`scripts/run_local.sh` 等本机配置由本地补充。

## 文档索引

| 文件 | 用途 |
| --- | --- |
| [项目审查报告 · 2026-12-15](项目审查报告_20261215.md) | 补充包逐文件核对、13 项测试、方案 1 复验和风险分级 |
| `README.md`（本文件） | 现状、仿真渲染链路、外部依赖、已知问题、后续路线 |
| `本机运行与复现手册.md` | 本机启动、理论/仿真验证、基准值和清理方法 |
| `工作日志.md` | 本方向按日期记录的工作日志 |
| [仿真模块说明](仿真模块说明.md) | `src/sim` 的启动参数、Chrono 运行库、测试和 STEP 重新提取（原 `fr5_rebuild/README.md`） |
| `evidence/` | [最新页面截图](evidence/20261215_8094_chrono8_review.png)和早期基线 |

## 1. 现状结论（2026-12-15 复验）

| 环节 | 本机结果 | 说明 |
| --- | --- | --- |
| 8094 后端启动、页面与静态资源 | 可用 | `scripts/run_local.sh` 或 `scripts/start_kinematics_web.sh` 启动恢复版适配器 |
| 页面布局渲染 | 可用 | 无头 Chrome 截图核对，页面标题显示 `Chrono 8 刚体/FK` |
| 理论计算（theory-only） | 可用 | SDK 替身随仓库提供，流程不连接机械臂 |
| PyChrono 8 仿真 | 可用 | 最小核心运行库、库文件和许可证随仓库 `src/sim/vendor/chrono8/` 提供；Chrono 求解与基点法理论一致（`test_chrono_solve`，2026-12-18） |
| PyBullet 预览仿真 | 可用 | 指定 `FR5_SIM_ENGINE=preview` 已验证，原生库加载失败时需手动指定 |
| 理论/仿真图片与 CSV 输出 | 可用 | 输出 `state.json`、`latest.jpg`、三类 CSV 和 PNG |
| 答题解锁 | 可用 | 位置错答未解锁，三类正确输入均解锁；零加速度答案不再通过（P-1 已修复） |
| 原始 C++ Chrono 工程 | 未恢复 | 历史 Docker/C++ 可执行文件仍不在仓库，属于外部依赖 |
| 实机（完整实际实验） | 跳过 | 恢复服务拒绝同步实机控制；厂商 SDK 未安装 |
| FreeCAD/OpenCASCADE | 默认不安装 | 仅重新提取 STEP 网格时需要；STL 与 geometry.json 已导出并随仓库提供 |

## 2. 本机仿真渲染链路

```text
浏览器 http://127.0.0.1:8094/
  └─ src/sim/web_server.py（复用 src/web 的 8094 前端，适配理论/虚拟仿真）
       ├─ POST /api/start ──> simulate.py --engine chrono|preview
       │     ├─ chrono 引擎：chrono_solve.py + chrono_model.py（CAD 装配体的 6 个关节为转角电机，
       │     │  按关节运动驱动，Chrono 8 求解关节中心的位置、速度和加速度）
       │     ├─ preview 引擎：fr5lab 基点法解析值
       │     │  （两种引擎的 kinematics.csv 都换算到 Chrono 坐标系；kinematics.py 只管渲染几何）
       │     ├─ collision.py（NumPy 使用预先导出的有向包围盒筛查重叠）
       │     ├─ render.py（PyBullet 软件渲染 960×540 画面）
       │     └─ 输出 work/web_runs/<job>/：state.json, latest.jpg, kinematics.csv,
       │        joint_velocity.csv, joint_acceleration.csv, joint_velocity.png,
       │        joint_acceleration.png；chrono 引擎另写 chrono_joint_centers.csv（基坐标系，109 列）
       └─ POST /api/kinematics/start ──> python3 -m fr5lab.experiments.kinematics.web_input --mode theory-only
             └─ 输出 work/kinematics_results/<name>/：theoretical_joint_centers.csv,
                ideal_joint_angles.png, theoretical_joint_center_speeds.png, tables_4_2.md, metadata.txt 等
```

Chrono 引擎在每个采样时刻按关节角、角速度和角加速度驱动六个转角电机，求解位置和速度约束，加速度取 t ± 2 ms、t ± 4 ms 求得速度的四点差分（四阶精度）；这是运动学求解，不做动力学积分（惯量是占位参数）。关节角速度不超过 180°/s 时，与基点法理论相差在 1e-4 mm、2e-4 mm/s、1e-3 mm/s² 以内。页面标题仍显示 `Chrono 8 刚体/FK`，阶段 6 整理网页适配器时更正。
仿真画面由 PyBullet 离屏渲染，不需要 Xvfb、VNC 或 Docker。历史原始链路（`app.py` 的
`docker run chrono_gpu_ready` + Xvfb + noVNC）仍保留在代码中，仅在 `FR5_USE_RECOVERY=0` 时启用。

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
| 匀速段 J4 加速度 (ax, az) | (1.347, -0.845) mm/s²，大小 1.5907 | ω²r = 1.5907；网页加速度题取此值 |
| 轨迹终点 J2 | -60.224987° | 指导书加速度题中的“J2 = -60.225°” |
| 理论与仿真误差（仅历史日志记录） | 位置 0.061 mm，速度 0.0032 mm/s | 第七次 Codex 日志 07-25（已删除，git 历史可查） |

2026-12-14 本机复验：2 秒 run（`ends=[0,1,...]`）理论、Chrono 仿真、页面和截图均成功；
理论轨迹终点 J2 = -87.224999°，与运动学积分一致。

## 4. 已知问题

| 编号 | 严重度 | 状态 | 问题 |
| --- | --- | --- | --- |
| P-1 | 高 | 已修复 | 原来题目对理论速度做差分，选中 10.008 s 停转处的伪峰（约 1,899 mm/s²）。现在理论 CSV 自带解析加速度，方案 1 选中 t = 5.072 s 的法向加速度 1.591 mm/s²；允许误差下限从 20 改为 0.1 mm/s²，题目附带各关节角加速度 |
| P-2 | 中 | 已缓解 | 理论脚本曾在文件开头强制导入 `akai_fr_xmlrpc`；现改为先尝试真实 SDK，缺失时回退到仓库内替身 |
| P-3 | 中 | 仍存在 | 前端在仿真启动失败时取消理论计算；当前仿真可用，正常流程不触发 |
| P-4 | 中 | 部分解决 | 恢复版仿真、素材和验证产物已纳入 Git；原始 C++ 工程、Docker 镜像仍缺失 |
| P-5 | 低 | 已处理 | 运行代码和启动脚本中的 `/home/fengyeshan` 硬路径已清除，配置改为相对路径/环境变量 |
| P-6 | 低 | 已适配 | 恢复版适配器把“实际实验完成”等文案改为“理论计算完成” |
| P-7 | 低 | 保留 | 8090–8094 多份前端副本并存，当前只维护 8094 |
| P-8 | 中 | 已复现 | `run_local.sh` 找到包装包但无法导入原生库时会退出，显式指定 `preview` 可启动 |
| P-9 | 中 | 待验证 | 理论任务默认关联最近仿真，历史恢复未剔除 `invalid=true` 的记录 |

## 5. 后续路线

1. 核对指导书加速度例题与网页 P-1 修复后的取点一致（方案 1：t = 5.072 s，法向加速度）。
2. 修复 P-3，让理论计算不依赖仿真启动成功。
3. 如需原始动力学，继续寻找原 C++ 工程、CCD 模型和完整惯量参数；当前 Chrono 模型不能替代。
4. 如需批量/多人使用，可考虑浏览器端 three.js 渲染替代 PyBullet 离屏渲染。
5. 实机方向需要获取并安装厂商 `akai_fr_xmlrpc` SDK、确认控制器网络/固件/参数并完成安全确认；所需包、接口和配置清单见 [docs/hardware/实机控制依赖与配置说明.md](../hardware/实机控制依赖与配置说明.md)，不在本机验证范围。

## 6. 工作边界

- 未经用户明确批准，不向真实机械臂（默认配置 `192.168.58.2`）发送任何运动指令。
- 项目执行/修改记录见 `工作日志.md`；运行产物放在被 `.gitignore` 忽略的目录。
- 历史日志里出现的 `/home/fengyeshan/fr5_project` 是原开发机参考路径，不代表当前配置。
