# 文档配图

本目录的图都由入库脚本生成，改图时改脚本再重跑，不要手工编辑图片。在仓库根目录运行：

```bash
python3 docs/figures/make_formal_figures.py    # 正式指导书用图（约 10 s）
python3 docs/figures/make_internal_figures.py  # 内部分析用图，并打印文档引用的数值（约 5 s）
python3 docs/figures/make_dynamics_figures.py  # 实验三理论与仿真的对照图，并打印文档引用的数值（约 10 s）
python3 docs/figures/build_formal_docx.py       # 由总纲 md 重新生成正式 docx，并读回核对
python3 docs/figures/make_manual_figures.py     # 实验手册的示意图（约 5 s）
python3 docs/figures/build_manuals.py           # 由 md 生成三份实验手册 docx，并核对内容、编号和引用
python3 docs/figures/build_manual_pdfs.py       # 由同一份 md 排出三份实验手册 PDF，并读回核对（约 30 s）
# 三份手册的软件截图（虚拟控制器，需要桌面软件的环境；加 e1、e2 或 e3 只截一个）
env -u DISPLAY -u WAYLAND_DISPLAY QT_QPA_PLATFORM=offscreen ~/miniconda3/envs/fr5-local/bin/python docs/figures/make_manual_screenshots.py
```

依赖都在 `src/sim/requirements.txt` 里（numpy、matplotlib、Pillow、pybullet），内部图另用 scipy，生成 docx 另用 python-docx，排 PDF 另用 tectonic（一个可执行文件，第一次运行时下载 LaTeX 宏包）和 poppler（`pdfinfo`、`pdftotext`），字体用系统里的 Times New Roman、Noto Serif CJK SC、Noto Sans CJK SC。这些只是文档工具，不在依赖文件里，需要时自行安装。

曲线图（内部分析用图和正式总纲的图 5）按课题组 SPH-ANCF 论文的曲线风格画，样式在 `src/fr5lab/plotting/style.py`：8 × 6 in、300 dpi、固定坐标框，Times 类粗体衬线字体（中文逐字退回 Noto Serif CJK），坐标轴标签和图例 21 pt、刻度 19 pt，线宽 2.6，点状浅灰网格，图例在坐标框内且不压数据。图例和表头统一写理论计算值、仿真计算值、实验测量值：理论计算值为黑色虚线，仿真计算值为蓝色实线加实心圆，实验测量值为橙色虚线加空心方块。图例太长时自动缩小字号，不超出坐标框。含中文的标签不用 `$…$` 公式（matplotlib 的公式排版不会退回中文字体），符号直接用 Unicode（|a|、mm/s²、×10⁻⁵）。三方对照图由 `src/fr5lab/plotting/kinematics.py` 生成，运行结果的 `comparison/` 和桌面软件用同一份代码。正式指导书的示意图（结构、静力学、动力学、软件流程）不是曲线图，仍用无衬线中文字体。

## 正式指导书用图

由 `make_formal_figures.py` 生成，嵌在顶层 `机械臂理论力学实验.md` 和 `docs/experiments/机械臂理论力学实验.docx` 中。

| 图 | 内容 | 来源 |
|---|---|---|
| `fr5_structure_photo.jpg` | 实验室 FR5 照片标注：J1–J6、大臂、小臂、法兰上的红色六维力传感器 | `src/fr5_photo_arm.jpg`（由本地 `pics/` 原图裁剪、虚化背景得到；原图不入库） |
| `fr5_structure_cad.png` | CAD 渲染：(a) 整臂与基座坐标系 Oxyz、J1–J3 轴线；(b) 腕部 J4–J6、法兰中心、传感器坐标原点 O<sub>s</sub> 与 z<sub>s</sub> | `src/sim/assets/` 的 STL，`fr5lab.model.forward_kinematics` 求关节中心；起始位姿与实验二工况 A 相同 |
| `statics_hanging_weights.png` | 实验一：传感器下的开孔透明板挂砝码，侧视与俯视，合力作用点 C、新简化中心 O′ | 示意：孔距 20 mm、孔位 ±60 mm，两只砝码为例；俯视图 y<sub>s</sub> 朝下（z<sub>s</sub> 指向纸内，右手系） |
| `dynamics_plate_sand.png` | 实验三：推板推沙侧视（推进 40 mm 时的破坏楔体、堆沙、合力 F、推进方向）与俯视（插入—推进—抬出路径） | 由 `fr5lab.experiments.dynamics.wedge` 按 φ = 35°、δ = 17.5°、α = 60°（后仰）、d = 50 mm 计算；堆沙按扫过的面积画成三角形；起点距后壁 100 mm |
| `software_steps.png` | 实验软件的八步流程与“先仿真计算、后实验测量”的约束 | 示意 |

传感器为 D82 × 28 mm 圆柱，按实物尺寸画在法兰上；厂家 STEP 模型里没有传感器。

## 实验手册用图

在 `manual/` 中，嵌在 `docs/experiments/实验手册/` 的三份手册里。示意图由 `make_manual_figures.py` 画：细黑线，蓝、橙两种强调色，宋体，字号与正文相同，几何和数值取自 `fr5lab`。

| 图 | 内容 |
|---|---|
| `e1_setup.png`、`e1_hole_grid.png`、`e1_reduction.png` | 实验一：装置侧视、孔位网格（也作记录图）、平行力系的简化 |
| `e2_base_point.png` | 实验二：从基点到 J4 的矢量、各关节产生的速度和切向、向心加速度 |
| `e3_setup.png`、`e3_wedge.png`、`e3_push_curve.png` | 实验三：推沙过程、楔体与推板受力、算例的阻力曲线（曲线图用论文风格） |
| `e1_condition.png`、`e1_handcalc.png`、`e1_calibration.png` | 软件截图，由 `make_manual_screenshots.py e1` 截取；标定图中的读数来自模拟的传感器，图题已注明，装置到位后换成实测 |
| `e2_*.png`（其余） | 软件截图，由 `make_manual_screenshots.py e2` 截取：在虚拟控制器上走完工况 A；三方对照和实验结果汇总用 2026-12-19 的实机记录 `work/verified/real_arm_20261219/accel_j1_cycloid_r4`，工况因此是当时的 J1 +15°、2 s，图题已注明。改了界面后要重截 |
| `e3_condition.png`、`e3_handcalc.png`、`e3_simulation.png`、`e3_check.png`、`e3_real_push.png`、`e3_compare.png` | 软件截图，由 `make_manual_screenshots.py e3` 截取；自检、推沙和三方对照的读数来自模拟的传感器和沙，图题已注明 |

## 内部分析用图

由 `make_internal_figures.py` 只从 `work/verified/real_arm_20261219/` 与 `fr5lab` 生成，嵌在 `docs/experiments/理论仿真实测物理量参考.md`（图 4-1a～c、4-2～4-4）与 `docs/hardware/FR5实机物理量手册.md`（图 2-1、2-2）；`kinematics_j4_acceleration_three_way.png` 也作为结果示例放在正式总纲（图 5）。脚本先核对 `trajectory.txt` 与重建的摆线轨迹一致，再作图。

| 图 | 内容 | 数据 |
|---|---|---|
| `kinematics_j4_position_three_way.png`、`kinematics_j4_velocity_three_way.png`、`kinematics_j4_acceleration_three_way.png` | J1 摆线 +15°/2 s 时 J4 中心的位移 \|Δr\|、速度 \|v\|、加速度 \|a\|，每个量一张图：上栏理论计算值（基点法）、仿真计算值（Chrono）、实验测量值 r1–r6 的均值与范围（±144 ms 局部二次拟合、按滞后对齐），下栏为对理论的误差（对数坐标）与判据线，实测统计量（RMS，位置为最大误差）画成细线或范围带，图例把统计量与判据配对 | `accel_j1_cycloid_r1..r6/actual_state_20004.csv`；Chrono 用 `src/sim/chrono_solve.py` 现算，不可用时省略 |
| `accel_fit_window_sweep.png` | 拟合半窗 0–240 ms 的误差 RMS：对理论（偏差 + 噪声）与对同样滤波的理论（只含噪声） | `accel_j1_cycloid_check_r1-6/acceleration_check.csv` |
| `sampling_time_jitter.png` | 关节角对 ±48 ms 局部二次拟合的残差随角速度线性增大，折算的采样时刻偏差分布 | r1–r6 状态 CSV |
| `lag_model.png` | 指令到实测 q<sub>1</sub> 的滞后：纯延时与“延时 + 一阶低通”两种模型的残差 | r1–r6 的 `trajectory.txt` 与状态 CSV |
| `real_arm_clearance.png` | 实机运动时可能到达的范围和需要清空的范围（俯视），嵌在 `docs/hardware/实机上课准备清单.md` | `presets.travel_range_deg` 的全部位形，正运动学算出连杆轴线与工具尖端，连杆外形按半径计入 |
| `controller_time_steps.png` | 20004 相邻帧的控制器时间间隔（6/12 ms 台阶）与 PC 接收间隔（约 10 ms） | `state_capture_10s/state_20004.csv` |

脚本打印的数值（2026-12-19 生成）：J4 对理论的误差 RMS，位置 0.091–0.136 mm、速度 1.25–1.42 mm/s、加速度 6.87–8.54 mm/s²（峰值 238）；Chrono 对理论 2.0 × 10⁻⁵ mm、2.4 × 10⁻⁶ mm/s、5.6 × 10⁻⁵ mm/s²；滞后 68–77 ms；六次运行误差最小的半窗都是 144 ms；残差斜率 0.55 mdeg/(°/s)，折算采样时刻偏差 RMS 0.59 ms；纯延时残差 9.3–11.5 mdeg，延时 36–46 ms + 一阶低通 τ 27–35 ms 后为 6.9–8.2 mdeg。

## 实验三理论与仿真的对照图

由 `make_dynamics_figures.py` 从 `work/verified/dynamics_20261224/` 与 `fr5lab` 生成（用当时的推板：高 80 mm、原点 120 mm、推进 200 mm），嵌在 `docs/experiments/推板推沙理论与仿真对照.md`。作图代码在 `src/fr5lab/plotting/dynamics.py`，命令行 `python3 -m fr5lab.experiments.dynamics.run compare` 用同一份。

| 图 | 内容 | 数据 |
|---|---|---|
| `dynamics_steady_horizontal.png`、`dynamics_steady_moment.png` | 四种深度与倾角的平均水平阻力、力矩（推进 20–60 mm）：平面楔体、修正后的理论、仿真；下栏为仿真与理论之差 | 5 mm 与 3.33 mm 间距外推到零间距，误差线是外推量 |
| `dynamics_d50_a90_horizontal.png`、`dynamics_d50_a60_horizontal.png` | 深 50 mm 时水平阻力随推进距离的变化 | 5 mm 间距，推进 200 mm |
| `dynamics_d50_a90_sand.png`、`dynamics_d50_a60_sand.png` | 板宽中间截面的砂速与理论破裂面 | 3.33 mm 间距的粒子文件，不入库；加 `--raw <完整算例目录>` 才重画 |
