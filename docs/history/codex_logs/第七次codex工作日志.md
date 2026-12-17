# 第七次 Codex 工作日志

记录时间：2026-07-15

## 本次接续说明

用户要求进入 `my_python_project`，先读取日志，确认现在在做什么，然后创建第七次工作日志；本轮不进行其他工作，等待后续指令。

本次已读取和核对：

- `README.md`
- `机械臂控制规划日志.md`
- `第六次codex工作日志.md`

## 当前工作状态确认

根据第六次日志中的最新集中交接记录，当前默认主要工作版本为：

- 目录：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093`
- 地址：`http://127.0.0.1:8093/`
- 页面脚本版本：`/static/app.js?v=20260713-2012`

当前版本结论：

- `8093` 是当前最新实验版，后续默认继续在 `8093` 工作。
- 除非用户明确要求，不修改 `8090`、`8091`、`8092` 或 `/home/fengyeshan/fr5_project`。
- `/home/fengyeshan/fr5_project` 仍作为只读参考工程。
- 当前重点方向是学生输入参数、运行实验、理论计算核对、结果对比图展示。

## 当前 8093 功能摘要

- 自动误差分析已删除，前端不再显示该区域，后端不再返回 `analysisMetrics` 或生成 `teaching_analysis_metrics.json`。
- 结果图默认显示 J4 相关图；勾选“显示全部图”后恢复完整图集。
- 预设参数保留 `方案1-5 / Level1-3` 共 15 组。
- 页面角速度输入单位为 `deg/s`，前端提交前换算为后端需要的 `rad/s`。
- 总时长输入隐藏，自动按最大结束时间加 1 秒计算。
- 启动平滑时间隐藏，使用当前代码默认值。
- 加速度图保留，但实际关节中心加速度已移除；实际关节角、实际关节角速度、实际位置分量、实际速度分量和实际关节中心总速度仍保留。
- `开始实验` 会在启动后锁定，停止或自然结束并确认空闲后释放。

## 安全和范围边界

- 未得到用户明确要求前，不运行真实机械臂相关流程。
- 涉及真实机械臂时，必须保留并再次确认安全提示、机械臂连接状态和用户同意。
- 不回退、不合并、不清理其他版本，除非用户明确要求。
- 本轮没有修改业务代码、没有启动服务、没有运行实验、没有执行测试。

## 当前等待事项

已完成第七次工作日志创建。下一步等待用户明确指令后再继续。

## 2026-07-15 18:29 第三步记录

本轮继续在：

- `/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093`

完成第三步：理论计算验证按 `位置 / 速度 / 加速度` 拆成三个独立分类。

已修改：

- `app.py`
- `static/app.js`
- `templates/index.html`
- `change_log.md`

主要变化：

- 后端新增 `theoryUnlocks`、`theoryChecks`、`theoryChallenges` 三类状态。
- 保留旧 `theoryUnlocked`、`theoryCheck`、`theoryChallenge` 字段兼容速度题。
- 位置题当前选择 J4 变化最大的坐标分量；本次历史结果为 `J4 位置 z 分量`。
- 速度题继续使用 J4 关节中心速度大小。
- 加速度题使用理论速度曲线有限差分得到 J4 加速度大小。
- 三类题目均显示触发关节角度，让学生按某一特定角度输入对应理论数值。
- 结果图现在按分类独立解锁：通过某一类验证，只解锁该类完整对比图。
- 前端理论验证面板跟随右侧 `位置 / 速度 / 加速度` 按钮切换。
- 速度题保留详细 `omega x r` 表；位置/加速度题改成简化表。
- 页面脚本版本更新为 `/static/app.js?v=20260715-theory3b`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 三类题目生成检查通过。
- 三类验证独立解锁检查通过。
- 已用提升权限启动 8093 服务，`http://127.0.0.1:8093/` 和 `/api/kinematics/status` 主机侧返回 200。

注意：

- 本轮没有启动实验、没有运行真实机械臂。
- 启动 8093 时 noVNC/Viewer 服务已恢复；首次沙箱内启动失败是网络/绑定权限限制，提升权限启动成功。
- 下一步建议进入第四步：把学生输入点标到对应图片上。

## 2026-07-15 18:41 第三步补充修改

用户反馈：理论验证不需要给那么多参数，只需要一个输入行；位置需要 X/Y/Z 都输入。

已继续修改：

- 理论验证面板只保留：
  - 题目说明。
  - 一个输入行。
  - 验证结果。
- 删除界面中的系统时间输入、系统指定关节下拉、公式大块和参数表。
- 速度/加速度仍为单值输入。
- 位置改为同一行输入 `X / Y / Z` 三个坐标分量。
- 后端位置验证改为校验 `studentPositionMm: {x, y, z}`。
- X/Y/Z 三个分量分别按位置容差判定，全部通过才解锁位置图。
- 页面脚本版本更新为 `/static/app.js?v=20260715-theory3c`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 使用历史结果 `fr5_web_input_2aa538c1_20260715_161827` 验证三类题目生成和独立解锁通过。

注意：

- 当前最新历史结果 `fr5_web_input_956c9da1_20260715_183030` 近似静止，速度题无非零候选；这属于数据状态，不是本次改动造成的问题。

## 2026-07-15 18:50 第三步布局补充

用户要求：理论计算验证放到结果对比图里去。

已修改：

- 理论验证块从结果图片列表下方移动到 `结果对比图` 区域内部顶部。
- 现在顺序为：
  - 结果分类按钮。
  - 结果提示文字。
  - 理论计算验证输入条。
  - 结果图片网格。
- 理论验证不再是折叠 `details`，改为常驻紧凑条。
- 页面脚本版本更新为 `/static/app.js?v=20260715-theory3d`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 主机侧 `http://127.0.0.1:8093/` 返回新版 `result-theory-check` 和 `theory3d`。

## 2026-07-15 19:04 第三步交互补充

用户要求：计算成功后直接隐藏当前模块，例如位置里的相关信息，并且不能点按钮打开。

已修改：

- 当前分类理论验证通过后，结果对比图里的理论计算验证条直接隐藏。
- 切回已经通过的分类时仍保持隐藏。
- 页面不提供重新展开按钮。
- 未通过的其它分类切换过去时仍显示验证输入。
- 页面脚本版本更新为 `/static/app.js?v=20260715-theory3f`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 主机侧 `http://127.0.0.1:8093/` 返回新版 `theoryCheckPanel` 和 `theory3f`。

## 2026-07-15 19:55 第三步速度题补充

用户反馈：速度为什么不生成题目；能不能速度为 0 也能填。

已检查：

- 原速度题生成规则要求 J4 速度候选点达到 `max(20 mm/s, 峰值速度 20%)`。
- 当前最新结果 `fr5_web_input_956c9da1_20260715_183030` 是静止轨迹，J4 理论峰值速度为 `0.0 mm/s`，所以原逻辑不生成速度题。

已修改：

- 如果没有达到常规阈值的速度候选点，就选择 J4 峰值速度点出题。
- 如果整条轨迹速度全为 0，也生成速度题，标准答案为 `0 mm/s`。
- 学生填 `0` 可以通过速度验证。
- 速度题说明会提示当前轨迹速度全程为 0。
- 理论题 schema 版本更新为 `allow_zero_velocity_v3`。
- 页面脚本版本更新为 `/static/app.js?v=20260715-theory3g`。
- 已重启 8093 服务。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 当前静止轨迹下状态接口已返回速度题，说明为“当前轨迹 J4 理论速度全程为 0，本题允许输入 0 mm/s。”。

## 2026-07-15 关节中心标定草案

用户确认目标定义：关节旋转轴和连杆结构中心线交点。

已做：

- 核对当前 CSV 仍由 `calculate_fr5_joint_centers_chrono_cad.py` 的 `cad_face_probe` 点集生成。
- 核对 `fr5_project/src/fr5_model_common/fr5_model_common.cpp` 中的 `official_dh_kinematic` 候选点。
- 核对 official DH 审计文件 `model_vs_official_dh_registration_audit_after_fix.txt`，该候选点集在多姿态下与 official DH 几何一致。
- 新增未接入草案文件：`joint_center_calibration_draft_20260715.md`。

未做：

- 未修改网页。
- 未修改 CSV 生成逻辑。
- 未把候选点接入理论计算或实际重建。

等待用户确认后再进入下一步。

补充确认：

- 用户已确认 J1 候选关节中心正确。
- 用户指定 J2 应为网页/CSV 坐标 `(0, -138, 152)` mm。
- 已将 J2 草案点更新为对应 Chrono 坐标 `(155.017112, 722.390424, 39.200295)` mm。
- 用户指定 J3 应为网页/CSV 坐标 `(-425, -138, 152)` mm。
- 已将 J3 草案点更新为对应 Chrono 坐标 `(155.017112, 722.390424, 464.200295)` mm。
- 用户指定 J4 应为网页/CSV 坐标 `(-820, 0, 152)` mm。
- 已将 J4 草案点更新为对应 Chrono 坐标 `(17.017112, 722.390424, 859.200295)` mm。
- 用户指定 J5 应为网页/CSV 坐标 `(-820, -102, 152)` mm。
- 已将 J5 草案点更新为对应 Chrono 坐标 `(119.017112, 722.390424, 859.200295)` mm。
- 用户指定 J6 应为网页/CSV 坐标 `(-820, -102, 50)` mm。
- 已将 J6 草案点更新为对应 Chrono 坐标 `(119.017112, 620.390424, 859.200295)` mm。
- J1-J6 零位关节中心草案已全部确认。
- 尚未修改网页、CSV 生成逻辑、理论计算或实际重建。

旋转轴审核：

- 按暂定轴 `J1 +Z, J2 -Y, J3 -Y, J4 -Y, J5 -Z, J6 -Y` 生成审核图。
- 输出文件：`joint_center_axis_audit_20260715.png`。
- 审核图只用于确认，尚未接入任何计算流程。

数据归档：

- 已将用户确认的 J1-J6 零位关节中心、暂定旋转轴、Chrono 坐标反算结果保存为机器可读文件：
  - `joint_center_calibration_confirmed_20260715.json`
- 当前仍未修改网页、CSV 生成逻辑、理论计算或实际重建。
- 标定数据已归档，后续上下文切回网页功能开发。

## 2026-07-16 理论验证输入点标注到原图

用户要求回到之前网页工作并继续执行“把学生输入的点标到图片中”。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `app.py`
  - `/api/theory/check` 每次验证后都会尝试重绘当前分类的原结果图，并把学生输入点直接标在图内。
  - 验证未通过：重绘原学生观察图，不显示理论曲线。
  - 验证通过：重绘原完整对比图，显示理论曲线和虚拟仿真曲线。
  - 位置、速度在存在实际实验 CSV 时保留实际曲线；加速度不接入实际曲线。
  - 返回的 `markedArtifact` 指向原观察图或原对比图路径，不再新增独立标注图。
  - 结果图列表继续使用原白名单路径，不注入 `theory_check_annotations` 等额外目录。
- `static/app.js`
  - 理论验证返回后强制恢复结果图显示，并刷新状态，让被重绘的原图立即刷新。
- `templates/index.html`
  - 页面脚本版本更新为 `/static/app.js?v=20260716-markinline1`。
- `change_log.md`
  - 追加本次 8093 变更记录。

未做：

- 未接入刚确认的关节中心标定数据。
- 未修改 CSV 生成逻辑。
- 未修改理论计算模型或实际重建。
- 未运行真实机械臂实验。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 使用当前历史结果 `fr5_web_input_64c42887_20260716_170921` 本地调用三类验证，返回路径均为原观察图或原对比图。
- 已视觉检查失败位置观察图：只显示虚拟仿真和学生输入点，没有理论曲线。
- 已视觉检查成功位置、速度、加速度对比图：位置/速度显示理论和虚拟仿真；加速度显示理论和虚拟仿真且无实际曲线。
- 使用带实际实验 CSV 的历史结果 `fr5_web_input_956c9da1_20260715_183030` 本地调用三类验证，确认成功位置/速度图包含实际曲线，成功加速度图不包含实际曲线。
- 结果列表检查确认没有 `theory_check_annotations` 项。

## 2026-07-16 17:44 速度图末端竖线显示改进

用户反馈理论速度最后一段垂直向下，希望改善显示。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `app.py`
  - 新增速度曲线绘图断点辅助函数。
  - 当理论/虚拟仿真速度曲线在一个采样间隔内从明显非零速度直接跳到 0 时，只在绘图数组中插入断点。
  - 覆盖 J4 速度对比图、总关节中心速度图、理论验证重绘的 J4 速度图，以及学生观察阶段速度图。

未做：

- 未修改 CSV。
- 未修改理论计算。
- 未修改理论验证题目答案。
- 未运行真实机械臂实验。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 使用当前历史结果 `fr5_web_input_64c42887_20260716_170921` 重绘 `simulation_comparison/J4_joint_center_speed_compare.png`。
- 已视觉检查：速度曲线末端不再显示垂直下落线，而是在 0 速度段重新开始。

## 2026-07-16 17:57 理论加速度边界伪峰修正

用户指出主要问题不是速度图竖线，而是加速度理论值在停止边界异常偏大，和虚拟仿真不符合。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `app.py`
  - 在理论加速度序列计算后增加启动/停止边界伪峰过滤。
  - 当理论速度矢量在一个采样间隔内从明显非零直接跳到 0，或从 0 直接跳到明显非零时，把相邻两个理论加速度采样点按边界伪峰处理为 0。
  - 加速度对比图、J4 加速度单图、理论验证重绘图、加速度题目生成共同使用修正后的理论加速度序列。
  - 题目 schema 更新为 `accel_boundary_filter_v4`，避免继续使用旧缓存题目。
  - 加速度题说明改为会避开启动/停止边界伪峰。

未做：

- 未修改 CSV。
- 未修改轨迹生成。
- 未运行真实机械臂实验。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 当前历史结果 `fr5_web_input_64c42887_20260716_170921` 中，J4 理论加速度在 `t=10.000/10.008 s` 已从约 `1898.751 mm/s^2` 修正为 `0`。
- 新加速度题选到正常运动段 `t=4.04 s`，理论值约 `1.591 mm/s^2`。
- 已重绘并视觉检查 `J4_theoretical_virtual_joint_acceleration_compare.png`，末端不再出现理论加速度尖峰。

## 2026-07-16 18:48 速度图停止边界连线恢复

用户要求“速度那根线加回去”。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `app.py`
  - 撤回 17:44 的速度图绘图断点处理。
  - 删除速度图专用 `series_with_drop_breaks` 辅助函数。
  - J4 速度对比图、总关节中心速度图、理论验证重绘速度图、学生观察速度图恢复直接连线。

保留：

- 17:57 的理论加速度边界伪峰修正保留。
- J4 理论加速度在 `t=10.000/10.008 s` 仍为 `0`。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 已重绘并视觉检查 `simulation_comparison/J4_joint_center_speed_compare.png`，速度末端下降线已恢复。

## 2026-07-17 16:54 实际实验启动按钮锁定修复

用户反馈实际机械臂运行和远程连接卡顿时，MoveJ 到开始点之前 `开始实验` 按钮可能再次可点击。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `static/app.js`
  - 页面初始加载时默认禁用 `开始实验`，直到 `/api/status` 和 `/api/kinematics/status` 都至少返回一次。
  - `/api/sync/start` 成功返回后立即设置 `syncRunning = true`，不再等待下一轮状态轮询。
  - 同步任务已发起但后续状态刷新失败时，保留同步锁，避免远程卡顿造成按钮误解锁。
  - `handleExperimentStart` 增加状态未就绪拦截。
- `app.py`
  - `/api/sync/start` 返回 `running` 和 `syncPhase`，方便前端立即识别同步任务状态。
- `templates/index.html`
  - 页面脚本版本更新为 `/static/app.js?v=20260717-startlock1`。

未做：

- 未启动真实机械臂实验。
- 未修改同步执行顺序或实机运动脚本。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。

## 2026-07-17 17:33 MoveJ 阶段旧任务状态覆盖修复

用户反馈修复后仍不对：点击后在 MoveJ 到起点阶段仍有一段时间可以再次点击，且虚拟仿真画面不显示正在同步机械臂到起点。

进一步确认的根因：

- 页面上存在旧的已完成虚拟仿真/实际实验任务。
- 同步任务处于 `move_to_start` 时，`/api/status` 仍可能返回旧虚拟仿真帧。
- `/api/kinematics/status` 也可能因为旧 `CURRENT_KINEMATICS_JOB` 存在而返回旧实际实验状态，导致前端把 `syncRunning` 清掉。

已修改：

- `app.py`
  - `job_status()` 在同步任务处于 `queued / move_to_start / start_kinematics_waiting / start_chrono` 时优先返回同步状态，不返回旧仿真帧。
  - `kinematics_status()` 在同步任务仍运行时优先返回 `sync_status_payload()`，不被旧实际实验任务覆盖。
- `static/app.js`
  - `/api/status` 返回同步阶段时，继续保持同步锁。
  - `move_to_start` 阶段显示遮罩 `正在同步机械臂到起点`。
- `templates/index.html`
  - 页面脚本版本更新为 `/static/app.js?v=20260717-startlock2`。

未做：

- 未启动新的真实机械臂实验。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 本地模拟“旧完成任务存在 + 当前同步任务 move_to_start”状态，确认 `/api/status` 和 `/api/kinematics/status` 都返回同步任务状态，不再返回旧任务。

## 2026-07-20 16:24 MoveJ 阶段按钮锁定实机验证

用户反馈：已在实际机械臂流程中验证，当前 `startlock2` 可以使用。

确认状态：

- MoveJ 到起点阶段 `开始实验` 不再提前释放。
- 当前修复可作为已通过实机验证的版本继续使用。
- 本次只记录验证结果，未修改业务代码。

## 2026-07-21 15:04 理论题目特殊角优先选点

用户要求：理论题目选择的触发关节角度要更“特别”，便于学生计算。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `app.py`
  - 新增特殊角优先选点规则。
  - 特殊角网格使用 `15°` 整倍数，包含 `30° / 45° / 60° / 90°` 等常用计算角。
  - 位置、速度、加速度三类理论题目都共用该规则。
  - 选点仍保留原有约束：避开实验起止边界，速度题避开接近零速度点，加速度题避开启动/停止边界伪峰。
  - 当候选目标量合格时，优先选择触发关节角度最接近特殊角的采样点；如果目标量全为 0，则允许 `0°` 作为兜底。
  - 理论题 schema 更新为 `special_angle_priority_v5`，旧缓存题目会自动重新生成。

验证：

- `python3 -m py_compile app.py` 通过。
- 使用历史结果 `fr5_web_input_ab478518_20260717_175536` 函数级生成三类题目：
  - 位置题：`J2 = -75.009°`
  - 速度题：`J2 = -75.009°`
  - 加速度题：`J2 = -75.009°`
- 已重启 8093，服务地址仍为 `http://127.0.0.1:8093/`。

## 2026-07-21 16:42 已确认关节中心点正式接入 8093

用户要求开始切换中心点。

已修改：

- `/home/fengyeshan/my_python_project/calculate_fr5_joint_centers_chrono_cad.py`
  - `calculate_joint_centers()` 已切换到用户确认的关节中心点。
  - 当前零位网页/CSV 坐标：
    - `J1 = (0, 0, 152)` mm
    - `J2 = (0, -138, 152)` mm
    - `J3 = (-425, -138, 152)` mm
    - `J4 = (-820, 0, 152)` mm
    - `J5 = (-820, -102, 152)` mm
    - `J6 = (-820, -102, 50)` mm
  - 原旋转轴方向保留：`J1 +Z, J2 -Y, J3 -Y, J4 -Y, J5 -Z, J6 -Y`。
  - 保留旧 `cad_face_probe` 点为 legacy 函数，便于后续审计对比。
- 8093 `app.py`
  - 结果图版本更新为 `2026-07-21_confirmed_joint_centers_v8`。
  - 理论/实际 CSV 使用新中心点模型。
  - 虚拟仿真曲线不再直接使用 `kinematics.csv` 中旧关节点列，而是读取仿真关节角后按新中心点模型重算位置、速度和加速度。
  - 加速度图也改为基于重算后的仿真中心点速度差分得到。
  - 增加旧输出目录迁移检测：发现旧 `cad_face_probe` 结果或 CSV 点位不匹配时，会按同目录 `trajectory.txt` 和 `actual_joint_angles.csv` 重算理论/实际运动学 CSV，并重置理论验证缓存。
- `static/app.js`
  - 理论计算详情中的臂长参考从 `cad-face` 文案改为“当前中心点等效长度”。
  - 前端脚本版本更新为 `/static/app.js?v=20260721-centers1`。
- 更新 8093 README 和项目脚本说明，记录当前模型已经切换为已确认关节中心模型。

已迁移：

- 当前最新历史结果 `fr5_web_input_ab478518_20260717_175536` 已重算：
  - `theoretical_joint_centers.csv`
  - `actual_joint_centers_and_velocities.csv`
  - `actual_joint_angle_velocities.csv`
  - `actual_live_speed.json`
- 抽查确认理论/实际 CSV 中 J2 首行均为 `(0, -138, 152)` mm。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- `python3 -m py_compile calculate_fr5_joint_centers_chrono_cad.py run_kinematics_experiment_sync_ready.py run_joint_trajectory_with_actual_kinematics_chrono_cad.py compare_theoretical_actual_kinematics_chrono_cad.py` 通过。
- 零位函数输出为用户确认的六个中心点，轴向保持原确认方向。
- 使用 `/tmp/fr5_center_switch_validation_8093` 临时目录生成观察图、对比图、J4 加速度图和三类理论题，全部成功。
- 端到端 `theory-only` 命令输出到 `/tmp/fr5_center_switch_runner_output`，未连接机械臂，生成的新理论 CSV 抽查通过。
- 重启 8093 后，首页加载 `/static/app.js?v=20260721-centers1`。
- `/api/kinematics/status` 返回的理论题中，`J2` 中心点为 `{x: 0, y: -138, z: 152}`。

未做：

- 未运行真实机械臂实验。
- 未修改 `fr5_project` 或 8090/8091/8092 前端目录。

## 2026-07-21 18:43 8093 接入 Chrono 直接关节中心字段

用户问题：`fr5_project` 里已经修改输出后，8093 虚拟仿真图线仍然有噪点。

排查结论：

- 最新 `web_runs/5ef5e0c1bd854f33bb05dbb72e6e1909/kinematics.csv` 已包含 `joint_point_*`、`joint_velocity_*`、`joint_acceleration_*` 字段。
- 8093 原先仍在 `read_simulation_kinematics_csv()` 里读取关节角后调用已确认中心点模型重算位置、速度，并在加速度图中继续对速度做有限差分。
- 因此 `fr5_project` 的直接速度/加速度输出没有进入网页图像链路，噪点来自网页端二次差分和模型后处理。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `app.py`
  - 结果图版本更新为 `2026-07-21_direct_chrono_joint_fields_v9`，学生观察图版本更新为 `student_observation_v8`。
  - 新增 Chrono 直接字段解析：位置读取 `joint_point_*`，速度读取 `joint_velocity_*`，加速度读取 `joint_acceleration_*`。
  - 所有直接字段都会按现有 DH-to-Chrono 坐标变换转回网页/理论坐标系。
  - 字段缺失或解析失败时保留旧回退：位置/速度按已确认中心点模型重算，加速度按速度有限差分。
  - `simulation_acceleration_series()` 优先返回 Chrono 直接加速度，不再默认二次差分虚拟仿真速度。
  - 观察图和对比图 metadata 文案已更新，说明虚拟仿真位置/速度/加速度优先使用 Chrono 直接输出字段。
- `README.md`
  - 当前版本号和虚拟仿真曲线来源说明已更新。

验证：

- `python3 -m py_compile app.py` 通过。
- 使用最新虚拟仿真 CSV 验证：
  - 解析来源为 `chrono_direct_joint_point / chrono_direct_joint_velocity / chrono_direct_joint_acceleration`。
  - J2 首帧转换后为 `(0, -138, 152)` mm。
  - J4 最大速度为 `28.460 mm/s`，不再是旧网页差分值约 `30.380 mm/s`。
  - J4 最大加速度为 `257.836 mm/s^2`，直接来自 CSV 字段。
- 已离线重生成最新结果的 `joint_velocity.png`、`joint_acceleration.png`、`theoretical_virtual_joint_acceleration_compare.png` 和 `J4_theoretical_virtual_joint_acceleration_compare.png`。
- 已重启 8093，服务地址仍为 `http://127.0.0.1:8093/`；最新结果的学生观察图 metadata 已刷新到 `2026-07-21_direct_chrono_joint_fields_v9_student_observation_v8`。

## 2026-07-23 16:40 迁移/启动器软件

用户要求：设计一个可以迁移到其他电脑并启动项目的软件。

已实现：

- 新增 `my_python_project/fr5_launcher`
  - `fr5_launcher.py`：命令行启动器与迁移工具。
  - `config.json`：只保留一个 `home_root`，其余路径按相对路径计算。
  - `fr5ctl.sh`：薄封装入口。
  - `README.md`：使用说明。
- 支持命令：
  - `check`
  - `configure`
  - `start`
  - `stop`
  - `status`
  - `logs`
  - `export`
  - `import`
- `export` 支持 `full` 和 `code` 两种模式，默认按当前 home 目录结构打包；`import` 可把 `config.json` 的 `home_root` 自动改到目标主目录。
- 8093 的启动/停止脚本改为跟随脚本所在目录，不再写死 `/home/fengyeshan`。

验证：

- `python3 -m py_compile /home/fengyeshan/my_python_project/fr5_launcher/fr5_launcher.py` 通过。
- `bash -n` 通过：
  - `start_kinematics_web.sh`
  - `stop_kinematics_web.sh`
  - `start_viewer_services.sh`
  - `stop_viewer_services.sh`
- `fr5_launcher.py check` 通过路径检查。
- `fr5_launcher.py status` 已验证可读取本机 8093 状态。
- `fr5ctl.sh start` 和 `fr5ctl.sh status` 已验证可重启并读取 8093；当前服务为待机状态，`running=false`。
- `export --mode code --dry-run` 已验证可估算迁移包，当前 code 模式约 `11.96 GB`，未实际生成包。

未做：

- 未执行真实迁移导入。
- 未运行真实机械臂实验。

## 2026-07-25 21:50 +0800 速度验算确认中心点链

用户问题：用速度验算当前关节中心点是否正确，虚拟仿真速度和理论速度仍有差异。

排查结论：

- Python 理论模型本身一致，按确认中心点链递推得到的 J4 理论最大速度约 `30.380011 mm/s`。
- 问题在 Chrono Web 控制输出链路：视觉/装配仍用旧 `cad_face_probe` 点列，CSV 输出点列已经是确认中心点，但速度/加速度递推混用了旧视觉点列。
- 混用时 J4 Chrono 直接速度峰值约 `28.460154 mm/s`，理论链为 `30.380011 mm/s`，差约 `-6.319%`。

已修改：

- 工作目录：`/home/fengyeshan/fr5_project`
- `src/base_and_arm_7bodies_revolute_sensor_right/main.cpp`
  - Web 输出的关节位置、速度、加速度统一改为从 `web_output_reference` 确认中心点链递推。
  - 保留视觉/装配运动使用的 `cad_face_probe` 点列，不强行替换渲染和 FK 投影点，避免破坏装配运动。
  - 新增运行日志标识：`WEB_OUTPUT_KINEMATICS = web_output_reference_confirmed_center_chain`。
- `src/fr5_model_common/fr5_model_common.cpp`
  - `MakeWebOutputReferenceJointSeeds()` 继续保存用户确认中心点对应的 Chrono 坐标。
- `FR5_运动学数据读取说明.md`
  - 补充说明：CSV 的位置/速度/加速度使用确认中心点链，`cad_face_probe` 只保留为视觉/装配参考。
- `calculate_fr5_joint_centers_chrono_cad.py`
  - 更新顶部说明，避免继续误写 Chrono 可执行程序仍输出旧点列。

构建与验证：

- 使用 Docker 成功重建 `base_and_arm_7bodies_revolute_sensor_right`，二进制时间戳为 `2026-07-25 21:46:11 +0800`。
- 二进制中已确认包含 `WEB_OUTPUT_KINEMATICS = web_output_reference_confirmed_center_chain`。
- 离线运行 Web-control 仿真，输出到 `frontend_kinematics_work/kinematics_web_8093/web_runs/velocity_center_fix_check/kinematics.csv`，未连接真实机械臂。
- 复核时把 CSV 中 Chrono 内部 J3 角转回网页/Python 约定后：
  - J4 位置最大误差 `0.060760 mm`。
  - J4 速度向量最大误差 `0.003181 mm/s`。
  - J4 Chrono 直接速度峰值 `30.380011601 mm/s`。
  - J4 理论递推速度峰值 `30.380011601 mm/s`。
  - 峰值差约 `0.000000000607 mm/s`。
- 已在沙箱外用启动器重启 8093，当前 PID `3467117`，`/api/kinematics/status` 可访问，`running=false`。

未做：

- 未运行真实机械臂实验。
- 未修改 8090/8091/8092。

## 2026-07-26 00:30 +0800 理论题目同时显示 J3 角度

用户要求：在 J2 确定的情况下，把 J3 角度也告知学生。

已修改：

- 工作目录：`frontend_kinematics_work/kinematics_web_8093`
- `static/app.js`
  - 新增题目角度显示函数，当前题目以 `J2` 作为确定角度且题目数据包含 `J3` 时，显示为 `J2 = ...，J3 = ...`。
  - 系统题目文案、参数表、速度简化计算提示、验证通过提示均改为使用统一的题目角度文本。
- `app.py`
  - 理论验证后生成的带学生标记图片标题同步显示 `J3` 角度。
- `templates/index.html`
  - 静态脚本版本更新为 `20260726-j3condition1`，避免浏览器继续使用旧缓存。

验证：

- `python3 -m py_compile app.py` 通过。
- `node --check static/app.js` 通过。
- 已重启 8093，当前 PID `3568463`，状态为 `running=false`。
- 当前 `/api/kinematics/status` 返回的三类题目均包含：
  - `triggerJoint = J2`
  - `triggerAngleDeg = -75.009`
  - `jointAnglesDeg.J3 = 90.0`

未做：

- 未运行真实机械臂实验。
- 未修改 8090/8091/8092。
