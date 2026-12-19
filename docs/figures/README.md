# 文档配图

本目录的图都由入库脚本生成，改图时改脚本再重跑，不要手工编辑图片。在仓库根目录运行：

```bash
python3 docs/figures/make_formal_figures.py    # 正式指导书用图（约 10 s）
python3 docs/figures/make_internal_figures.py  # 内部分析用图，并打印文档引用的数值（约 5 s）
python3 docs/figures/build_formal_docx.py       # 由总纲 md 重新生成正式 docx，并读回核对
```

依赖都在 `src/sim/requirements.txt` 里（numpy、matplotlib、Pillow、pybullet），内部图另用 scipy，生成 docx 另用 python-docx。这两个只是文档工具，不在依赖文件里，需要时自行安装。中文字体用系统的 Noto Sans CJK，缺字体时退回 WenQuanYi 或 DejaVu。

## 正式指导书用图

由 `make_formal_figures.py` 生成，嵌在顶层 `机械臂理论力学实验.md` 和 `docs/experiments/机械臂理论力学实验.docx` 中。

| 图 | 内容 | 来源 |
|---|---|---|
| `fr5_structure_photo.jpg` | 实验室 FR5 照片标注：J1–J6、大臂、小臂、法兰上的红色六维力传感器 | `src/fr5_photo_arm.jpg`（由本地 `pics/` 原图裁剪、虚化背景得到；原图不入库） |
| `fr5_structure_cad.png` | CAD 渲染：(a) 整臂与基座坐标系 Oxyz、J1–J3 轴线；(b) 腕部 J4–J6、法兰中心、传感器坐标原点 O<sub>s</sub> 与 z<sub>s</sub> | `src/sim/assets/` 的 STL，`fr5lab.model.forward_kinematics` 求关节中心；起始位姿与实验二工况 A 相同 |
| `statics_hanging_weights.png` | 实验一：传感器下的开孔透明板挂砝码，侧视与俯视，合力作用点 C、新简化中心 O′ | 示意：孔距 20 mm、孔位 ±60 mm，两只砝码为例；俯视图 y<sub>s</sub> 朝下（z<sub>s</sub> 指向纸内，右手系） |
| `dynamics_plate_sand.png` | 实验三：推板推沙侧视（Coulomb 楔、合力 P、推进方向）与俯视（插入—推进—抬出路径） | Coulomb 楔按 φ = 35°、δ = 17.5°、α = 60°（后仰）、d = 50 mm 计算，与总纲和 SPH 方案的算例相同；起点距后壁 100 mm |
| `software_steps.png` | 实验软件的八步流程与“先仿真后实机”约束 | 示意 |

传感器为 D82 × 28 mm 圆柱，按实物尺寸画在法兰上；厂家 STEP 模型里没有传感器。

## 内部分析用图

由 `make_internal_figures.py` 只从 `work/verified/real_arm_20261219/` 与 `fr5lab` 生成，嵌在 `docs/experiments/理论仿真实测物理量参考.md`（图 4-1～4-4）与 `docs/hardware/FR5实机物理量手册.md`（图 2-1、2-2）；`accel_three_way_j4.png` 也作为结果示例放在正式总纲（图 5）。脚本先核对 `trajectory.txt` 与重建的摆线轨迹一致，再作图。

| 图 | 内容 | 数据 |
|---|---|---|
| `accel_three_way_j4.png` | J1 摆线 +15°/2 s 时 J4 中心加速度：理论（基点法）、Chrono、实测 r1–r6（关节角 ±144 ms 局部二次拟合、按滞后对齐），以及直接两次差分；下栏为逐时刻误差 | `accel_j1_cycloid_r1..r6/actual_state_20004.csv`；Chrono 用 `src/sim/chrono_solve.py` 现算，不可用时省略 |
| `accel_fit_window_sweep.png` | 拟合半窗 0–240 ms 的误差 RMS：对理论（偏差 + 噪声）与对同样滤波的理论（只含噪声） | `accel_j1_cycloid_check_r1-6/acceleration_check.csv` |
| `sampling_time_jitter.png` | 关节角对 ±48 ms 局部二次拟合的残差随角速度线性增大，折算的采样时刻偏差分布 | r1–r6 状态 CSV |
| `lag_model.png` | 指令到实测 q<sub>1</sub> 的滞后：纯延时与“延时 + 一阶低通”两种模型的残差 | r1–r6 的 `trajectory.txt` 与状态 CSV |
| `controller_time_steps.png` | 20004 相邻帧的控制器时间间隔（6/12 ms 台阶）与 PC 接收间隔（约 10 ms） | `state_capture_10s/state_20004.csv` |

脚本打印的数值（2026-12-19 生成）：J4 加速度对理论 RMS 8.5/8.3/8.5/8.4/6.9/7.1 mm/s²（峰值 238），六次运行误差最小的半窗都是 144 ms；残差斜率 0.55 mdeg/(°/s)，折算采样时刻偏差 RMS 0.59 ms；纯延时残差 9.3–11.5 mdeg，延时 36–46 ms + 一阶低通 τ 27–35 ms 后为 6.9–8.2 mdeg；Chrono 与理论差 6 × 10⁻⁵ mm/s²。
