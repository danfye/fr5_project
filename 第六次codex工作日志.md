# 第六次 Codex 工作日志

记录时间：2026-07-04

## 阶段定位

本阶段从 `8092` 第二次大改试验版开始。

用户判断后续改动会比较大，因此决定：

- `8090` 继续作为稳定版保留。
- `8091` 作为第一次试验版保留，不再默认承载大改。
- `8092` 作为第二次大改试验版，后续教学平台、学生模式、理论计算验证、报告系统等改动优先在这里实现。

## 当前版本分工

- 稳定版：`frontend_kinematics_work/kinematics_web`，地址 `http://127.0.0.1:8090/`
- 第一次试验版：`frontend_kinematics_work/kinematics_web_dev`，地址 `http://127.0.0.1:8091/`
- 第二次大改试验版：`frontend_kinematics_work/kinematics_web_8092`，地址 `http://127.0.0.1:8092/`
- 只读参考工程：`/home/fengyeshan/fr5_project`

后续默认修改 `kinematics_web_8092`。除非用户明确要求合回或修复旧版本，不直接修改 `8090` 和 `8091`。

## 8092 创建记录

已从 `frontend_kinematics_work/kinematics_web_dev` 复制创建：

```text
frontend_kinematics_work/kinematics_web_8092
```

复制时排除了运行产物：

- `logs/`
- `web_runs/`
- `kinematics_results/`
- `kinematics_job_logs/`
- `sync_job_logs/`
- `__pycache__/`

8092 已完成基础改造：

- 后端默认端口改为 `8092`。
- 启动/停止脚本中的工程路径改为 `kinematics_web_8092`。
- 8092 README 已标记为第二次大改试验版。
- 项目根 README、`frontend_version_record.md` 和主规划日志已更新版本分工。

## 验证状态

8092 已完成基础验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `http://127.0.0.1:8092/` 已启动并返回 `200`。
- `http://127.0.0.1:8092/api/status` 返回空闲状态：`{"running": false, "jobId": null}`。

注意：`8092` 仍与 `8090`/`8091` 共用 `FR5_CHRONO_DISPLAY=:104` 和 `FR5_VNC_PORT=5901`。多个页面可以同时打开，但不建议同时启动多个 Chrono 仿真任务。

## 当前继承能力

8092 从 8091 继承了当前主要能力：

- 统一 `开始实验` 入口。
- theory-only 模式启动虚拟仿真和理论结果生成，不连接真实机械臂。
- full 模式使用 `/api/sync/start`，复用虚拟仿真首帧 ready 后同步实机的链路。
- 虚拟仿真 `kinematics.csv` 下载能力。
- 理论/虚拟仿真/实际三方后处理图生成能力。
- 关节角、关节角速度、关节中心速度、速度分量和连杆绝对角速度对比图。
- Chrono cad-face 运动学对比链路，当前版本号应以 `2026-06-04_chrono_cad_face_model_v5` 为准。

## 本阶段主目标

用户希望把当前系统从演示工具推进为完整理论力学实验教学平台。

推荐总体方向：

- 学生实验模式：隐藏工程细节，保留实验任务、必要参数、开始实验、结果图、误差指标和结论填写区。
- 教师/调试模式：保留当前完整控制能力，包括 full 实机实验、详细日志、下载和 metadata。
- 实验模板系统：提供单关节运动、多关节同步运动、分时启动、启动平滑影响、误差观察等模板。
- 自动分析模块：计算理论/虚拟仿真的 RMS 误差、最大误差、最大误差时间点和速度峰值。
- 实验报告系统：保存学生预测、观察、误差原因、实验结论和结果图。

## 下一步优先任务

优先实现第一版“理论计算验证”模块。

目标流程：

1. 学生设置参数并运行实验。
2. 页面先不直接显示理论曲线，优先显示虚拟仿真曲线。
3. 系统指定一个检查任务，例如 `t = 3.00 s`、`J3 关节中心速度大小`。
4. 页面给出固定公式框架，例如 `v_P = omega x r` 或多关节速度叠加形式。
5. 学生输入计算结果，单位 `mm/s`。
6. 后端读取 `theoretical_joint_centers.csv`，取最接近时间点的 `J*_speed_mm_s` 作为标准答案。
7. 若误差在允许范围内，例如 `±5%` 或 `±2 mm/s`，则解锁理论曲线。
8. 若不通过，不直接给标准答案，只提示检查角速度单位、位置矢量方向、关节贡献项和速度单位。

第一版不建议做自由公式解析。优先实现“固定公式 + 数值验证 + 解锁理论曲线”。

## 开发边界

- 默认只修改 `frontend_kinematics_work/kinematics_web_8092`。
- 不修改 `/home/fengyeshan/fr5_project`。
- 不直接修改 `8090` 稳定版。
- 不直接修改 `8091` 第一次试验版。
- 涉及真实机械臂运动时，必须保留真实机械臂确认和安全提示。
- 未连接真实机械臂时，不运行 full 实机流程，默认只做 theory-only 和虚拟仿真。

## 启动与停止

启动 8092：

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8092
./start_kinematics_web.sh
```

停止 8092：

```bash
cd /home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8092
./stop_kinematics_web.sh
```

## 补充记录：理论计算验证第一版（2026-07-04）

本轮按用户确认的方向，只开发“学生输入计算核对”功能，不修改真实机械臂连接逻辑，不改变当前 `开始实验`、`theory-only`、`full` 和 `/api/sync/start` 流程。

已完成：

1. 在 8092 结果区新增“理论计算验证”面板。
2. 学生可输入：
   - 检查时间 `t`
   - 目标关节中心 `J1-J6`
   - 自己计算的速度大小，单位 `mm/s`
3. 后端新增 `/api/theory/check`：
   - 读取当前实验输出目录中的 `theoretical_joint_centers.csv`
   - 找到最接近学生输入时间的理论行
   - 读取对应 `J*_speed_mm_s` 作为标准理论速度
   - 使用 `max(2 mm/s, 标准理论值的 5%)` 作为允许误差
4. 计算通过后：
   - 返回标准理论值、学生误差和允许误差
   - 将当前任务标记为 `theory_unlocked = true`
   - 前端解锁带理论曲线的完整 `simulation_comparison/` 对比图
5. 计算未通过时：
   - 不返回标准理论速度
   - 不解锁理论曲线
   - 只提示学生检查角速度单位、位置矢量方向、前级关节贡献和速度单位
6. 新增 `student_observation/` 观察图：
   - 未通过理论计算前，前端只显示不含理论曲线的虚拟仿真/实际观察图
   - 通过理论计算后，前端才显示完整理论/虚拟仿真/实际对比图

实现范围：

- 修改 `frontend_kinematics_work/kinematics_web_8092/app.py`
- 修改 `frontend_kinematics_work/kinematics_web_8092/templates/index.html`
- 修改 `frontend_kinematics_work/kinematics_web_8092/static/app.js`
- 修改 `frontend_kinematics_work/kinematics_web_8092/static/styles.css`

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用 `/tmp/fr5_student_theory_check` 临时目录和历史 CSV 做后端自测：
  - 未解锁时返回 9 张 `student_observation/` 观察图。
  - 错误答案返回 `passed=false`，且不包含 `expectedSpeedMmS`。
  - 正确答案返回 `passed=true`，并将任务标记为已解锁。
  - 解锁后返回 10 张 `simulation_comparison/` 完整对比图。
- 8092 已重启，首页可访问并包含“理论计算验证”面板。
- `/api/theory/check` 在未运行实验时会明确返回：`请先运行实验并生成理论结果。`

注意：

- 本轮没有修改 8090 和 8091。
- 本轮没有修改 `/home/fengyeshan/fr5_project`。
- 本轮没有修改真实机械臂执行确认、MoveJ、ServoJ 或 ready 同步链路。

## 补充记录：理论计算验证自动选题（2026-07-04）

用户指出：如果题目允许选择 `J1` 或某些速度为 `0` 的时间点，学生直接填 `0` 就能通过，计算验证会失去教学意义。

本轮继续只修改 8092，并在上一版“理论计算验证”基础上调整为后端自动选题：

1. 学生不再默认自由选择检查时间和目标关节。
2. 后端在理论 CSV 生成后自动扫描 `theoretical_joint_centers.csv`，生成一道有意义的非零速度题。
3. 自动选题规则：
   - 排除 `J1`。
   - 优先从 `J3/J4/J5/J6` 中选题。
   - 避开实验开始和结束边界附近时间点。
   - 速度必须达到 `max(20 mm/s, 本次候选关节峰值速度的 20%)`。
   - 如果没有满足阈值的候选点，则退化为从 `J2-J6` 中选速度最大的非零点。
4. 前端显示系统生成的题目，例如：
   - 目标关节中心
   - 检查时间
   - 学生只需要输入速度大小 `mm/s`
5. `/api/theory/check` 不再使用学生提交的时间和关节作为判题依据，而是使用当前后端生成的题目 ID 和题目标准值。
6. 题目公开信息不包含标准理论速度；只有通过验证后才返回标准理论速度、误差和允许误差。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史 CSV 做 `/tmp/fr5_student_auto_challenge_check` 后端自测：
  - 自动选题结果为 `J5`，时间 `t = 1.408 s`，标准速度约 `130.561 mm/s`。
  - 公开题目信息不包含 `expectedSpeedMmS`。
  - 题目没有选到 `J1`。
  - 错误答案返回 `passed=false`，且不包含标准答案。
  - 正确答案返回 `passed=true`，并解锁完整 `simulation_comparison/` 图。
- 8092 已重启，页面已加载“系统题目时间 / 系统指定关节中心”的自动题目版本。

注意：

- 本轮仍未修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮仍未修改 8090、8091 或 `/home/fengyeshan/fr5_project`。

## 当前状态记录：已回到 8092（2026-07-09）

8093 加速度模块界面调整已经记录：

- 8093 新增加速度结果模块。
- 速度结果和加速度结果已拆分。
- 顶部实时区的 `关节加速度对照` 表已删除。
- 加速度曲线和加速度 CSV 下载保留。

当前工作上下文已切回 8092：

- 8092 已启动：`http://127.0.0.1:8092/`
- 已确认 8092 页面包含 `J4 速度大小代入公式`。
- 已确认 8092 页面未混入 8093 的 `关节加速度对照`、`虚拟仿真加速度结果` 或 `accelerationRows`。

下一步等待用户指定 8092 的具体操作。

## 8093 同步 8092 结果下载与输出目录清理（2026-07-09）

用户要求把 8092 里的最新页面改动迁移到 8093。

本轮只同步 8092 最近的结果展示改动，保留 8093 原有加速度模块：

1. 8093 结果对比图卡片新增直接下载按钮。
   - PNG 图片显示 `下载图片`。
   - CSV 等非图片文件显示 `下载文件`。
   - 原有 `打开查看` 操作保留。
2. 删除 8093 页面上的 `输出目录` 状态卡片。
3. 清理 8093 前端残留文案，清空结果显示时不再提“输出目录”。
4. 8093 独立的 `虚拟仿真速度结果`、`虚拟仿真加速度结果`、`下载速度 CSV`、`下载加速度 CSV` 保留。
5. 后端 `outputDir` 接口字段暂时保留，只是不再在页面展示，避免影响已有状态接口结构。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `templates/index.html`、`static/app.js`、`static/styles.css` 中已无 `输出目录`、`kinematicsOutputDir`、`output-dir-card` 页面引用。
- 8093 已重启：`http://127.0.0.1:8093/`。
- 抓取首页验证：页面保留 `虚拟仿真加速度结果`、`下载加速度 CSV`、`下载虚拟仿真运动学 CSV`，且不再包含输出目录相关元素。
- 抓取静态脚本验证：已包含 `打开查看`、`下载图片`、`下载文件` 操作。

## 8093 删除页面 CSV 下载按钮（2026-07-09）

用户要求去掉 CSV 下载按钮。

本轮只修改 8093 前端显示，不删除后端生成的 CSV 文件，也不删除已有 CSV 接口：

1. 删除顶部 `下载虚拟仿真运动学 CSV` 按钮。
2. 删除速度曲线卡片里的 `下载速度 CSV` 按钮。
3. 删除加速度曲线卡片里的 `下载加速度 CSV` 按钮。
4. 清理前端 JS 中对应的 `downloadVelocityCsv`、`downloadAccelerationCsv`、`downloadKinematicsCsv` 绑定和显示/隐藏逻辑。
5. 清理不再使用的 CSV 下载按钮样式和空结果操作区样式。
6. 结果对比图的图片下载按钮保留，方便下载 PNG 对比图。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `templates/index.html`、`static/app.js`、`static/styles.css` 中已无 `download*Csv`、`下载*CSV`、`downloadVelocityCsv`、`downloadAccelerationCsv`、`downloadKinematicsCsv` 页面按钮引用。
- 8093 已重启：`http://127.0.0.1:8093/`。
- 抓取首页验证：页面保留 `虚拟仿真速度结果` 和 `虚拟仿真加速度结果`，不再包含 CSV 下载按钮。
- 抓取静态脚本验证：结果对比图仍保留 `打开查看` 和 `下载图片` 操作。

## 8093 新增理论加速度快速差分曲线（2026-07-09）

用户确认采用快速可用版理论加速度曲线。

本轮只修改 8093，不改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路：

1. 后端新增 `generate_theoretical_acceleration_plot(...)`。
   - 数据源：运动学输出目录中的 `theoretical_joint_centers.csv`。
   - 读取 `J*_vx_mm_s`、`J*_vy_mm_s`、`J*_vz_mm_s` 理论速度分量。
   - 对每个速度分量按时间做中心差分：
     - 中间点：`[v(t+dt)-v(t-dt)] / [t+dt-(t-dt)]`
     - 边界点：使用前向/后向差分。
   - 合成加速度大小：`sqrt(ax^2 + ay^2 + az^2)`。
   - 输出 PNG：`theoretical_joint_center_accelerations.png`。
2. `/api/kinematics/status` 新增：
   - `theoreticalAccelerationPlot`
   - `theoreticalAccelerationPlotUrl`
3. 新增图片接口：
   - `/api/theoretical_acceleration_plot/<job_id>`
4. 前端 `虚拟仿真加速度结果` 区域增加第二张卡片：
   - `理论关节加速度曲线（快速差分）`
5. 新实验开始时会清空旧理论加速度图，避免残留。
6. 本轮没有恢复任何 CSV 下载按钮。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史 `theoretical_joint_centers.csv` 调用生成函数成功：
  - 输出 `theoretical_joint_center_accelerations.png`
  - PNG 尺寸 `1470 x 784`
- 前端仍无 `下载*CSV` 或 `download*Csv` 按钮引用。
- 8093 已重启：`http://127.0.0.1:8093/`。
- 抓取首页验证：页面包含 `虚拟仿真关节加速度曲线` 和 `理论关节加速度曲线（快速差分）`。
- 抓取静态脚本验证：已接入 `theoreticalAccelerationPlotUrl`。
- `/api/kinematics/status` 空闲状态响应正常：`{"running": false, "jobId": null}`。

## 8093 加速度模块改为只输出对比图（2026-07-09）

用户确认加速度模块仍然只输出对比图，不单独显示理论加速度曲线。

本轮只修改 8093：

1. 后端将上一版单独理论加速度 PNG 改为 `generate_acceleration_comparison_plot(...)`。
2. 加速度对比图数据源：
   - 理论：`theoretical_joint_centers.csv` 中 `J*_vx_mm_s`、`J*_vy_mm_s`、`J*_vz_mm_s` 中心差分后合成 `sqrt(ax^2 + ay^2 + az^2)`。
   - 虚拟仿真：`web_runs/<job_id>/joint_acceleration.csv` 中的 `J*_mm_s2`。
3. 输出 PNG：
   - `theoretical_virtual_joint_acceleration_compare.png`
   - 图形为 `2 x 3` 子图，每个关节一格。
   - 蓝线为理论快速差分，红线为虚拟仿真。
4. `/api/kinematics/status` 改为返回：
   - `accelerationComparisonPlot`
   - `accelerationComparisonPlotUrl`
5. 图片接口改为：
   - `/api/acceleration_comparison_plot/<job_id>`
6. 前端加速度区域改为唯一卡片：
   - 标题：`加速度对比结果`
   - 图名：`理论/虚拟仿真关节加速度对比图`
7. 删除前端单独 `虚拟仿真关节加速度曲线` 和 `理论关节加速度曲线（快速差分）` 显示逻辑。
8. 本轮没有恢复任何 CSV 下载按钮。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史理论 CSV 和历史虚拟仿真 `joint_acceleration.csv` 调用生成函数成功：
  - 输出 `theoretical_virtual_joint_acceleration_compare.png`
  - PNG 尺寸 `1890 x 1008`
- 前端已无 `理论关节加速度曲线`、`虚拟仿真关节加速度曲线`、`theoreticalAcceleration*`、`下载*CSV` 或 `download*Csv` 页面引用。
- 8093 已重启：`http://127.0.0.1:8093/`。
- 抓取首页验证：页面只包含 `加速度对比结果` 和 `理论/虚拟仿真关节加速度对比图`。
- 抓取静态脚本验证：只接入 `accelerationComparisonPlotUrl`，不再接入单独理论加速度图字段。
- `/api/kinematics/status` 空闲状态响应正常：`{"running": false, "jobId": null}`。

## 8093 删除独立速度/加速度结果区，统一到结果对比图（2026-07-09）

用户要求删除页面上方的 `虚拟仿真速度结果` 和 `加速度对比结果`，并把加速度对比结果统一到下方 `结果对比图`。

本轮只修改 8093 页面组织和结果展示，不改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路：

1. 前端删除独立区块：
   - `虚拟仿真速度结果`
   - `加速度对比结果`
2. 前端删除对应 DOM 和 JS 更新逻辑：
   - `velocityResultHint`
   - `velocityPlot`
   - `accelerationComparisonResultHint`
   - `accelerationComparisonPlot`
   - `updateAccelerationComparisonPlot(...)`
   - `updateSimulationPlots(...)`
3. 清理不再使用的独立曲线卡片样式：
   - `.simulation-artifacts`
   - `.simulation-plot-grid`
   - `.simulation-plot-card`
   - `.plot-card-heading`
4. 后端保留加速度对比图生成函数：
   - `generate_acceleration_comparison_plot(...)`
   - 输出 `theoretical_virtual_joint_acceleration_compare.png`
5. 后端将加速度对比图加入下方 `结果对比图` artifact 列表：
   - 标签：`理论/虚拟仿真关节加速度对比`
   - URL 走统一 artifact 接口：`/api/kinematics/artifact/<job_id>/theoretical_virtual_joint_acceleration_compare.png`
6. 加速度对比图只在理论解锁后的 `结果对比图` 中出现，避免在学生理论计算通过前提前展示理论结果。
7. 为避免读取未写完的仿真加速度 CSV，只有虚拟仿真进程结束后才生成并加入该对比图。
8. `/api/kinematics/status` 不再返回独立的 `accelerationComparisonPlotUrl`；页面结果统一依赖 `artifacts`。
9. 本轮没有恢复任何 CSV 下载按钮。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史理论 CSV 和历史虚拟仿真 `joint_acceleration.csv` 构造本地 job 测试 `list_kinematics_artifacts(...)`：
  - 返回 `theoretical_virtual_joint_acceleration_compare.png`
  - 标签为 `理论/虚拟仿真关节加速度对比`
  - URL 为统一 artifact 路径。
- 前端已无 `虚拟仿真速度结果`、`加速度对比结果`、独立速度图 DOM、独立加速度对比图 DOM、`下载*CSV` 或 `download*Csv` 页面引用。
- 补充验证（2026-07-10）：
  - 8093 已重启：`http://127.0.0.1:8093/`。
  - 抓取首页验证：页面只保留 `结果对比图`，不再包含 `虚拟仿真速度结果`、`加速度对比结果`、独立速度图 DOM、独立加速度对比图 DOM 或 CSV 下载按钮。
  - 抓取静态脚本验证：不再包含 `velocityResultHint`、`velocityPlot`、`accelerationComparisonPlot`、`accelerationComparisonResultHint`。
  - `/api/kinematics/status` 空闲状态响应正常：`{"running": false, "jobId": null}`。

## 换对话交接状态（2026-07-09）

当前建议从 8093 继续：

- 当前工作目录：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093`
- 8093 是加速度试验版。
- 当前页面只保留下方 `结果对比图` 作为图片结果输出区域。
- 结果卡片仍保留：
  - `打开查看`
  - `下载图片`
- CSV 下载按钮已经从页面删除，但后端 CSV 文件和旧接口未作为本轮重点删除。
- 加速度对比图生成逻辑已经存在：
  - 理论：由 `theoretical_joint_centers.csv` 的理论速度分量中心差分得到。
  - 虚拟仿真：读取 `web_runs/<job_id>/joint_acceleration.csv`。
  - 输出：`theoretical_virtual_joint_acceleration_compare.png`。
  - 展示位置：理论计算验证通过后，下方 `结果对比图` artifact 列表。
- 最近没有修改 8092。
- 最近没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。

## 8093 固定启动平滑时间为 1.5 s 并隐藏输入项（2026-07-12）

用户反馈启动平滑时间太小时实际曲线不明显，要求把平滑时间设置为 `1.5 s` 并隐藏页面上的启动平滑时间输入格。

本轮只修改 8093 参数默认值和页面显示，不改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路：

1. 页面删除可见的 `启动平滑时间 s` 输入行。
2. 页面保留隐藏字段：
   - `id="kinematicsSpeedRamp"`
   - `type="hidden"`
   - `value="1.5"`
3. 前端默认值新增：
   - `kinematicsDefaults.speedRamp = 1.5`
4. 前端提交实际实验参数时仍传 `speedRamp`，但学生不再需要手动设置。
5. 8093 后端两处 `speedRamp` 默认兜底从 `0.2/0.20` 改为 `1.5`：
   - 虚拟仿真参数兜底。
   - 运动学/实机任务参数兜底。
6. 校验范围仍保持 `0 <= speedRamp <= 2`，因此 `1.5` 在允许范围内。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 源码检查确认：
  - 页面不再包含可见的 `启动平滑时间 s` 标签。
  - `kinematicsSpeedRamp` 隐藏字段值为 `1.5`。
  - 8093 后端默认 `speedRamp` 为 `1.5`。
- 8093 已重启：`http://127.0.0.1:8093/`。
- 抓取首页验证：页面不再包含可见的 `启动平滑时间 s` 标签，只保留隐藏字段 `kinematicsSpeedRamp value="1.5"`。
- 抓取静态脚本验证：`kinematicsDefaults.speedRamp = 1.5`。

## 8092 对比图下载与输出目录显示清理（2026-07-09）

用户希望对比图可以直接选择下载，并要求删掉页面上的输出目录显示。

本轮只修改 8092 页面显示，不删除磁盘中的实验结果文件夹或结果文件：

1. 虚拟仿真/实际观察图、完整理论对比图等结果卡片新增直接下载按钮。
   - 图片结果显示为 `下载图片`。
   - CSV 等非图片结果显示为 `下载文件`。
   - 原有 `打开查看` 链接保留。
2. 删除实际实验结果顶部的 `输出目录` 状态卡片。
3. 清理前端残留文案，清空结果时不再提示“输出目录”，改为提示文件仍保留在本地结果文件中。
4. 后端返回的 `outputDir` 字段暂时保留，避免影响已有接口结构；只是前端不再展示。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `templates/index.html`、`static/app.js`、`static/styles.css` 中已无 `输出目录`、`kinematicsOutputDir`、`output-dir-card` 页面引用。
- 8092 已重启：`http://127.0.0.1:8092/`。
- 抓取首页验证：页面不再包含 `输出目录`、`kinematicsOutputDir`、`output-dir-card`，原有 `下载虚拟仿真运动学 CSV` 入口保留。

## 补充记录：8092 对比图卡片新增直接下载按钮（2026-07-09）

用户要求：对比图可以有一个按钮直接选择下载。

本轮只修改 8092：

1. 对 `kinematicsArtifacts` 中渲染出的结果卡片增加操作区。
2. PNG 对比图卡片新增：
   - `打开查看`
   - `下载图片`
3. 非 PNG 文件卡片新增：
   - `打开查看`
   - `下载文件`
4. 下载按钮使用浏览器原生 `download` 属性，并自动生成相对干净的文件名。
5. 保留原有图片预览和标题链接，不改变理论计算验证、解锁逻辑或结果文件生成逻辑。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。

注意：

- 本轮没有修改后端计算逻辑。
- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8090、8091、8093 或 `/home/fengyeshan/fr5_project`。

## 最新记录：8093 加速度界面调整完成，准备回到 8092（2026-07-09）

本轮围绕 8093 加速度模块做了界面调整：

1. 新增 8093 加速度模块试验版。
2. 将速度结果和加速度结果拆成独立区域。
3. 删除顶部实时状态区中的 `关节加速度对照` 表，避免占用页面空间。
4. 保留 `虚拟仿真加速度结果`、`joint_acceleration.png` 曲线和 `下载加速度 CSV`。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 8093 已重启并确认页面不再包含 `关节加速度对照` 或 `accelerationRows`。

注意：

- 8093 的加速度结果仍基于当前仿真侧 `cad_face_probe` 工程参考点，不是最终理想关节中心点定义。
- 本轮没有修改后端加速度计算逻辑。
- 本轮没有修改 8090、8091、8092。
- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 `/home/fengyeshan/fr5_project`。

接下来工作上下文切回 8092。

## 补充记录：新增 8093 加速度模块试验版（2026-07-09）

用户要求：新增 `8093`，加入加速度模块，用于查看效果。

本轮新建：

1. 从 `frontend_kinematics_work/kinematics_web_8092` 复制出：
   - `frontend_kinematics_work/kinematics_web_8093`
2. 复制时不保留旧运行产物内容：
   - `logs/`
   - `web_runs/`
   - `kinematics_results/`
   - `kinematics_job_logs/`
   - `sync_job_logs/`
   - `__pycache__/`
3. 8093 默认端口调整为 `8093`。
4. 8093 启动/停止脚本内部工程路径已改成本目录。

加速度模块改动：

1. 后端新增 `generate_acceleration_plot(...)`，读取虚拟仿真输出的 `joint_acceleration.csv` 并生成 `joint_acceleration.png`。
2. `/api/status` 新增：
   - `accelerationPlot`
   - `accelerationPlotUrl`
   - `accelerationCsv`
   - `accelerationCsvUrl`
3. 新增接口：
   - `/api/acceleration_plot/<job_id>`
   - `/api/acceleration_csv/<job_id>`
4. 前端新增“关节加速度对照”实时表，单位 `mm/s^2`。
5. 前端新增“虚拟仿真速度/加速度曲线”区域。
6. 前端新增“下载虚拟仿真加速度 CSV”入口。

说明：

- 当前加速度仍沿用仿真侧 `cad_face_probe` 关节轴定义点。
- 这组点目前只是大致可用的工程参考点，不是最终理想关节中心定义；后续仍需进一步校正。
- 本轮没有修改 8090、8091、8092。
- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 `/home/fengyeshan/fr5_project`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `frontend_version_record.md` 已登记 8093。
- 8093 已启动：`http://127.0.0.1:8093/`。
- 已通过 `/api/start` 运行一次 1.2 秒仅虚拟仿真 smoke，不连接真实机械臂。
- smoke 任务 `0f78f1eeb597456989245bbba984a9d3` 已生成：
  - `joint_acceleration.csv`
  - `joint_acceleration.png`
  - `joint_velocity.csv`
  - `joint_velocity.png`
  - `kinematics.csv`
- `joint_acceleration.csv` 中有非零加速度数据，例如 `t=0.102 s` 时 J4 加速度约 `1270.782 mm/s^2`。

## 补充记录：8093 速度界面和加速度界面分开（2026-07-09）

用户要求：把加速度和速度界面分开。

本轮只修改 8093：

1. 实时数据区拆成两个独立模块：
   - `速度模块`
   - `加速度模块`
2. 结果区拆成两个独立区域：
   - `虚拟仿真速度结果`
   - `虚拟仿真加速度结果`
3. 下载入口拆开：
   - 速度曲线卡片内显示 `下载速度 CSV`
   - 加速度曲线卡片内显示 `下载加速度 CSV`
   - 原输出目录行只保留 `下载虚拟仿真运动学 CSV`
4. 前端状态提示拆开：
   - 速度曲线有独立提示。
   - 加速度曲线有独立提示。
5. 新实验开始时分别清空速度图、加速度图、速度 CSV 链接和加速度 CSV 链接，避免旧结果混在一起。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。

注意：

- 本轮没有修改后端计算逻辑。
- 本轮没有修改 8090、8091、8092。
- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 `/home/fengyeshan/fr5_project`。

## 补充记录：8093 删除实时关节加速度对照表（2026-07-09）

用户反馈：`关节加速度对照` 太占位置，要求直接删掉。

本轮只修改 8093：

1. 从虚拟仿真状态区删除整块 `关节加速度对照` 表。
2. 清理前端 JS 中对应的：
   - `accelerationRows`
   - `createAccelerationRows(...)`
   - `updateEndpointAccelerationReadout(...)`
3. 清理不再使用的 `.acceleration-panel` 样式。
4. 保留下方独立的 `虚拟仿真加速度结果` 区域。
5. 保留加速度曲线 `joint_acceleration.png` 和加速度 CSV 下载。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 页面源码已确认不再包含 `关节加速度对照`、`accelerationRows`。

注意：

- 本轮没有修改后端计算逻辑。
- 本轮没有修改 8090、8091、8092。
- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 `/home/fengyeshan/fr5_project`。

## 补充记录：理论计算题加入可直接代入公式模板（2026-07-04）

用户要求给出一个能够直接把页面简化数据带入并算出答案的公式，作为学生验算 J4 速度大小的模板。

本轮继续只修改 8092，并在“理论计算验证”面板中加入 `J4 速度大小代入公式`：

1. 对每个来源关节 `i = 1, 2, 3`，学生可使用简化表中的 `omega_i`、`r_i`、`sin(theta_i)` 和速度方向单位向量 `d_i` 分别计算分量：
   - `v_ix = omega_i * r_i * sin(theta_i) * d_ix`
   - `v_iy = omega_i * r_i * sin(theta_i) * d_iy`
   - `v_iz = omega_i * r_i * sin(theta_i) * d_iz`
2. 再做三个来源关节的分量叠加：
   - `v_x = v_1x + v_2x + v_3x`
   - `v_y = v_1y + v_2y + v_3y`
   - `v_z = v_1z + v_2z + v_3z`
3. 最后求 J4 速度大小：
   - `|v_J4| = sqrt(v_x^2 + v_y^2 + v_z^2)`

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 8092 已重启。
- 使用 `curl http://127.0.0.1:8092/` 拉取首页后确认页面包含：
  - `J4 速度大小代入公式`
  - `v_ix = omega_i * r_i * sin(theta_i) * d_ix`
  - `|v_J4| = sqrt(v_x^2 + v_y^2 + v_z^2)`

注意：

- 本轮只是补充学生计算公式模板，没有修改理论判题答案泄露逻辑。
- 本轮仍未修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮仍未修改 8090、8091 或 `/home/fengyeshan/fr5_project`。

## 补充记录：修复小数输入时小数点被自动整理的问题（2026-07-09）

用户反馈：页面数据输入时，小数点不能很好地输入。

原因定位：

- 8092 前端对带 `data-round` 的数字输入框绑定了 `input/change/blur` 三类事件。
- `input` 事件会在每敲一个字符时触发自动四舍五入和去尾零。
- 因此用户输入 `0.05`、`1.234` 这类小数时，中间状态如 `0.`、`0.0` 会被立刻整理成 `0`，导致后续小数输入不顺畅。

本轮修改：

1. 只修改 `frontend_kinematics_work/kinematics_web_8092/static/app.js`。
2. 移除数字输入框在 `input` 事件上的自动整理。
3. 保留 `change` 和 `blur` 事件整理，因此用户离开输入框或提交变更后，页面仍会自动按 `data-round` 做最终格式化。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 8092 已重启。
- 通过 `curl http://127.0.0.1:8092/static/app.js` 确认服务端输出的新脚本中，数字输入框只保留 `change` 和 `blur` 整理，不再在 `input` 时整理。

注意：

- 本轮没有修改后端计算、理论判题或答案解锁逻辑。
- 本轮仍未修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮仍未修改 8090、8091 或 `/home/fengyeshan/fr5_project`。

## 补充记录：理论计算数据简化展示（2026-07-04）

用户反馈：上一版给出的坐标、轴向量、cad-face 长度和图纸长度太乱太杂，不利于学生使用。

本轮继续只修改 8092，将理论计算题的数据展示改为“默认简化、原始数据折叠”：

1. 默认只显示“简化计算数据”表。
2. 简化表每行对应一个来源关节 `J1/J2/J3`，字段为：
   - `omega rad/s`
   - `|r 到 J4| mm`
   - `sin(theta)`
   - `速度方向单位向量`
   - 本项计算提示：`omega x |r| x sin(theta)`
3. 页面提示学生先分别计算 `J1/J2/J3` 对 J4 的速度贡献，再合成为 J4 速度大小。
4. 原始向量数据折叠到“展开原始向量数据”。
5. cad-face 等效臂长和图纸/草稿参考尺寸折叠到“展开臂长参考”。
6. 后端公开题目信息仍不包含标准理论速度；简化表只提供可代入公式的数据。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史 CSV 做 `/tmp/fr5_student_simplified_table_check` 后端自测：
  - 题目仍固定为 `J4`。
  - 公开题目信息不包含 `expectedSpeedMmS`。
  - 简化贡献项包含 `J1/J2/J3` 的 `omegaRadS`、`rNormMm`、`sinTheta` 和 `directionUnit`。
- 8092 已重启，页面已加载“简化计算数据 / 展开原始向量数据 / 展开臂长参考”版本。

注意：

- 简化表仍保留速度方向单位向量，因为只给速度大小贡献会误导学生直接相加；J4 速度严格来说需要向量叠加后再求大小。
- 本轮仍未修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮仍未修改 8090、8091 或 `/home/fengyeshan/fr5_project`。

## 补充记录：理论计算题固定 J4 并显示计算参数（2026-07-04）

用户指出：教学上最好让学生计算 `J4`，并且页面必须给出各臂长度和计算所需几何参数，否则学生无法独立计算。

本轮继续只修改 8092，并在理论计算验证模块上做以下调整：

1. 理论计算题目固定为 `J4 关节中心速度大小`。
2. 后端不再从 `J3-J6` 中自由选题；现在只扫描 `J4_speed_mm_s`：
   - 避开实验开始/结束边界附近时间点。
   - 要求 J4 速度达到 `max(20 mm/s, J4 峰值速度的 20%)`。
   - 如果当前实验参数下 J4 没有合适非零速度点，则不生成题目，提示需要先运行实验或调整运动参数。
3. 后端公开题目信息仍不包含标准理论速度，但会提供学生计算所需参数：
   - 题目时间
   - 目标点 `J4`
   - 当前 `J1/J2/J3/J4` 关节角
   - 当前 `J1/J2/J3` 角速度，单位同时给出 `deg/s` 和 `rad/s`
   - `J1/J2/J3/J4` 关节中心坐标
   - `J1/J2/J3` 转轴单位向量
   - `r_J1->J4`、`r_J2->J4`、`r_J3->J4` 位置矢量和长度
   - 相邻关节中心的 cad-face 等效长度和图纸/草稿参考长度
4. 前端“理论计算验证”面板新增：
   - `J4 速度计算参数` 表
   - `臂长参考` 表
   - 公式提示：`v_J4 = omega1 x r1->4 + omega2 x r2->4 + omega3 x r3->4`
5. 判题标准仍使用 8092 当前 cad-face 理论 CSV；臂长参考中同时标注图纸/草稿尺寸，避免学生误把草稿尺寸当作唯一判题几何。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史 CSV 做 `/tmp/fr5_student_j4_challenge_check` 后端自测：
  - 自动题目固定为 `J4`。
  - 样例题目时间 `t = 1.408 s`，标准速度约 `123.232 mm/s`。
  - 公开题目信息不包含 `expectedSpeedMmS`。
  - 公开题目信息包含 `J1->J4`、`J2->J4`、`J3->J4` 位置矢量。
  - 公开题目信息包含 `J1/J2/J3` 转轴单位向量。
  - 公开题目信息包含 cad-face 和图纸/草稿臂长参考。
  - 错误答案返回 `passed=false`，且不包含标准答案。
  - 正确答案返回 `passed=true`，并解锁完整理论对比图。
- 8092 已重启，页面已加载“系统题目时间 / 系统指定关节中心 / J4 速度计算参数 / 臂长参考”版本。

注意：

- 本轮仍未修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮仍未修改 8090、8091 或 `/home/fengyeshan/fr5_project`。
## 当前状态记录：已回到 8092（2026-07-09）

8093 加速度模块界面调整已经记录：

- 8093 新增加速度结果模块。
- 速度结果和加速度结果已拆分。
- 顶部实时区的 `关节加速度对照` 表已删除。
- 加速度曲线和加速度 CSV 下载保留。

当前工作上下文已切回 8092：

- 8092 已启动：`http://127.0.0.1:8092/`
- 已确认 8092 页面包含 `J4 速度大小代入公式`。
- 已确认 8092 页面未混入 8093 的 `关节加速度对照`、`虚拟仿真加速度结果` 或 `accelerationRows`。

下一步等待用户指定 8092 的具体操作。

## 8093 结果对比图加入位置和加速度对比（2026-07-12）

用户要求：下方 `结果对比图` 中需要同时包含加速度对比和位置对比。

本轮修改范围只限 8093：

1. 保持现有加速度对比图入口：
   - 文件：`theoretical_virtual_joint_acceleration_compare.png`
   - 标签：`理论/虚拟仿真关节加速度对比`
   - 仍统一显示在下方 `结果对比图` 列表，不再单独开加速度结果区。
2. 新增关节中心位置分量对比图：
   - 后端新增 `plot_three_way_center_position_comparison(...)`。
   - 对 `J1-J6` 分别输出 `x/y/z` 三个位置分量曲线。
   - 输出目录：`simulation_comparison/joint_center_position_components_compare/`
   - 输出文件：
     - `J1_position_components_compare.png`
     - `J2_position_components_compare.png`
     - `J3_position_components_compare.png`
     - `J4_position_components_compare.png`
     - `J5_position_components_compare.png`
     - `J6_position_components_compare.png`
3. `generate_simulation_comparison_artifacts(...)` 已接入位置对比图生成和缓存检查。
4. `list_kinematics_artifacts(...)` 已把 6 张位置对比图加入下方 `结果对比图` 的显示顺序和中文标签：
   - 有实际数据时显示为 `Jx 理论/虚拟仿真/实际位置分量对比`。
   - 没有实际数据时显示为 `Jx 理论/虚拟仿真位置分量对比`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史运行数据做后端生成验证：
  - `kinematics_results/fr5_web_input_fee802d4_20260710_161931`
  - `web_runs/582d347e8a464afab9f0dbc51598a41c`
  - `list_kinematics_artifacts(...)` 返回 17 个结果图条目。
  - 已确认包含 6 张位置分量对比图。
  - 已确认包含 `理论/虚拟仿真关节加速度对比`。
- 8093 已重启并验证页面可访问：`http://127.0.0.1:8093/`

注意：

- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8092、8091、8090 或 `/home/fengyeshan/fr5_project`。

## 8093 统一所有对比图的曲线类别颜色和线型（2026-07-12）

用户要求：所有图中同一个类别的曲线类型和颜色保持一致。

本轮只修改 8093 的绘图样式：

1. 新增统一曲线样式常量：
   - 理论：蓝色实线 `#1f77b4`
   - 虚拟仿真：绿色虚线 `#2ca02c`
   - 实际原始：浅红色细实线 `#F2A6A6`，透明度 `0.45`
   - 实际平滑：红色实线 `#d62728`
2. 已统一以下图中的理论/虚拟仿真/实际曲线样式：
   - 理论/虚拟仿真/实际关节角度对比
   - 理论/虚拟仿真/实际关节角速度对比
   - 理论/虚拟仿真/实际关节中心总速度对比
   - 理论/虚拟仿真/实际力臂绝对角速度对比
   - `J1-J6` 速度分量对比
   - `J1-J6` 位置分量对比
   - 理论/虚拟仿真关节中心加速度对比
   - 理论验证前的观察图，包括位置、速度和加速度观察图
3. 之前分量图中 `x/y/z` 或 `vx/vy/vz` 会改变曲线颜色；现在颜色只表示数据类别，不再表示分量。
4. 已提升观察图和完整对比图版本号，强制旧 PNG 重新生成，避免页面继续显示旧样式缓存。
5. 单独的 `joint_velocity.png` / `joint_acceleration.png` 仍保留 J1-J6 按关节编号配色，因为它们不是理论/仿真/实际类别对比图。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 8093 已重启：`http://127.0.0.1:8093/`
- 重启后的真实接口 `/api/kinematics/status` 已确认正常返回 16 张观察图。
- 已通过图片接口下载验证：
  - 位置图 PNG：`1500 x 1350`
  - 加速度图 PNG：`1500 x 1800`

注意：

- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8092、8091、8090 或 `/home/fengyeshan/fr5_project`。

## 8093 启动平滑时间改为 0.15 秒（2026-07-12）

用户要求：将隐藏的 `启动平滑时间` 从 1.5 s 改为 0.15 s。

本轮只修改 8093：

1. `templates/index.html`
   - 隐藏输入 `kinematicsSpeedRamp` 的值从 `1.5` 改为 `0.15`。
2. `static/app.js`
   - `kinematicsDefaults.speedRamp` 从 `1.5` 改为 `0.15`。
3. `app.py`
   - 虚拟仿真参数校验里的 `speedRamp` 后端默认值从 `1.5` 改为 `0.15`。
   - 实际实验轨迹生成参数里的 `speedRamp` 后端默认值从 `1.5` 改为 `0.15`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 8093 已重启：`http://127.0.0.1:8093/`
- 已通过页面输出确认：
  - `<input id="kinematicsSpeedRamp" type="hidden" value="0.15" ...>`
- 已通过静态脚本输出确认：
  - `speedRamp: 0.15`

注意：

- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8092、8091、8090 或 `/home/fengyeshan/fr5_project`。

## 8093 修复未解锁状态下缺少位置/加速度观察图（2026-07-12）

用户反馈：下方 `结果对比图` 里仍然没有加速度和位置图。

原因定位：

- 页面当前处于 `theoryUnlocked=false`，也就是理论计算验证前的观察图状态。
- 这一状态只返回 `student_observation/...` 下的观察图。
- 上一轮只把位置图和理论/虚拟仿真加速度图加入了解锁后的完整对比图列表，因此未解锁时页面仍只显示 9 张原有速度观察图。

本轮修复：

1. 未解锁观察图新增 `J1-J6` 关节中心位置分量图：
   - `student_observation/joint_center_position_components_observation/J1_position_components_observation.png`
   - ...
   - `student_observation/joint_center_position_components_observation/J6_position_components_observation.png`
2. 未解锁观察图新增关节中心加速度图：
   - `student_observation/joint_center_acceleration_observation.png`
3. `list_kinematics_artifacts(...)` 已把这些图加入下方 `结果对比图` 返回列表。
4. 观察图标签会根据是否存在实际实验 CSV 自动区分：
   - theory-only 时显示为 `虚拟仿真位置分量` / `虚拟仿真关节中心加速度`。
   - full 实验有实际 CSV 时显示为 `虚拟仿真/实际位置分量` / `虚拟仿真/实际关节中心加速度`。
5. 新增重启后恢复最近一次完成结果的轻量逻辑：
   - 从最近的 `kinematics_results/.../theoretical_joint_centers.csv` 恢复运动学结果。
   - 从最近的 `web_runs/.../kinematics.csv` 恢复虚拟仿真结果。
   - 只用于页面继续展示结果图，不启动真实机械臂或仿真进程。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用当前运行数据模拟未解锁状态：
  - 返回 16 张观察图。
  - 已确认包含 6 张位置分量图。
  - 已确认包含 1 张关节中心加速度图。
- 8093 已重启：`http://127.0.0.1:8093/`
- 重启后的真实接口 `/api/kinematics/status` 已确认返回：
  - `student_observation/joint_center_position_components_observation/J1-J6_position_components_observation.png`
  - `student_observation/joint_center_acceleration_observation.png`
- 已通过图片接口下载验证：
  - 位置图 PNG：`1500 x 1350`
  - 加速度图 PNG：`1500 x 1800`

注意：

- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8092、8091、8090 或 `/home/fengyeshan/fr5_project`。

## 8093 隐藏总时长并自动按最大结束时间加 1 秒（2026-07-12）

用户要求：隐藏 `总时长`，并让它自动变成上方运动时间中最大的结束时间加 1 秒。

本轮只修改 8093：

1. `templates/index.html`
   - 删除可见的 `总时长` 输入行。
   - 保留隐藏字段 `duration`，用于提交自动计算出的总时长。
   - 使用说明中移除手动填写 `总时长` 的说明和示例行。
2. `static/app.js`
   - 新增 `durationFromEnds(ends)`。
   - 每次提交时自动计算：`duration = max(J1-J6 结束时间) + 1`。
   - 自动把结果写回隐藏的 `duration` 字段。
   - 校验提示改为 `自动总时长`。
3. `app.py`
   - 虚拟仿真后端不再信任传入的 `duration`，统一用 `max(ends)+1` 计算。
   - 实际实验轨迹生成后端也统一用 `max(ends)+1` 计算。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 后端样例验证：
  - 输入结束时间最大值 `4.2`，即使请求传 `duration=999`，虚拟仿真和实际实验命令都使用 `5.2`。
- 8093 已重启：`http://127.0.0.1:8093/`
- 页面输出确认只剩隐藏字段：
  - `<input id="duration" type="hidden" value="1" ...>`
- 静态脚本输出确认包含：
  - `durationFromEnds`
  - `durationInput.value = formatRoundedNumber(duration, 6)`

注意：

- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8092、8091、8090 或 `/home/fengyeshan/fr5_project`。

## 8093 结果对比图默认显示范围调整（2026-07-12）

用户要求：结果对比图默认不要显示全部图，默认只突出关键图；但随后确认“总速度、总加速度也要显示”。

本轮只修改 8093 前端显示筛选逻辑：

1. `templates/index.html`
   - 在 `结果对比图` 标题旁新增 `显示全部图` 勾选项。
   - 默认不勾选时只显示重点图。
   - 勾选后显示后端返回的全部观察图或完整对比图。
2. `static/app.js`
   - 新增默认图筛选逻辑。
   - 默认显示：
     - J4 位置分量图。
     - J4 速度分量图。
     - 关节中心总速度图。
     - 关节中心总加速度图。
   - `显示全部图` 勾选后恢复显示全部 `artifacts`。
   - 页面提示文案改为 `当前显示 J4、总速度和总加速度...`。
3. 8093 本地 `change_log.md` 已同步记录该调整。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 8093 已重启：`http://127.0.0.1:8093/`
- 当前接口返回 16 张观察图，默认筛选后显示 4 张：
  - `student_observation/joint_center_position_components_observation/J4_position_components_observation.png`
  - `student_observation/joint_center_speed_observation.png`
  - `student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png`
  - `student_observation/joint_center_acceleration_observation.png`

注意：

- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8092、8091、8090 或 `/home/fengyeshan/fr5_project`。

## 8093 新增方案/Level 参数预设栏（2026-07-13）

用户要求：在 `输入参数` 下面新增一个栏位，包含：

1. 第一个选项：选择 `方案1` 到 `方案5`。
2. 第二个选项：选择 `Level1` 到 `Level3`。
3. 第三个控件：`应用` 按钮。
4. 总共 15 种组合。
5. 当前每一组先只把初始角度设置为 `[0, -90, 90, 0, 0, 0]`，其他参数暂不设置。

本轮只修改 8093：

1. `templates/index.html`
   - 在 `输入参数 / 共用运动输入` 下方、关节参数表格上方新增预设栏。
   - 新增 `presetPlan` 下拉框，包含 `方案1` 到 `方案5`。
   - 新增 `presetLevel` 下拉框，包含 `Level1` 到 `Level3`。
   - 新增 `applyPresetBtn` 按钮，文字为 `应用`。
2. `static/app.js`
   - 新增 `presetInitialAngles = [0, -90, 90, 0, 0, 0]`。
   - 新增 `motionPresets`，包含 `plan1-plan5` 与 `level1-level3` 的 15 组组合。
   - 当前每组只定义 `initialAngles`。
   - 新增 `applySelectedPreset()`：
     - 根据当前方案和 Level 找到对应预设。
     - 只写入 `.initial-angle` 输入框。
     - 不修改角速度、开始时间、结束时间。
   - 给 `applyPresetBtn` 绑定点击事件。
3. `static/styles.css`
   - 新增 `.preset-panel` 样式。
   - 让下拉框样式与输入框一致。
   - 移动端自动改为单列布局。
4. `change_log.md`
   - 已记录新增预设栏和 15 组预设结构。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用 Node 轻量校验确认：
  - 预设组合数量为 15。
  - 每组 `initialAngles` 都为 `[0, -90, 90, 0, 0, 0]`。
- 8093 已重启：`http://127.0.0.1:8093/`
- 已从服务端抓取页面和静态 JS 确认包含：
  - `presetPlan`
  - `presetLevel`
  - `applyPresetBtn`
  - `motionPresets`
  - `applySelectedPreset`

注意：

- 本轮没有修改真实机械臂连接、执行确认、MoveJ、ServoJ 或 ready 同步链路。
- 本轮没有修改 8092、8091、8090 或 `/home/fengyeshan/fr5_project`。

## 8093 换对话交接记录（2026-07-13 12:45:43 +0800）

当前建议新对话继续默认操作版本：

- 当前主要工作版本：`frontend_kinematics_work/kinematics_web_8093`
- 当前访问地址：`http://127.0.0.1:8093/`
- 当前重点方向：学生输入参数、运行实验、理论计算核对、下方结果对比图展示。

8093 当前关键状态：

- 启动平滑时间已隐藏，固定为 `0.15 s`。
- 总时长已隐藏，由 `J1-J6` 的最大结束时间自动加 `1 s` 得到。
- 结果对比图默认显示 `J4 + 总速度 + 总加速度`，勾选 `显示全部图` 后显示全部图。
- 未解锁理论计算时也能显示位置观察图、速度观察图和加速度观察图。
- 解锁后完整对比图中包含位置、速度和加速度相关对比图。
- 所有理论/虚拟仿真/实际类别曲线的颜色和线型已统一。
- 已新增 `方案1-5` 与 `Level1-3` 的 15 组预设入口；当前只预设初始角度 `[0, -90, 90, 0, 0, 0]`。

后续可优先做的工作：

1. 给 15 组预设逐步补充角速度、开始时间、结束时间。
2. 根据 Level 区分题目难度，例如单关节、双关节、多关节组合。
3. 继续优化学生理论计算核对区，让预设参数和题目难度对应。
4. 当前不建议改真实机械臂连接链路，除非用户明确要求。

最近验证状态：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 8093 服务已重启并可通过 `http://127.0.0.1:8093/` 访问。

## 8092 自动误差分析第一版（2026-07-13 13:20 +0800）

本轮按第六次日志中的教学平台主线，继续回到 `frontend_kinematics_work/kinematics_web_8092`，补上第一版自动分析模块。上一条交接记录里 8093 仍是加速度模块试验版；本轮没有改动 8093。

实现内容：

1. 后端新增教学分析指标生成：
   - 读取当前任务的 `theoretical_joint_centers.csv`。
   - 读取当前虚拟仿真的 `web_runs/<job_id>/kinematics.csv`。
   - 如果存在 `actual_joint_centers_and_velocities.csv`，额外生成理论/实际误差指标。
2. 指标内容：
   - 每个关节中心速度大小的 RMS 误差。
   - 平均绝对误差。
   - 最大绝对误差。
   - 最大误差发生时间点。
   - 理论峰值速度。
   - 虚拟仿真或实际曲线峰值速度。
   - RMS 误差占理论峰值百分比。
3. 教学解锁规则：
   - 理论曲线未解锁时，状态接口不返回误差指标。
   - 学生通过理论计算验证并解锁理论曲线后，才返回自动误差分析结果，避免提前泄露理论曲线信息。
4. 输出文件：
   - 解锁并生成指标后，会在当前实验输出目录写入 `teaching_analysis_metrics.json`。
5. 前端新增“自动误差分析”区域：
   - 显示最大速度误差摘要。
   - 分别显示“理论 vs 虚拟仿真”和可选“理论 vs 实际”的指标表。
   - 实际曲线存在时，误差指标使用当前平滑窗口对应的移动平均结果。

修改范围：

- `frontend_kinematics_work/kinematics_web_8092/app.py`
- `frontend_kinematics_work/kinematics_web_8092/templates/index.html`
- `frontend_kinematics_work/kinematics_web_8092/static/app.js`
- `frontend_kinematics_work/kinematics_web_8092/static/styles.css`

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用历史 CSV 复制到 `/tmp/fr5_metrics_selftest_sim_only` 做函数级自测：
  - 生成 1 组 `理论 vs 虚拟仿真` 指标。
  - 生成 `teaching_analysis_metrics.json`。
- 使用历史 CSV 复制到 `/tmp/fr5_metrics_selftest_with_actual` 做函数级自测：
  - 生成 2 组指标：`理论 vs 虚拟仿真`、`理论 vs 实际`。
  - 确认 `hasActual=true`。
- 8092 已在宿主侧重启：`http://127.0.0.1:8092/`。
- 宿主侧接口验证：
  - `http://127.0.0.1:8092/api/status` 返回 `{"running": false, "jobId": null}`。
  - 首页包含“自动误差分析”区域。
  - 静态脚本包含 `analysisMetrics` 渲染逻辑。

注意：

- 本轮只修改 8092 和第六次工作日志。
- 本轮没有修改 8090、8091、8093 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 自动误差分析迁移与当前工作版本纠偏（2026-07-13 13:40 +0800）

用户明确指出：当前工作应该在 `8093` 完成，因为 `8093` 是最新实验版。

当前版本结论：

- 后续默认主要工作版本：`frontend_kinematics_work/kinematics_web_8093`
- 当前访问地址：`http://127.0.0.1:8093/`
- `8092` 不再作为当前默认修改目标，除非用户明确要求回看或合并。

本轮已把自动误差分析第一版迁移到 8093，并保留 8093 已有能力：

1. 保留 8093 原有：
   - 加速度模块。
   - 默认结果图筛选：J4、总速度、总加速度。
   - `显示全部图` 开关。
   - 15 组 `方案1-5 / Level1-3` 预设入口。
2. 新增 8093 后端自动误差分析：
   - 理论曲线未解锁时不返回误差指标。
   - 理论计算验证通过后，状态接口返回 `analysisMetrics`。
   - 当前分析 J1-J6 关节中心速度大小误差。
   - 生成 `理论 vs 虚拟仿真` 指标。
   - 如果存在 `actual_joint_centers_and_velocities.csv`，额外生成 `理论 vs 实际` 指标。
   - 解锁后在当前实验输出目录写入 `teaching_analysis_metrics.json`。
3. 新增 8093 前端“自动误差分析”区域：
   - 显示最大速度误差摘要。
   - 显示 RMS 误差、最大误差、最大误差时刻、理论峰值和实验/仿真峰值表格。

修改范围：

- `frontend_kinematics_work/kinematics_web_8093/app.py`
- `frontend_kinematics_work/kinematics_web_8093/templates/index.html`
- `frontend_kinematics_work/kinematics_web_8093/static/app.js`
- `frontend_kinematics_work/kinematics_web_8093/static/styles.css`
- `frontend_kinematics_work/kinematics_web_8093/change_log.md`

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用 8093 历史 CSV 复制到 `/tmp/fr5_8093_metrics_selftest_sim_only_8093` 做函数级自测：
  - 生成 1 组 `理论 vs 虚拟仿真` 指标。
  - 生成 `teaching_analysis_metrics.json`。
- 使用 8093 历史 CSV 复制到 `/tmp/fr5_8093_metrics_selftest_with_actual_8093` 做函数级自测：
  - 生成 2 组指标：`理论 vs 虚拟仿真`、`理论 vs 实际`。
  - 确认 `hasActual=true`。

注意：

- 本轮没有修改 8090、8091 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 补齐预设方案和难度等级（2026-07-13 14:20 +0800）

用户说明预设规则：

- Level1 是单关节运动。
- Level2 是两个单关节运动组合，先后进行，不能重叠。
- Level3 是双关节组合，一般只动 J2 和 J3，不要动其他关节。
- 计算点最好落在 60、30 等便于手算的位置。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093/static/app.js`：

1. 补齐 `方案1-5 / Level1-3` 共 15 组预设的角速度、开始时间、结束时间。
2. 所有预设保留初始角度 `[0, -90, 90, 0, 0, 0]`。
3. Level1 均为单关节运动。
4. Level2 均为 J2/J3 先后运动，时间窗不重叠。
5. Level3 均为 J2/J3 同时组合运动，不带动其他关节。
6. 预设角速度使用 15 deg/s 和 30 deg/s 对应的 rad/s，使目标角度落在 30、60、90 等易算位置。
7. `应用` 按钮现在会同步填入初始角度、角速度、开始时间、结束时间，并刷新隐藏的自动总时长。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 当前完整交接汇总（2026-07-15 17:02 +0800）

用户要求“把所有东西写入日志”。本条记录用于集中说明当前 8093 的最终状态，避免只依赖前面分散的增量记录。

当前工作版本：

1. 目录：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093`
2. 地址：`http://127.0.0.1:8093/`
3. 页面脚本版本：`/static/app.js?v=20260713-2012`
4. 后续默认继续在 8093 工作；除非用户明确要求，不改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。

当前功能状态：

1. 自动误差分析已删除：
   - 前端不再显示“自动误差分析”区域。
   - `/api/kinematics/status` 不再返回 `analysisMetrics`。
   - 后端不再生成 `teaching_analysis_metrics.json`。
2. 结果图显示逻辑：
   - 默认显示 J4 相关图。
   - 默认用 J4 关节中心总速度单图替换整张关节中心总速度图。
   - 默认用 J4 关节中心加速度单图替换整张关节中心加速度图。
   - 勾选“显示全部图”后，隐藏 `defaultOnly` 的 J4 替换图，恢复完整图集，包括整张总速度和整张总加速度图。
3. 预设参数：
   - 保留 `方案1-5 / Level1-3` 共 15 组。
   - Level1 是单关节运动。
   - Level2 是 J2/J3 两个单关节运动组合，先后进行且不重叠。
   - Level3 是 J2/J3 双关节组合，不主动带动其他关节。
   - 目标角度保持 30、60、90 等便于计算的点。
   - Level1/Level3 有效运动窗口为 `0-10 s`。
   - Level2 两段运动窗口为 `0-10 s` 和 `11-21 s`。
4. 输入单位：
   - 页面输入角速度为 `deg/s`。
   - 前端提交前自动换算为后端需要的 `rad/s`。
   - 校验范围对应后端 `±1 rad/s`，约为 `±57.29578 deg/s`。
5. 时间参数：
   - 总时长输入隐藏。
   - 总时长自动按最大结束时间加 1 秒计算。
   - 启动平滑时间隐藏并使用当前代码默认值。

加速度最终状态：

1. 加速度图继续保留。
2. 学生观察阶段加速度图只显示虚拟仿真加速度。
3. 解锁后的 J4 加速度图只显示理论/虚拟仿真。
4. 显示全部图中的整张关节加速度对比只显示理论/虚拟仿真。
5. 实际关节中心加速度已移除，因为它由实际速度差分得到，用户判断结果不够正确。
6. 以下实际曲线仍保留：
   - 实际关节角。
   - 实际关节角速度。
   - 实际位置分量。
   - 实际速度分量。
   - 实际关节中心总速度。
7. 当前绘图缓存版本：
   - `SIMULATION_COMPARISON_VERSION = "2026-06-04_chrono_cad_face_model_v7_no_actual_acceleration"`
   - `STUDENT_OBSERVATION_VERSION = "2026-06-04_chrono_cad_face_model_v7_no_actual_acceleration_student_observation_v6"`
8. 结果图片 URL 保留 `?v=mtime-size`，用于避免浏览器继续显示旧 PNG 缓存。

开始/停止按钮当前状态：

1. `开始实验` 在参数校验通过后立即禁用。
2. 以下状态都会保持 `开始实验` 禁用：
   - 启动请求发送中。
   - 虚拟仿真运行中。
   - 实际实验运行中。
   - 同步任务 MoveJ、等待 ready、启动仿真等阶段运行中。
   - 停止流程确认中。
3. 点击 `停止实验` 后，前端先停止虚拟仿真，再停止实际实验或同步任务。
4. 停止后会刷新两边状态，确认后才释放 `开始实验`。
5. 实验自然结束时，状态轮询确认虚拟仿真和实际实验均空闲后自动释放 `开始实验`。

本轮验证：

1. `node --check static/app.js` 通过。
2. `python3 -m py_compile app.py` 通过。
3. `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
4. 宿主网络访问 `http://127.0.0.1:8093/api/status` 返回 200。
5. 宿主网络访问 `http://127.0.0.1:8093/api/kinematics/status` 返回 200。

安全和范围说明：

1. 本条只补日志汇总，没有再改业务代码逻辑。
2. 真实机械臂确认、MoveJ、ServoJ 和同步 ready 链路保持原样。
3. 不应在未得到用户明确要求时回退或修改 8090、8091、8092。

## 8093 开始实验按钮启动后锁定（2026-07-13 20:15 +0800）

用户要求“开始实验”点击后，只有点击“停止实验”并确认实验停止后，或者实验自然结束后，才能再次点击。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093/static/app.js` 和脚本版本号：

1. 增加启动/停止锁状态：
   - `startPending`
   - `startRequestInFlight`
   - `stopPending`
   - `syncRunning`
2. `开始实验` 在参数校验通过后立即禁用，避免重复提交启动请求。
3. 以下状态都会保持 `开始实验` 禁用：
   - 启动请求正在发送。
   - 虚拟仿真运行中。
   - 实际实验运行中。
   - 同步任务 MoveJ / 等待 ready / 启动仿真阶段运行中。
   - 停止流程正在确认。
4. `停止实验` 点击后会先停虚拟仿真，再停实际实验或同步任务，并在两边状态刷新后才释放开始按钮。
5. 实验自然结束时，状态轮询会确认虚拟仿真和实际实验均空闲后自动释放开始按钮。
6. `templates/index.html` 中脚本版本号更新为 `/static/app.js?v=20260713-2012`，避免旧 JS 缓存影响按钮行为。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- 已检查后端 `/api/kinematics/stop`：同步任务运行时会调用 `stop_synchronized_job()`，未运行同步任务时调用 `stop_kinematics_job()`。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 移除实际关节中心加速度（2026-07-13 19:19 +0800）

用户判断实际关节中心加速度由速度二次处理得到，结果不够正确，要求不再需要。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093/app.py`：

1. 学生观察阶段加速度图只显示虚拟仿真加速度：
   - `student_observation/J4_joint_center_acceleration_observation.png`
   - `student_observation/joint_center_acceleration_observation.png`
2. 解锁后的 J4 加速度图只显示理论/虚拟仿真。
3. 显示全部图中的整张关节加速度对比只显示理论/虚拟仿真。
4. 不再从实际 CSV 派生或绘制实际关节中心加速度 raw/smooth 曲线。
5. 保留其他实际数据曲线：
   - 实际关节角。
   - 实际关节角速度。
   - 实际位置分量。
   - 实际速度分量。
   - 实际关节中心总速度。
6. 将 `SIMULATION_COMPARISON_VERSION` 提升到 `v7_no_actual_acceleration`，`STUDENT_OBSERVATION_VERSION` 提升到 `student_observation_v6`，让旧加速度图缓存失效。
7. 保留 artifact URL `?v=mtime-size` 缓存刷新机制。
8. 重启 8093。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `/api/status` 返回 200。
- `/api/kinematics/status` 返回的加速度观察图标签为“虚拟仿真关节中心加速度”，不再包含“实际”。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 实际加速度未显示排查与缓存修复（2026-07-13 18:58 +0800）

用户反馈实际加速度没有出现。

排查结果：

1. 当前最新 full 实验目录为：
   - `frontend_kinematics_work/kinematics_web_8093/kinematics_results/fr5_web_input_34eaf7e8_20260713_184916`
2. 该目录存在实际 CSV：
   - `actual_joint_centers_and_velocities.csv`
3. `student_observation/J4_joint_center_acceleration_observation.png` 实际已经包含：
   - `virtual simulation`
   - `actual raw`
   - `actual smooth`
4. 直接检查 PNG 像素，确认有 actual raw/smooth 的红色系曲线。
5. 页面没看到的主要原因判断为浏览器仍显示旧 PNG 缓存；之前 artifact URL 没有文件版本参数。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093/app.py`：

1. `kinematics_file_url()` 增加 `?v=<mtime-size>` 查询参数。
   - 图片文件重新生成后 URL 会变化。
   - 浏览器不会继续显示旧图缓存。
2. 解锁后的 J4 加速度对比图也接入实际加速度：
   - 有实际 CSV 时显示理论、虚拟仿真、实际 raw、实际 smooth。
   - 没有实际 CSV 时仍显示理论、虚拟仿真。
3. 整张关节加速度对比图也接入实际 raw/smooth。
4. 加速度 artifact 标签按有无实际数据区分：
   - 有实际数据：显示“理论/虚拟仿真/实际...”。
   - 无实际数据：显示“理论/虚拟仿真...”。
5. 重启 8093。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `/api/status` 返回 200。
- `/api/kinematics/status` 返回的 J4 加速度观察图 URL 已带 `?v=...`。
- `/api/kinematics/status` 返回的 J4 加速度观察图标签为“观察图：J4 虚拟仿真/实际关节中心加速度”。
- 当前 PNG 像素检查显示 actual smooth、actual raw、virtual simulation 三类曲线均存在。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 实际加速度加回（2026-07-13 18:46 +0800）

用户要求现在把实际加速度加回去。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093/app.py`：

1. 学生观察阶段的加速度图恢复显示实际加速度：
   - `student_observation/joint_center_acceleration_observation.png`
   - `student_observation/J4_joint_center_acceleration_observation.png`
2. 有实际 CSV 时，加速度图显示三类曲线：
   - `virtual simulation`
   - `actual raw`
   - `actual smooth`
3. 没有实际 CSV 时，仍只显示虚拟仿真加速度。
4. 加速度图标签恢复为“虚拟仿真/实际关节中心加速度”。
5. `STUDENT_OBSERVATION_VERSION` 提升到 `student_observation_v5`，让旧观察图缓存失效并重新生成。
6. 重启 8093。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `/api/status` 返回 200。
- `/api/kinematics/status` 返回 200。第一次短超时是观察图版本提升后重新生成图片导致，随后正常返回。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 加速度图不显示实际加速度（2026-07-13 18:35 +0800）

用户要求实际加速度不需要显示在对比图中。

排查结果：

1. 理论/虚拟仿真加速度对比图本身只包含理论和虚拟仿真，没有实际曲线。
2. 会显示实际加速度的是学生观察阶段的加速度图：
   - `student_observation/joint_center_acceleration_observation.png`
   - `student_observation/J4_joint_center_acceleration_observation.png`

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093/app.py`：

1. 加速度观察图改为只画虚拟仿真加速度。
2. 不再从实际 CSV 派生或绘制实际加速度 raw/smooth 曲线。
3. 加速度图标签改为“虚拟仿真关节中心加速度”，不再显示“虚拟仿真/实际加速度”。
4. metadata 增加说明：加速度图只显示虚拟仿真曲线，不显示实际加速度。
5. `STUDENT_OBSERVATION_VERSION` 从 `student_observation_v3` 提升到 `student_observation_v4`，让旧观察图缓存失效并重新生成。
6. 重启 8093。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `/api/status` 返回 200。
- `/api/kinematics/status` 返回 200。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 开始按钮真实前端异常修复（2026-07-13 18:26 +0800）

用户反馈“为什么现在依旧不能用开始实验按钮”。

排查结果：

1. 首页已返回新版按钮，`app.js` 也已是新版。
2. 服务日志仍未出现新的 `POST /api/start`，说明点击后前端函数在发送请求前中断。
3. 找到真实原因：角速度单位改为 deg/s 后，`buildSimulationPayload()` 中包含 `speedDegS`，但 `buildKinematicsPayload()` 漏带 `speedDegS`。
4. 启动时会同时构建虚拟仿真 payload 和实际实验 payload；实际实验 payload 进入 `validateSharedMotionPayload()` 时访问 `payload.speedDegS.forEach(...)`，因为 `speedDegS` 不存在而触发前端异常。
5. 异常发生在 `fetch('/api/start')` 前，所以日志里一直没有 `POST /api/start`。

修复内容：

1. `static/app.js`：
   - 在 `buildKinematicsPayload()` 中增加 `speedDegS: shared.speedDegS`。
   - 给 `handleExperimentStart()` 增加 `try/catch`，以后启动阶段的前端异常会显示到页面日志，不再静默失败。
2. `templates/index.html`：
   - 将脚本版本号更新为 `v=20260713-1826`，确保浏览器拉取修复后的 JS。
3. 重新启动 8093。
4. 从宿主网络确认首页已返回 `v=20260713-1826`，当前 `app.js` 包含 `speedDegS` 修复。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `/api/status` 返回 200。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 开始按钮不发启动请求的修复（2026-07-13 18:16 +0800）

用户反馈重启服务后仍有问题。

排查结果：

1. `8093` 服务在线，`/api/status` 可访问。
2. 日志中只有轮询请求和停止请求，没有新的 `POST /api/start`，说明点击页面后没有真正发出启动请求。
3. 直接向 `/api/start` 发送最小 payload 成功，确认后端虚拟仿真启动链路正常。
4. 问题收敛为前端“开始实验”按钮/表单提交链路。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093`：

1. `static/app.js`：
   - 将原来的表单 submit 启动逻辑抽成 `handleExperimentStart()`。
   - 表单 submit 和“开始实验”按钮 click 都调用同一启动逻辑。
2. `templates/index.html`：
   - “开始实验”按钮从 `type="submit" form="experimentForm"` 改为 `type="button"`，不再依赖外部 form 提交。
   - `/static/app.js` 增加版本号 `v=20260713-1805`，避免浏览器继续使用旧脚本缓存。
3. 重新启动 8093。
4. 从宿主网络确认首页已返回新版按钮和新版脚本路径。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- `/api/start` 最小 payload 直接启动成功。
- `/api/status` 返回 200。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 不能启动排查与恢复（2026-07-13 17:57 +0800）

用户反馈不能启动。

排查结果：

1. 从当前沙箱内访问 `127.0.0.1:8093` 失败，表现为无法连接服务。
2. 执行 `./start_kinematics_web.sh` 重新启动 8093。
3. 启动脚本显示已停止旧 web server 进程，并重新运行在 `http://127.0.0.1:8093/`。
4. 从宿主网络侧确认：
   - `/api/status` 返回 200。
   - `/api/kinematics/status` 返回 200。
5. 因输入单位已改为 deg/s，顺手修正 `static/app.js` 中速度输入框的 HTML 范围：
   - 旧范围：`min=-1 max=1`，对应 rad/s。
   - 新范围：约 `±57.29578 deg/s`，对应后端仍使用的 `±1 rad/s` 限制。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 输入角速度单位改为 deg/s（2026-07-13 17:45 +0800）

用户要求输入的角速度也使用 deg/s 作为单位。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093`：

1. `templates/index.html` 中输入表格表头由 `角速度 rad/s` 改为 `角速度 deg/s`。
2. 使用说明、稳定范围提示、示例速度值同步改为 deg/s。
3. `static/app.js` 中预设速度改为按 `目标角度 / 10 s` 填入 deg/s：
   - 30 度目标对应 3 deg/s。
   - 60 度目标对应 6 deg/s。
   - 90 度目标对应 9 deg/s。
4. 前端构建实验 payload 时会将 deg/s 自动换算为后端原本需要的 rad/s。
5. 前端速度范围校验改为 deg/s，对应后端 `±1 rad/s` 的限制，即约 `±57.29578 deg/s`。
6. 保留理论计算表中的 `omega rad/s`，因为该处是理论公式计算参数，不是用户输入单位。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。

## 8093 预设运动时间调整到 10 秒以上（2026-07-13 15:45 +0800）

用户要求运动时间尽量在 10 秒以上。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093/static/app.js`：

1. Level1 和 Level3 的有效运动窗口统一改为 `0-10 s`。
2. Level2 的两段单关节运动统一改为 `0-10 s` 和 `11-21 s`，中间留 1 秒间隔，保证先后进行且不重叠。
3. 角速度改为根据目标角度和 10 秒运动时长自动换算，保留 30、60、90 等便于手算的目标角度。
4. 预设仍然只使用 J2/J3，不带动其他关节。

验证：

- `node --check static/app.js` 通过。
- `python3 -m py_compile app.py` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。

注意：

- 本轮没有修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。
- `8092` 中已做过的自动误差分析改动暂不回退；若后续要保持版本分支干净，可再按用户要求处理。

## 8093 删除自动误差分析（2026-07-13 13:55 +0800）

用户要求先删掉自动误差分析。

本轮只修改当前最新实验版 `frontend_kinematics_work/kinematics_web_8093`：

1. 删除前端“自动误差分析”区域。
2. 删除前端 `analysisMetrics` 渲染逻辑。
3. 删除后端自动误差分析函数。
4. 删除 `/api/kinematics/status` 中的 `analysisMetrics` 返回字段。
5. 删除后端 `teaching_analysis_metrics.json` 生成逻辑。

保留能力：

- 理论计算验证。
- 理论曲线解锁。
- 结果对比图。
- 加速度模块。
- 默认显示 `J4 + 总速度 + 总加速度`。
- `显示全部图` 开关。
- 15 组 `方案1-5 / Level1-3` 预设入口。

注意：

- 本轮没有修改 8090、8091 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。
- `8092` 中此前保留的自动误差分析代码本轮未处理；当前默认工作版本仍为 8093。

## 8093 默认结果图替换为 J4 总速度和 J4 加速度单图（2026-07-13 14:10 +0800）

用户要求：

- 默认显示时，用 `J4 关节中心总速度` 单图替换原来的整张 `仿真关节中心总速度` 图。
- 默认显示时，用 `J4 关节中心加速度` 单图替换原来的整张 `仿真关节中心加速度` 图。
- 勾选 `显示全部图` 时，换回原来的整张 `仿真关节中心总速度` 和 `仿真关节中心加速度` 图。

本轮只修改 8093：

1. 未解锁理论曲线时新增：
   - `student_observation/J4_joint_center_speed_observation.png`
   - `student_observation/J4_joint_center_acceleration_observation.png`
2. 解锁理论曲线后新增：
   - `simulation_comparison/J4_joint_center_speed_compare.png`
   - `J4_theoretical_virtual_joint_acceleration_compare.png`
3. 后端 artifact 返回中给这几张默认替换图增加 `defaultOnly=true`。
4. 前端默认筛选改为只显示 J4 相关图。
5. 前端勾选 `显示全部图` 时会过滤掉 `defaultOnly` 替换图，显示原来的完整图集，包括整张总速度和总加速度图。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
- 使用 8093 最近历史输出做函数级自测：
  - 未解锁状态 artifact 中有 J4 总速度/加速度单图，且 `defaultOnly=true`。
  - 未解锁状态原始总速度/总加速度图仍存在，且 `defaultOnly=false`。
  - 解锁状态 artifact 中有 J4 总速度/加速度对比单图，且 `defaultOnly=true`。
  - 解锁状态原始总速度/总加速度图仍存在，且 `defaultOnly=false`。

注意：

- 本轮没有修改 8090、8091 或 `/home/fengyeshan/fr5_project`。
- 本轮没有改动真实机械臂确认、MoveJ、ServoJ 或同步 ready 链路。
