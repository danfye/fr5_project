# 文档索引

仓库文档按用途分类。重构前的旧路径见文末。

## 分类

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `experiments/` | 实验指导书 v14（PDF/DOCX）、机械臂理论力学实验（DOCX）、8094 页面操作录屏、理论/仿真/实测可得物理量参考 | 实验设计正文见仓库根目录 [机械臂理论力学实验.md](../机械臂理论力学实验.md) · [理论仿真实测物理量参考](experiments/理论仿真实测物理量参考.md) |
| `hardware/` | 实机接入依赖与安全检查、实机物理量手册（含原“机械臂相关参数”中仍有效的内容）、实机联调报告、法奥 SDK 与课程要点、SDK 各章示例（`akai_fr_sdk_cases/`）、课程本地镜像（不入库）、关节中心标定（草稿说明/确认版 JSON/审核图）、教学工业机器人设备参数表 | [实机控制依赖与配置说明](hardware/实机控制依赖与配置说明.md) · [FR5实机物理量手册](hardware/FR5实机物理量手册.md) · [FR5实机联调报告](hardware/FR5实机联调报告_20261217.md) · [SDK与课程要点](hardware/法奥FR机械臂SDK与课程要点.md) |
| `sim_render/` | 仿真与渲染方向：现状与问题列表、本机运行与复现手册、仿真模块说明、页面截图；工作日志和项目审查报告为历史记录 | [README](sim_render/README.md) · [运行手册](sim_render/本机运行与复现手册.md) |
| `frontend/` | 8094 页面说明：服务端 `fr5web` 模块、页面接口、实机开关、输出位置 | [8094 说明](frontend/kinematics_web_8094_README.md) |
| `planning/` | 正式研究准备与重构计划（当前执行依据）、脚本功能说明（按目录列出代码入口、模块和脚本） | [重构计划](planning/正式研究准备_重构计划.md) · [脚本功能说明](planning/脚本功能说明.md) |
| `tools/` | 启动器 | [fr5_launcher](tools/fr5_launcher.md) |

## 阅读顺序建议

1. 仓库根目录 [README](../README.md)：项目概况、目录结构、启动与测试。
2. [sim_render/README.md](sim_render/README.md)：当前状态、已知问题 P-1 至 P-9、后续路线。
3. [sim_render/本机运行与复现手册.md](sim_render/本机运行与复现手册.md)：启动、逐步复现与基准值。
4. 改网页或代码前读 [frontend/kinematics_web_8094_README.md](frontend/kinematics_web_8094_README.md)（8094 服务端与接口）和 [planning/脚本功能说明.md](planning/脚本功能说明.md)（各目录的入口和模块）。
5. 需要接实机时再读 [hardware/实机控制依赖与配置说明.md](hardware/实机控制依赖与配置说明.md)，实测结果见 [hardware/FR5实机联调报告_20261217.md](hardware/FR5实机联调报告_20261217.md)。
6. 做实验数据分析前读 [hardware/FR5实机物理量手册.md](hardware/FR5实机物理量手册.md)：每个量的含义、部位、单位和准确性。
7. 设计实验或写新的分析代码前读 [experiments/理论仿真实测物理量参考.md](experiments/理论仿真实测物理量参考.md)：理论、仿真、实机各能给出哪些运动量和力、力矩，加速度怎样估计。

## 维护约定

- 新的仿真/渲染工作记录追加到 [sim_render/工作日志.md](sim_render/工作日志.md)；现状与问题列表以 `sim_render/README.md` 为准。
- 工作日志和审查报告属于历史记录，其中的路径保留当时的写法，不再回改。过时的文档直接删除，需要时从 git 历史查看。
- 运行结果不放在 `docs/`，统一放在 `work/`（见 [work/README.md](../work/README.md)）。

## 旧路径

2026-12-16 重构前的完整快照保存在 Git tag `pre-restructure-20261216`，查看旧文件：`git show pre-restructure-20261216:<旧路径>`；追踪某个文件的移动和删除：`git log --follow --stat -- <新路径>`。之后删除的过时文档和一次性脚本同样可以从 git 历史找回。
