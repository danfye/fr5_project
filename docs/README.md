# 文档索引

仓库文档分正式文档和内部文档两类。重构前的旧路径见文末。

## 正式文档（发给学生）

只有下面这些。总纲写整体框架、方法、怎样用软件做、结果怎样，参考原有写法；实验手册按学校《工程力学实验讲义》的格式写，供学生课前预习、课上照做和记录。都不写工程细节。

| 文档 | 说明 |
| --- | --- |
| [机械臂理论力学实验.md](../机械臂理论力学实验.md)（仓库根目录） | 实验总纲：实验平台与三个实验的内容、目的、装置、工况、软件步骤、理论方法、判据 |
| [experiments/机械臂理论力学实验.docx](experiments/机械臂理论力学实验.docx) | 由总纲 md 生成：`python3 docs/figures/build_formal_docx.py`，不手改 |
| [实验指导书 v14（docx）](experiments/实验指导书_汇总版_公式推导与实验结合增强版_v14_加速度截图完整修订版.docx) / [pdf](experiments/实验指导书_汇总版_公式推导与实验结合增强版_v14_加速度截图完整修订版.pdf) | 实验二细化指导书，保留不改；界面改版后另存 v15 |
| [4.3 实验一（静力学）](experiments/实验手册/实验一_静力学.docx)、[4.2 实验二（运动学）](experiments/实验手册/实验二_运动学.docx)、[4.4 实验三（动力学）](experiments/实验手册/实验三_动力学.docx)，同名 `.pdf` 供打印和发给学生 | 三份实验手册：目的、装置、原理、步骤、记录表、报告要求、思考题。docx 和 PDF 都由同名 md 生成（`build_manuals.py`、`build_manual_pdfs.py`，见[配图说明](figures/README.md)），不手改 |

## 内部文档（开发者）

其余文档都是内部文档：写清具体做法、实验与理论的差别和依据，配图由 [figures/](figures/README.md) 下的脚本生成。当前计划是 [实验设计与软件规划](planning/实验设计与软件规划.md)。

| 目录 | 内容 | 入口 |
| --- | --- | --- |
| `experiments/` | 正式文档之外：理论/仿真/实测可得物理量参考（含实机加速度、滞后与采样时刻偏差的分析图）、实验三推板推沙的理论与 SPH 方案、理论与仿真的对照结果、[砂参数测量清单](experiments/砂参数测量清单.md)（待测）、8094 页面操作录屏 | [理论仿真实测物理量参考](experiments/理论仿真实测物理量参考.md) · [推板推沙SPH方案](experiments/推板推沙SPH方案.md) · [推板推沙理论与仿真对照](experiments/推板推沙理论与仿真对照.md) |
| `hardware/` | [实机上课准备清单](hardware/实机上课准备清单.md)（老师课前用）、实机接入依赖与安全检查、实机物理量手册（含原“机械臂相关参数”中仍有效的内容）、六维力传感器标定规程（教师部分与学生部分）、实机联调报告、法奥 SDK 与课程要点、SDK 各章示例（`akai_fr_sdk_cases/`）、课程本地镜像（不入库）、关节中心标定（草稿说明/确认版 JSON/审核图）、教学工业机器人设备参数表 | [实机控制依赖与配置说明](hardware/实机控制依赖与配置说明.md) · [FR5实机物理量手册](hardware/FR5实机物理量手册.md) · [六维力传感器标定规程](hardware/六维力传感器标定规程.md) · [FR5实机联调报告](hardware/FR5实机联调报告_20261217.md) · [SDK与课程要点](hardware/法奥FR机械臂SDK与课程要点.md) |
| `sim_render/` | 仿真与渲染方向：现状与问题列表、本机运行与复现手册、仿真模块说明、页面截图；工作日志和项目审查报告为历史记录 | [README](sim_render/README.md) · [运行手册](sim_render/本机运行与复现手册.md) |
| `frontend/` | 桌面实验软件界面规格（三个实验和传感器标定已实现，现状见其 3.6 节；取代 8094）；8094 页面说明：服务端 `fr5web` 模块、页面接口、实机开关、输出位置 | [桌面实验软件界面规格](frontend/桌面实验软件界面规格.md) · [8094 说明](frontend/kinematics_web_8094_README.md) |
| `planning/` | 实验设计与软件规划（当前计划：三个实验、标定、桌面软件、文档分工、分阶段路线）；[实验三可视化界面实施计划](planning/实验三可视化界面实施计划.md)（软件部分 2026-12-30 完成，等实测的沙参数和装置）；正式研究准备与重构计划（已完成）；脚本功能说明（按目录列出代码入口、模块和脚本） | [实验设计与软件规划](planning/实验设计与软件规划.md) · [重构计划](planning/正式研究准备_重构计划.md) · [脚本功能说明](planning/脚本功能说明.md) |
| `figures/` | 正式与内部文档的配图，以及生成它们的脚本（正式图、内部分析图、总纲 docx、实验手册的图、截图和 docx） | [配图说明](figures/README.md) |
| `tools/` | 启动器 | [fr5_launcher](tools/fr5_launcher.md) |

## 阅读顺序建议

1. 仓库根目录 [README](../README.md)：项目概况、目录结构、启动与测试。
2. [planning/实验设计与软件规划.md](planning/实验设计与软件规划.md)：三个实验、标定、桌面软件的全部决定和路线。
3. [sim_render/README.md](sim_render/README.md)：当前状态、已知问题 P-1 至 P-9、后续路线。
4. [sim_render/本机运行与复现手册.md](sim_render/本机运行与复现手册.md)：启动、逐步复现与基准值。
5. 改桌面软件前读 [frontend/桌面实验软件界面规格.md](frontend/桌面实验软件界面规格.md)（3.6 节为实现现状）；改网页或代码前读 [frontend/kinematics_web_8094_README.md](frontend/kinematics_web_8094_README.md)（8094 服务端与接口）和 [planning/脚本功能说明.md](planning/脚本功能说明.md)（各目录的入口和模块）。
6. 需要接实机时再读 [hardware/实机控制依赖与配置说明.md](hardware/实机控制依赖与配置说明.md)，实测结果见 [hardware/FR5实机联调报告_20261217.md](hardware/FR5实机联调报告_20261217.md)。
7. 做实验数据分析前读 [hardware/FR5实机物理量手册.md](hardware/FR5实机物理量手册.md)：每个量的含义、部位、单位和准确性。
8. 设计实验或写新的分析代码前读 [experiments/理论仿真实测物理量参考.md](experiments/理论仿真实测物理量参考.md)：理论、仿真、实机各能给出哪些运动量和力、力矩，加速度怎样估计。

## 维护约定

- 改了总纲 md 就重新生成正式 docx（`python3 docs/figures/build_formal_docx.py`）。总纲里的符号和公式一律写成行内 LaTeX `$...$`，生成时转成 Word 公式；改了图就重跑 `docs/figures/` 下对应的脚本。
- 实验手册的编号：4.1 是讲义原有的自由振动，实验二沿用 v14 和软件里的 4.2（表 4.2-1～4.2-7、式（4.2-1）等与软件的计算表相同），实验一为 4.3，实验三为 4.4。改了手册 md 或配图就运行 `python3 docs/figures/build_manuals.py` 和 `python3 docs/figures/build_manual_pdfs.py`，前者会检查公式、图、表的编号和引用；手册与总纲里相同的公式、判据、工况要一起改。
- 手册里的软件截图由 `docs/figures/make_manual_screenshots.py [e1|e2|e3]` 生成，改了界面就重截；实验一、三截图中的读数来自模拟的传感器和沙，装置到位后换成实测。换了沙的参数，手册 4.4 的算例、表和截图都要重做（步骤见[实施计划](planning/实验三可视化界面实施计划.md)阶段 6）。
- 新的仿真/渲染工作记录追加到 [sim_render/工作日志.md](sim_render/工作日志.md)；现状与问题列表以 `sim_render/README.md` 为准。
- 工作日志和审查报告属于历史记录，其中的路径保留当时的写法，不再回改。过时的文档直接删除，需要时从 git 历史查看。
- 运行结果不放在 `docs/`，统一放在 `work/`（见 [work/README.md](../work/README.md)）。

## 旧路径

2026-12-16 重构前的完整快照保存在 Git tag `pre-restructure-20261216`，查看旧文件：`git show pre-restructure-20261216:<旧路径>`；追踪某个文件的移动和删除：`git log --follow --stat -- <新路径>`。之后删除的过时文档和一次性脚本同样可以从 git 历史找回。
