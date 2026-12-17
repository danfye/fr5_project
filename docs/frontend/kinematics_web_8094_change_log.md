# Change Log

## 2026-07-27 8094 简洁页面排布
- 从 8093 复制出独立 `kinematics_web_8094`，默认端口改为 `8094`。
- 本轮只做页面排布和结果展示实验，不修改 8093，不改真实机械臂控制脚本。
- 左侧保留共用输入、仿真参数和实际实验参数；移除页面可见使用说明。
- 右侧改为上半虚拟仿真画面、下半结果图区域。
- 已撤销上一版“两张 J4 分量图”的简化理解；结果区必须继续保留原来的分类结果图和理论验证功能。
- 根据反馈继续压缩左侧输入区：左侧宽度从 37% 改为 30%，右侧主工作区扩大到 70%，并压缩左侧表格/输入控件间距。
- 修正上一条结果区理解：8094 仍保留原来的 `位置 / 速度 / 加速度` 分类切换、理论计算验证、“显示全部图”和打开/下载结果图功能。
- 虚拟仿真状态移到左侧输入区上方；右侧上半区域完整用于虚拟仿真画面。
- 结果图片默认规则改为每个类别显示两张单轴图：
  - 位置：`J4 X 位置分量`、`J4 Z 位置分量`。
  - 速度：`J4 X 速度分量`、`J4 Z 速度分量`。
  - 加速度：`J4 X 加速度分量`、`J4 Z 加速度分量`。
- “显示全部图”仍保留，用于展开每个类别下的完整图集。

## 2026-07-15 18:29 +0800
- 第三步：将理论计算验证从单一 J4 速度验证拆分为 `位置 / 速度 / 加速度` 三个独立验证状态。
- 后端新增分类题目、分类校验结果和分类解锁状态：
  - `theoryUnlocks`
  - `theoryChecks`
  - `theoryChallenges`
- 保留旧字段 `theoryUnlocked`、`theoryCheck`、`theoryChallenge`，其中旧题目继续映射到速度题，避免旧调用断开。
- 位置题当前自动选择 J4 变化最大的坐标分量，本次历史结果为 `J4 位置 z 分量`。
- 速度题沿用 J4 关节中心速度大小。
- 加速度题使用理论速度曲线有限差分得到 J4 加速度大小。
- 三类题目均显示触发关节角度，例如 `J2 = -30.450°` 时求对应理论值，满足按特定角度输入数值的第一版规则。
- 结果图返回逻辑改为按分类独立解锁：某一类验证通过后，只替换该分类为理论/虚拟仿真/实际完整对比图，未通过的分类继续显示观察图。
- 前端理论验证面板跟随右侧 `位置 / 速度 / 加速度` 按钮切换，动态改变题目、单位、输入标签、通过/失败状态和解锁提示。
- 速度题保留原 `omega x r` 明细表；位置和加速度题改为更简化的目标量/触发角度/公式说明表。
- 脚本缓存版本更新为 `/static/app.js?v=20260715-theory3b`。
- 已通过：
  - `python3 -m py_compile app.py`
  - `node --check static/app.js`
  - 三类题目生成函数级检查。
  - 三类验证独立解锁状态检查。
  - 8093 首页和 `/api/kinematics/status` 主机侧 HTTP 200 检查。

## 2026-07-15 18:41 +0800
- 按用户反馈继续简化理论计算验证区域：
  - 不再显示系统时间输入、系统指定关节下拉、公式大块和参数表。
  - 面板只保留题目说明、一行输入和验证结果。
  - 速度/加速度仍为单值输入。
  - 位置改为同一行输入 `X / Y / Z` 三个坐标分量。
- 后端位置验证从单分量改为 `J4` 三维坐标验证：
  - 位置题输出目标量改为 `J4 位置坐标`。
  - `/api/theory/check` 接收 `studentPositionMm: {x, y, z}`。
  - X/Y/Z 三个分量分别按 `max(1 mm, 标准理论值绝对值的 2%)` 判定，全部通过才解锁位置图。
- 页面脚本缓存版本更新为 `/static/app.js?v=20260715-theory3c`。
- 已通过：
  - `python3 -m py_compile app.py`
  - `node --check static/app.js`
  - 指定历史结果 `fr5_web_input_2aa538c1_20260715_161827` 的三类题目生成和独立解锁检查。
- 注意：当前最新历史结果 `fr5_web_input_956c9da1_20260715_183030` 近似静止，速度题无非零候选；这属于数据状态，不是本次改动造成的语法或接口错误。

## 2026-07-15 18:50 +0800
- 按用户要求将“理论计算验证”放入结果对比图区域。
- 具体调整：
  - 理论验证块从图片列表下方移到 `结果对比图` 区域顶部。
  - 现在位置在结果提示文字之后、结果图片网格 `kinematicsArtifacts` 之前。
  - 去掉折叠 `details` 形态，改为常驻内嵌紧凑条，跟随当前 `位置 / 速度 / 加速度` 分类。
  - 页面脚本缓存版本更新为 `/static/app.js?v=20260715-theory3d`。
- 已通过：
  - `python3 -m py_compile app.py`
  - `node --check static/app.js`
  - 主机侧 8093 首页返回新版 `result-theory-check` 和 `theory3d`。

## 2026-07-15 18:58 +0800
- 按用户反馈完善位置理论题目文案：
  - 不再显示 `J4 位置 x 分量` 这类单分量题目。
  - 位置题统一显示为 `J4 位置坐标`。
  - 前端题目提示位置题需要分别输入 `X / Y / Z`。
- 后端新增理论题目 schema 版本 `position_xyz_v2`，让旧缓存题目自动失效。
- 触发角选择规则补强：
  - 优先选当前点角速度最大的关节。
  - 若当前点静止，选整条轨迹角度变化最大的关节。
  - 若整条轨迹近似静止，选当前角度绝对值最大的关节，避免退化成 `J1 = 0.000°` 这类无区分度题目。
- 页面脚本缓存版本更新为 `/static/app.js?v=20260715-theory3e`。
- 已重启 8093 服务，并确认主机侧状态接口返回：
  - `valueLabel = J4 位置坐标`
  - `triggerJoint = J2`
  - `inputLabel = 计算位置 X/Y/Z mm`
- 已通过：
  - `python3 -m py_compile app.py`
  - `node --check static/app.js`

## 2026-07-15 19:04 +0800
- 按用户要求调整理论验证通过后的显示规则：
  - 当前分类计算通过后，结果对比图里的理论计算验证条直接隐藏。
  - 切回已经通过的分类时仍保持隐藏。
  - 不提供展开按钮或重新打开入口。
  - 未通过的其它分类切换过去时仍显示验证条。
- 页面脚本缓存版本更新为 `/static/app.js?v=20260715-theory3f`。
- 已通过：
  - `python3 -m py_compile app.py`
  - `node --check static/app.js`
  - 主机侧 8093 首页返回新版 `theoryCheckPanel` 和 `theory3f`。

## 2026-07-15 19:55 +0800
- 按用户要求调整速度理论题生成规则：
  - 原规则要求 J4 速度题候选点速度达到 `max(20 mm/s, 峰值速度 20%)`，否则不生成速度题。
  - 新规则保留优先选择常规阈值候选点；若没有候选点，则改为选择 J4 峰值速度点。
  - 如果整条轨迹 J4 理论速度全程为 0，也生成速度题，标准答案为 `0 mm/s`，学生填 `0` 可通过。
  - 速度题说明会显示“当前轨迹 J4 理论速度全程为 0，本题允许输入 0 mm/s。”。
- 理论题 schema 版本更新为 `allow_zero_velocity_v3`，让旧缓存自动失效。
- 页面脚本缓存版本更新为 `/static/app.js?v=20260715-theory3g`。
- 已重启 8093 服务，并确认主机侧状态接口在当前静止轨迹下也返回速度题：
  - `valueLabel = J4 速度大小`
  - `expectedValue = 0.0`
  - `selectionNote = 当前轨迹 J4 理论速度全程为 0，本题允许输入 0 mm/s。`
- 已通过：
  - `python3 -m py_compile app.py`
  - `node --check static/app.js`

## 2026-07-13 13:40 +0800
- 明确当前最新实验版为 8093，后续默认在本目录继续工作。
- 保留 8093 原有能力：加速度模块、默认显示 J4/总速度/总加速度、“显示全部图”筛选、15 组方案/Level 预设入口。

## 2026-07-13 13:55 +0800
- 按用户要求删除“自动误差分析”模块。
- 已移除 8093 页面上的“自动误差分析”区域。
- 已移除状态接口中的 `analysisMetrics` 字段和后端 `teaching_analysis_metrics.json` 生成逻辑。
- 保留理论计算验证、理论曲线解锁、结果对比图、加速度模块和预设入口。

## 2026-07-13 14:10 +0800
- 调整结果图默认显示逻辑：
  - 默认不再显示整张“关节中心总速度”图，改为显示单独的 `J4 关节中心总速度` 图。
  - 默认不再显示整张“关节中心加速度”图，改为显示单独的 `J4 关节中心加速度` 图。
  - 勾选 `显示全部图` 后，隐藏这两张默认替换图，恢复显示原来的整张总速度/总加速度图和其余完整图集。
- 未解锁理论曲线时，新增 J4 观察态总速度/加速度单图。
- 解锁理论曲线后，新增 J4 理论/虚拟仿真/实际总速度单图，以及 J4 理论/虚拟仿真加速度单图。

## 2026-07-13 14:20 +0800
- 按用户补充规则补齐 `方案1-5 / Level1-3` 预设参数。
- Level1 均为单关节运动；Level2 均为 J2/J3 两个单关节先后运动，时间窗不重叠；Level3 均为 J2/J3 双关节组合运动，不带动其他关节。
- 预设统一使用初始角度 `[0, -90, 90, 0, 0, 0]`，角速度以 15 deg/s 和 30 deg/s 对应的 rad/s 填入，目标角度落在 30、60、90 等便于计算的位置。
- “应用”按钮现在会同步填入初始角度、角速度、开始时间、结束时间，并更新隐藏的自动总时长。
- 已通过 `node --check static/app.js`、`python3 -m py_compile app.py` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 15:45 +0800
- 按用户要求将预设运动时间调整为尽量 10 秒以上。
- Level1 和 Level3 的有效运动窗口统一为 `0-10 s`。
- Level2 的两段单关节运动调整为 `0-10 s` 和 `11-21 s`，中间留 1 秒间隔，保证先后进行且不重叠。
- 角速度改为按目标角度和 10 秒运动时长自动换算，仍保持目标角度为 30、60、90 等便于计算的位置。
- 已通过 `node --check static/app.js`、`python3 -m py_compile app.py` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 17:45 +0800
- 按用户要求将输入表格中的角速度单位从 `rad/s` 改为 `deg/s`。
- 页面表头、使用说明、示例参数和前端校验提示已同步改为 `deg/s`。
- 预设速度现在按 `目标角度 / 10 s` 直接填入 `deg/s`，例如 30 度目标对应 3 deg/s。
- 前端提交实验参数前会自动将 `deg/s` 换算为后端需要的 `rad/s`，不改变虚拟仿真、理论计算和实机链路的内部接口。
- 保留理论计算表中的 `omega rad/s`，该处是公式计算参数，不是用户输入单位。
- 已通过 `node --check static/app.js`、`python3 -m py_compile app.py` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 17:57 +0800
- 排查用户反馈“不能启动”：从沙箱内无法连接 `127.0.0.1:8093`，随后使用启动脚本重新拉起 8093 服务。
- 启动脚本显示已停止旧 web server 进程并重新运行在 `http://127.0.0.1:8093/`。
- 从宿主网络侧确认 `/api/status` 和 `/api/kinematics/status` 已恢复 200 响应。
- 修正角速度输入框的 HTML `min/max/step`，从旧 `rad/s` 范围调整为 `deg/s` 范围，避免页面控件仍显示旧限制。
- 已通过 `node --check static/app.js`、`python3 -m py_compile app.py` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 18:16 +0800
- 继续排查用户反馈“还是有问题”：日志中只有轮询请求和停止请求，没有新的 `POST /api/start`，说明后端在线但前端“开始实验”没有发出启动请求。
- 直接向 `/api/start` 发送最小启动 payload 成功，确认虚拟仿真后端启动链路正常。
- 将“开始实验”按钮从外部表单提交改为纯按钮点击启动：
  - `type="submit" form="experimentForm"` 改为 `type="button"`。
  - 新增 `handleExperimentStart()`，按钮点击和表单 submit 都可调用同一启动逻辑。
- 给 `/static/app.js` 增加版本号 `v=20260713-1805`，避免浏览器继续使用旧脚本缓存。
- 重启 8093 后确认首页已返回新版按钮和新版脚本路径，`/api/status` 正常返回。
- 已通过 `node --check static/app.js`、`python3 -m py_compile app.py` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 18:26 +0800
- 继续排查用户反馈“开始实验按钮依旧不能用”：确认首页和 `app.js` 已经是新版，但日志仍未出现新的 `POST /api/start`。
- 找到真实原因：角速度单位改为 `deg/s` 后，`buildSimulationPayload()` 带有 `speedDegS`，但 `buildKinematicsPayload()` 漏带该字段；点击开始时 `validateSharedMotionPayload()` 访问 `payload.speedDegS` 触发前端异常，导致启动函数中断且没有发出 `/api/start`。
- 修复 `buildKinematicsPayload()`，给实际实验 payload 增加 `speedDegS: shared.speedDegS`。
- 给 `handleExperimentStart()` 增加 `try/catch`，以后启动阶段的前端异常会显示到页面日志，不再静默失败。
- 将脚本版本号更新为 `v=20260713-1826` 并重启 8093。
- 确认首页已返回新版脚本路径，当前 `app.js` 包含 `speedDegS` 修复和启动异常提示。
- 已通过 `node --check static/app.js` 和 `python3 -m py_compile app.py` 检查。

## 2026-07-13 18:35 +0800
- 按用户要求“实际加速度不需要显示在对比图中”调整加速度图显示。
- 确认理论/虚拟仿真加速度对比图本身不包含实际曲线，继续保持只画理论和虚拟仿真。
- 修改学生观察阶段的加速度图生成逻辑：
  - `joint_center_acceleration_observation.png` 只画虚拟仿真加速度。
  - `J4_joint_center_acceleration_observation.png` 只画 J4 虚拟仿真加速度。
  - 不再从实际 CSV 派生或绘制实际加速度 raw/smooth 曲线。
- 更新加速度图标签和 metadata，避免显示“虚拟仿真/实际加速度”的误导文字。
- 将 `STUDENT_OBSERVATION_VERSION` 提升到 `student_observation_v4`，让旧观察图缓存失效并触发重新生成。
- 已重启 8093，并确认 `/api/status` 与 `/api/kinematics/status` 正常。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 18:46 +0800
- 按用户要求将实际加速度曲线加回。
- 学生观察阶段的两张加速度图恢复显示：
  - 虚拟仿真加速度。
  - 实际加速度 raw 曲线。
  - 实际加速度 smooth 曲线。
- `student_observation/J4_joint_center_acceleration_observation.png` 和 `student_observation/joint_center_acceleration_observation.png` 标签恢复为“虚拟仿真/实际关节中心加速度”。
- 将 `STUDENT_OBSERVATION_VERSION` 提升到 `student_observation_v5`，让旧观察图缓存失效并重新生成。
- 已重启 8093，并确认 `/api/status` 与 `/api/kinematics/status` 正常。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 18:58 +0800
- 继续排查用户反馈“并没有出现实际加速度”。
- 确认当前最新 full 实验目录 `fr5_web_input_34eaf7e8_20260713_184916` 已生成实际 CSV，且 `J4_joint_center_acceleration_observation.png` 中已经包含：
  - `virtual simulation`
  - `actual raw`
  - `actual smooth`
- 直接检查 PNG 像素，确认存在实际 raw/smooth 的红色系曲线；用户页面未出现的主要风险是浏览器继续显示旧 PNG 缓存。
- 修改 artifact URL 生成逻辑，为所有结果图片 URL 增加基于文件 `mtime/size` 的 `?v=...` 版本参数，图片重生成后浏览器会强制拉取新图。
- 将解锁后的 J4 加速度对比图也升级为有实际 CSV 时显示理论/虚拟仿真/实际 raw/实际 smooth；无实际 CSV 时仍显示理论/虚拟仿真。
- 将整张关节加速度对比图也升级为有实际 CSV 时显示实际 raw/actual smooth。
- 更新加速度 artifact 标签：有实际数据时显示“理论/虚拟仿真/实际...”，无实际数据时仍显示“理论/虚拟仿真...”。
- 已重启 8093，并确认当前 `/api/kinematics/status` 返回的 J4 加速度观察图 URL 带 `?v=...`，标签为“观察图：J4 虚拟仿真/实际关节中心加速度”。
- 已通过 `python3 -m py_compile app.py` 和 `node --check static/app.js` 检查。

## 2026-07-13 19:19 +0800
- 按用户判断“实际关节中心加速度算出来不是很正确”，再次移除实际关节中心加速度显示。
- 保留加速度图本身：
  - 学生观察阶段加速度图只显示虚拟仿真加速度。
  - 解锁后的 J4 加速度图只显示理论/虚拟仿真。
  - 显示全部图中的整张关节加速度对比只显示理论/虚拟仿真。
- 不再从实际 CSV 派生或绘制实际关节中心加速度 raw/smooth 曲线。
- 保留实际关节角、实际位置、实际速度、实际关节中心总速度等其他实际数据曲线。
- 将 `SIMULATION_COMPARISON_VERSION` 提升到 `v7_no_actual_acceleration`，`STUDENT_OBSERVATION_VERSION` 提升到 `student_observation_v6`，让旧加速度图缓存失效。
- 保留上一轮新增的 artifact URL `?v=mtime-size` 缓存刷新机制。
- 已重启 8093，并确认 `/api/kinematics/status` 返回的加速度观察图标签为“虚拟仿真关节中心加速度”，不再包含“实际”。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js` 和启动/停止脚本 `bash -n` 检查。

## 2026-07-13 20:15 +0800
- 按用户要求调整“开始实验”按钮锁定逻辑：启动后不能再次点击开始，直到停止流程确认结束或实验自然结束。
- 前端新增启动/停止锁状态：
  - `startPending`：实验已提交启动，等待运行状态或结束状态释放。
  - `startRequestInFlight`：启动请求正在发送。
  - `stopPending`：停止请求正在处理，停止确认前不允许再次开始。
  - `syncRunning`：同步任务 MoveJ、等待 ready、启动仿真等阶段均视为运行中。
- `开始实验` 按钮现在在启动参数校验通过后立即禁用；虚拟仿真运行、实际实验运行、同步阶段运行、停止流程处理中都会保持禁用。
- `停止实验` 点击后会先停止虚拟仿真，再停止实际实验/同步任务，并在两边状态刷新完成后才尝试释放开始按钮。
- 实验自然结束时，已有状态轮询会更新虚拟仿真和实际实验运行状态，确认都空闲后自动释放开始按钮。
- 脚本版本号更新为 `/static/app.js?v=20260713-2012`，避免浏览器继续使用旧脚本缓存。
- 已通过 `node --check static/app.js` 和 `python3 -m py_compile app.py` 检查。

## 2026-07-15 17:02 +0800
- 按用户要求“把所有东西写入日志”，补充当前 8093 完整交接汇总。
- 当前工作版本：
  - 目录：`/home/fengyeshan/my_python_project/frontend_kinematics_work/kinematics_web_8093`
  - 地址：`http://127.0.0.1:8093/`
  - 当前页面脚本：`/static/app.js?v=20260713-2012`
- 当前主要功能状态：
  - 自动误差分析已删除，不再显示前端分析区，不再返回 `analysisMetrics`，不再生成 `teaching_analysis_metrics.json`。
  - 默认结果图显示 J4 相关观察/对比图，包含 J4 关节中心总速度和 J4 关节中心加速度单图。
  - 勾选“显示全部图”后，隐藏 `defaultOnly` 的 J4 替换图，恢复显示完整图集，包括整张关节中心总速度和整张关节中心加速度图。
  - 预设栏保留 `方案1-5 / Level1-3` 共 15 组。
  - Level1 为单关节运动；Level2 为 J2/J3 两段单关节先后运动且不重叠；Level3 为 J2/J3 双关节同时组合运动，不主动带动其他关节。
  - 预设运动时间尽量保持 10 秒以上：Level1/Level3 为 `0-10 s`，Level2 为 `0-10 s` 和 `11-21 s`。
  - 输入角速度单位为 `deg/s`，前端提交时换算为后端需要的 `rad/s`；速度校验范围对应后端 `±1 rad/s`。
  - 总时长输入隐藏，自动按各关节最大结束时间加 1 秒计算。
  - 启动平滑时间隐藏并固定为当前代码默认值。
- 当前加速度最终状态：
  - 加速度图仍保留。
  - 学生观察阶段加速度图只显示虚拟仿真加速度。
  - 解锁后的 J4 加速度图只显示理论/虚拟仿真。
  - 显示全部图中的整张关节加速度对比只显示理论/虚拟仿真。
  - 实际关节中心加速度已移除，因为该曲线由实际速度差分得到，用户判断结果不够正确。
  - 实际关节角、实际关节角速度、实际位置分量、实际速度分量、实际关节中心总速度仍保留。
  - 当前绘图版本：`SIMULATION_COMPARISON_VERSION = "2026-06-04_chrono_cad_face_model_v7_no_actual_acceleration"`，`STUDENT_OBSERVATION_VERSION = "..._student_observation_v6"`。
  - 结果图片 URL 保留 `?v=mtime-size` 缓存刷新机制。
- 当前“开始实验”按钮状态：
  - `开始实验` 在参数校验通过后立即禁用。
  - 启动请求发送中、虚拟仿真运行中、实际实验运行中、同步任务运行中、停止流程处理中都会保持禁用。
  - 点击 `停止实验` 后，前端先停止虚拟仿真，再停止实际实验/同步任务，并在状态刷新后才释放开始按钮。
  - 实验自然结束时，状态轮询确认虚拟仿真和实际实验都空闲后自动释放开始按钮。
- 当前验证结果：
  - `node --check static/app.js` 通过。
  - `python3 -m py_compile app.py` 通过。
  - `bash -n start_kinematics_web.sh start_viewer_services.sh stop_kinematics_web.sh stop_viewer_services.sh` 通过。
  - 宿主网络访问 `/api/status` 返回 200。
  - 宿主网络访问 `/api/kinematics/status` 返回 200。
- 注意事项：
  - 当前默认继续在 8093 工作，除非用户明确要求，不修改 8090、8091、8092 或 `/home/fengyeshan/fr5_project`。
  - 真实机械臂安全确认、MoveJ、ServoJ 和同步 ready 链路保持原样，不应削弱。
  - 本条只补日志汇总，没有再改业务代码逻辑。

## 2026-07-13 12:45:43 +0800
- 整理换对话交接记录：当前主要工作版本为 8093，访问地址 `http://127.0.0.1:8093/`。
- 当前关键状态：默认结果图显示 J4、总速度、总加速度；`显示全部图` 可展开全部；启动平滑时间隐藏并固定为 0.15 s；总时长自动由最大结束时间加 1 s 得到。
- 当前预设栏已有 15 组方案/Level 组合，暂时只设置初始角度 `[0, -90, 90, 0, 0, 0]`，速度和时间待后续补充。
- 项目总日志 `/home/fengyeshan/my_python_project/第六次codex工作日志.md` 已追加完整交接说明。

## 2026-07-13 00:11:30 +0800
- 在输入参数下方新增预设参数栏，包含“方案1-5”“Level1-3”和“应用”按钮。
- 建立 15 组方案/等级组合的前端预设结构；当前每组只设置初始角度为 `[0, -90, 90, 0, 0, 0]`，速度和时间暂不修改。

## 2026-07-12 20:17:41 +0800
- 调整结果对比图默认显示范围：除 J4 相关图片外，同时显示关节中心总速度图和总加速度图。
- “显示全部图”勾选项仍保留，用于查看后端提供的全部结果图。

## 2026-07-12 18:41:04 +0800
- 结果对比图默认只显示 J4 相关图片。
- 新增“显示全部图”勾选项，勾选后可查看后端提供的全部结果图。
- 已重启 8093 服务，并验证当前后端共有 16 张图，默认筛选后显示 2 张 J4 图。

## 2026-07-16 15:58 +0800
- 为理论计算验证改为在原结果图上直接标出学生输入点，不再新增结果图项。
- `/api/theory/check` 每次验证后按结果状态重绘原图：
  - 验证未通过：重绘当前分类的学生观察图，只显示虚拟仿真/实际观察曲线，不显示理论曲线。
  - 验证通过：重绘当前分类的完整对比图，显示理论曲线和虚拟仿真曲线；位置、速度在存在实际实验 CSV 时同时显示实际曲线；加速度不显示实际曲线。
- 标记位置直接落在原有 `位置 / 速度 / 加速度` 图内，返回的 `markedArtifact` 也是原观察图或原对比图路径。
- 结果图列表仍使用原白名单路径，不注入 `theory_check_annotations` 等额外目录。
- 前端在理论验证返回后强制恢复结果图显示并刷新状态，让被重绘的原图立即刷新。
- 页面脚本版本更新为 `/static/app.js?v=20260716-markinline1`。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`。
- 已用当前历史结果 `fr5_web_input_64c42887_20260716_170921` 检查失败观察图和成功对比图。
- 已用带实际实验 CSV 的历史结果 `fr5_web_input_956c9da1_20260715_183030` 验证：成功位置/速度图包含实际曲线，成功加速度图不包含实际曲线，结果列表没有 `theory_check_annotations` 项。
- 本次没有接入关节中心标定数据，没有修改 CSV 生成逻辑、理论计算模型或实际重建。

## 2026-07-16 17:44 +0800
- 改进速度图末端显示：对理论/虚拟仿真速度曲线中“明显非零速度在一个采样间隔内直接跳到 0”的停止边界插入绘图断点。
- 改动只影响图像连线，不修改 CSV、不修改理论计算、不修改题目答案。
- 已覆盖 J4 速度对比图、总关节中心速度图、理论验证重绘的 J4 速度图，以及学生观察阶段速度图。
- 已用当前历史结果 `fr5_web_input_64c42887_20260716_170921` 重绘并检查 `simulation_comparison/J4_joint_center_speed_compare.png`，末端不再显示垂直下落线。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`。

## 2026-07-16 17:57 +0800
- 修正理论加速度与虚拟仿真不一致的问题：理论速度分量在启动/停止边界从运动状态直接跳到 0 时，有限差分会产生边界伪峰。
- `wide_joint_center_acceleration_series` 现在会识别“一个采样间隔内 0 与明显非零速度直接切换”的边界，并把相邻两个理论加速度采样点按边界伪峰处理为 0。
- 该修正会影响加速度对比图、J4 加速度单图、理论验证重绘图和加速度题目答案；不修改 CSV 和轨迹生成。
- 加速度题目 schema 更新为 `accel_boundary_filter_v4`，强制刷新旧缓存题目。
- 当前历史结果 `fr5_web_input_64c42887_20260716_170921` 中，J4 理论加速度在 `t=10.000/10.008 s` 已从约 `1898.751 mm/s^2` 修正为 `0`。
- 新加速度题选到正常运动段 `t=4.04 s`，理论值约 `1.591 mm/s^2`，不再选停止边界尖峰。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`，并重绘检查 `J4_theoretical_virtual_joint_acceleration_compare.png`。

## 2026-07-16 18:48 +0800
- 按用户要求恢复速度图停止边界连线，撤回 17:44 中对速度图插入绘图断点的处理。
- 已删除速度图专用的 `series_with_drop_breaks` 辅助函数，J4 速度图、总速度图、理论验证重绘速度图、学生观察速度图恢复直接连线。
- 保留 17:57 的理论加速度边界伪峰修正，J4 理论加速度在 `t=10.000/10.008 s` 仍为 `0`。
- 已重绘检查 `simulation_comparison/J4_joint_center_speed_compare.png`，速度末端下降线已恢复。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`。

## 2026-07-17 16:54 +0800
- 修复完整实际实验启动阶段“开始实验”按钮可能提前释放的问题。
- 前端现在在页面初始加载时默认禁用 `开始实验`，直到虚拟仿真状态和实际实验/同步状态都至少返回一次。
- `/api/sync/start` 成功返回后，前端立即把 `syncRunning` 置为 true，不再等待下一轮状态轮询；MoveJ 到开始点阶段会持续锁定按钮。
- 如果同步任务已发起但后续状态刷新因远程卡顿失败，前端保留同步锁，不把按钮误解锁。
- 后端 `/api/sync/start` 返回值补充 `running` 和 `syncPhase`，让前端能立即识别同步任务已经进入队列。
- 页面脚本版本更新为 `/static/app.js?v=20260717-startlock1`。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`。

## 2026-07-17 17:33 +0800
- 继续修复 MoveJ 到起点阶段按钮仍可能解锁的问题。
- 根因：存在旧的已完成虚拟仿真/实际实验任务时，`/api/status` 和 `/api/kinematics/status` 可能返回旧任务状态，覆盖正在运行的同步任务状态。
- `job_status()` 现在在同步任务处于 `queued / move_to_start / start_kinematics_waiting / start_chrono` 时优先返回同步状态，不返回旧仿真帧。
- `kinematics_status()` 现在只要同步任务仍在运行，就优先返回 `sync_status_payload()`，不再被旧实际实验任务覆盖。
- 前端在 `/api/status` 返回 `syncPhase=move_to_start` 等同步阶段时，会显示对应遮罩：`正在同步机械臂到起点` 等，不再隐藏成旧仿真画面。
- 页面脚本版本更新为 `/static/app.js?v=20260717-startlock2`。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`。
- 已本地模拟“旧完成任务存在 + 当前同步任务 move_to_start”状态，确认两个状态接口都返回同步任务而不是旧任务。

## 2026-07-20 16:24 +0800
- 用户已在实际机械臂流程中验证 `startlock2` 可以使用。
- MoveJ 到起点阶段 `开始实验` 不再提前释放。
- 本次只追加验证记录，未修改业务代码。

## 2026-07-21 15:04 +0800
- 理论题目选点改为特殊角优先。
- 新增 `15°` 整倍数特殊角网格，覆盖 `30° / 45° / 60° / 90°` 等常用计算角。
- 位置、速度、加速度三类理论题都会在目标量合格的候选点中优先选择触发关节角度最接近特殊角的采样点。
- 原有约束保留：避开实验起止边界、速度题避开接近零速度点、加速度题避开启动/停止边界伪峰；目标量全为 0 时允许 `0°` 兜底。
- 理论题 schema 更新为 `special_angle_priority_v5`，旧缓存题目会自动重新生成。
- 已通过 `python3 -m py_compile app.py`。
- 使用历史结果 `fr5_web_input_ab478518_20260717_175536` 验证：三类题目均选到 `J2 = -75.009°`。
- 已重启 8093，服务地址仍为 `http://127.0.0.1:8093/`。

## 2026-07-21 16:42 +0800
- 正式接入用户确认的关节中心点：
  - `J1 = (0, 0, 152)` mm
  - `J2 = (0, -138, 152)` mm
  - `J3 = (-425, -138, 152)` mm
  - `J4 = (-820, 0, 152)` mm
  - `J5 = (-820, -102, 152)` mm
  - `J6 = (-820, -102, 50)` mm
- `calculate_fr5_joint_centers_chrono_cad.py` 的 `calculate_joint_centers()` 已切换到已确认中心点模型；旧 `cad_face_probe` 点保留为 legacy 审计函数。
- 8093 结果图版本更新为 `2026-07-21_confirmed_joint_centers_v8`。
- 虚拟仿真结果图现在读取 `kinematics.csv` 中的关节角，再按已确认中心点模型重算关节中心位置、速度和加速度，不再直接使用旧仿真点列。
- 增加旧输出目录迁移检测：旧模型 metadata 或 CSV 中心点不匹配时，自动用 `trajectory.txt` 和 `actual_joint_angles.csv` 重算理论/实际运动学 CSV，并重置理论验证缓存。
- 已迁移当前最新历史结果 `fr5_web_input_ab478518_20260717_175536`，理论/实际 CSV 首行 J2 均为 `(0, -138, 152)` mm。
- 前端理论详情中的臂长参考文案改为“当前中心点等效长度”，脚本版本更新为 `/static/app.js?v=20260721-centers1`。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js` 以及共享运动学脚本 py_compile。
- 已用 `/tmp/fr5_center_switch_validation_8093` 离线生成观察图、对比图、加速度图和三类理论题。
- 已用 `/tmp/fr5_center_switch_runner_output` 跑通 theory-only 端到端验证；未连接真实机械臂。
- 已重启 8093，并确认 `/api/kinematics/status` 返回的理论题 J2 中心点为 `{x: 0, y: -138, z: 152}`。

## 2026-07-21 18:43 +0800
- 修正虚拟仿真图线仍有噪点的问题：8093 现在优先读取 `kinematics.csv` 中 Chrono 直接输出的 `joint_point_*`、`joint_velocity_*`、`joint_acceleration_*` 字段。
- 直接字段会先从 Chrono 坐标转为网页/理论使用的运动学坐标；字段缺失或解析失败时，才回退到已确认中心点模型重算位置/速度，并用速度差分得到加速度。
- `simulation_acceleration_series()` 已改为优先返回 Chrono 直接加速度，不再对虚拟仿真速度做二次有限差分。
- 观察图和对比图元数据说明已更新，结果图版本更新为 `2026-07-21_direct_chrono_joint_fields_v9`，学生观察图版本同步更新为 `student_observation_v8`。
- 使用最新虚拟仿真 CSV `web_runs/5ef5e0c1bd854f33bb05dbb72e6e1909/kinematics.csv` 验证：J2 首帧转换为 `(0, -138, 152)` mm，J4 最大速度从旧差分结果约 `30.380 mm/s` 切换为 Chrono 直接输出 `28.460 mm/s`，J4 最大加速度读取为 `257.836 mm/s^2`。
- 已离线重生成最新结果的 `joint_velocity.png`、`joint_acceleration.png`、`theoretical_virtual_joint_acceleration_compare.png` 和 `J4_theoretical_virtual_joint_acceleration_compare.png`。
- 已通过 `python3 -m py_compile app.py`。
- 已重启 8093，服务地址仍为 `http://127.0.0.1:8093/`；最新结果的学生观察图 metadata 已刷新到 `2026-07-21_direct_chrono_joint_fields_v9_student_observation_v8`。
- 未运行真实机械臂实验，未修改 `/home/fengyeshan/fr5_project` 或 8090/8091/8092。

## 2026-07-23 16:40 +0800
- 新增独立迁移/启动器目录 `my_python_project/fr5_launcher`。
- `fr5_launcher.py` 提供 `check / configure / start / stop / status / logs / export / import` 命令，配置使用 JSON，核心只保留一个 `home_root`，其余路径按相对路径计算，方便迁移到其他电脑后统一改 home。
- `export` 支持 `full` 和 `code` 两种模式，并可选择把 Docker 镜像一起打包。
- `import` 默认会把导入后的 `config.json` 中 `home_root` 重写到目标主目录。
- 8093 的 `start_kinematics_web.sh`、`stop_kinematics_web.sh`、`start_viewer_services.sh`、`stop_viewer_services.sh` 已改为跟随脚本所在目录，不再写死 `/home/fengyeshan`。
- `start_kinematics_web.sh` 现在也会优先使用 launcher 传入的 `FR5_WEB_PYTHON` / `FR5_KINEMATICS_PYTHON` / `FR5_CHRONO_PROJECT_ROOT`。
- 已通过 `python3 -m py_compile fr5_launcher/fr5_launcher.py`、`bash -n` 检查 4 个 shell 脚本，并用 `fr5_launcher.py status` 验证 launcher 可读取本机 8093 状态。
- 通过 `fr5ctl.sh start` 和 `fr5ctl.sh status` 再次确认 launcher 能正常重启并读取 8093；当前服务状态为待机，`running=false`。

## 2026-07-25 21:50 +0800
- 修复速度验算中确认中心点链和 Chrono 直接输出不一致的问题，根因在 `/home/fengyeshan/fr5_project` 的 Web-control CSV 输出递推混用了旧 `cad_face_probe` 视觉点列。
- Chrono Web 输出现在使用 `web_output_reference` 确认中心点链独立计算 `joint_point_*`、`joint_velocity_*`、`joint_acceleration_*`；视觉/装配运动仍保留 `cad_face_probe`，不改变渲染装配。
- 已用 Docker 重建 Chrono Web 二进制，并确认二进制含 `WEB_OUTPUT_KINEMATICS = web_output_reference_confirmed_center_chain`。
- 离线验证输出：`web_runs/velocity_center_fix_check/kinematics.csv`。把 CSV 的 Chrono 内部 J3 角转回网页/Python 约定后，J4 位置最大误差 `0.060760 mm`，J4 速度向量最大误差 `0.003181 mm/s`，J4 直接速度峰值和理论峰值同为 `30.380011601 mm/s`。
- 已重启 8093，服务接口可访问；当前状态为 `running=false`。
- 未运行真实机械臂实验。

## 2026-07-27 8094 页面实验：理论题改为 X/Z 分量
- 只修改 `frontend_kinematics_work/kinematics_web_8094`，未改 8093、实机控制、MoveJ、ServoJ 或打包/启动器控制逻辑。
- 理论计算验证现在跟随当前结果分类统一询问 J4 的 X/Z 分量：
  - 位置：输入 J4 X/Z 位置分量，单位 mm。
  - 速度：输入 J4 vx/vz 速度分量，单位 mm/s。
  - 加速度：输入 J4 ax/az 加速度分量，单位 mm/s^2。
- 前端理论验证区只显示 X、Z 两个输入框，不再显示旧的单值输入，也不再要求 Y 分量。
- 提交验证时统一发送 `studentComponents: {x, z}`；速度/加速度分量允许为负数，后端分别按 X、Z 分量误差判定是否通过。
- 修复速度/加速度题生成时误把 X/Z 二维分量传给三维 `vector_norm()` 的问题；现在使用 `math.hypot(x, z)` 选择题目点和计算 X/Z 平面分量大小。
- 恢复并改造“在图上标注你输入的结果”功能：理论验证后会在当前分类的 J4 X/Z 两张分量图上画出学生输入点和标注文字；未通过时标在观察图，通过后标在完整对比图。
- 页面左侧状态区删除标题文字“虚拟仿真状态”，下方状态卡片内容和状态更新逻辑不变。
- 压实右上虚拟仿真画面区域：减少右栏外边距、上下间距、画面卡片内边距和画面圆角，让仿真画面更接近填满右上区域。
- 理论计算输入区彻底删除 Y 输入栏，仅保留 X、Z 两个输入框；判题仍按 X/Z 分量执行。
- 修复位置题一次验证通过后看不到输入标注的问题：根因是判题接口先画好学生输入标注图，但随后状态轮询重新生成完整对比图并覆盖了标注；现在状态列图前会检查已通过题目的标注图版本，若被覆盖则重新应用标注。
- 修复补标注逻辑导致页面闪烁的问题：重新应用标注后会同步更新 `theoryChecks.markedArtifacts` 中的图片版本号，避免每次 `/api/kinematics/status` 轮询都误判为过期并反复重画同名图片。
- 理论计算输入值按分类隔离保存：位置、速度、加速度各自维护 X/Z 输入框内容，切换分类时不会把一个分类填写的数据显示到另一个分类。
- 实际实验完成后，理论验证前的观察图也会直接显示实际曲线：位置、速度原有逻辑保留，加速度观察图新增由实际速度差分得到的实际加速度曲线，包含 J4 ax/az 分量图、J4 总加速度图和全关节加速度图。
- 页面静态资源版本更新：CSS 为 `20260727-8094-layout6-tight-viewer`，JS 为 `20260728-8094-theory-inputs-per-category`，避免浏览器继续使用旧缓存。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`、`bash -n start_kinematics_web.sh`，并在 `/tmp/kinematics_mark_test_8094` 隔离验证位置/速度/加速度均能生成 X/Z 两张标注图。

## 2026-08-02 19:05 +0800
- 8094 预设方案统一避开 J5 零位奇异风险：`static/app.js` 中 15 组 `方案1-5 / Level1-3` 的共用初始角从 `[0, -90, 90, 0, 0, 0]` 改为 `[0, -90, 90, 0, 20, 0]`。
- 页面初始表格默认值也同步设置为 J5 初始角 `20 deg`，避免未点击“应用”预设时仍以 J5=0 启动。
- `templates/index.html` 的 JS 版本更新为 `20260802-8094-j5-initial-20`，避免浏览器继续使用旧缓存。
- 未改动实机控制脚本，未下发机械臂运动命令。

## 2026-07-26 00:30 +0800
- 理论题目在 `J2` 作为确定角度时，现在同时显示 `J3` 角度，格式为 `J2 = ...，J3 = ...`。
- 影响范围包括系统题目、参数表、速度简化计算提示、验证通过提示，以及验证后生成的带学生标记图片标题。
- `templates/index.html` 的脚本版本更新为 `20260726-j3condition1`。
- 已通过 `python3 -m py_compile app.py`、`node --check static/app.js`。
- 已重启 8093；当前 `/api/kinematics/status` 中三类题目均带有 `triggerJoint=J2`、`triggerAngleDeg=-75.009`、`jointAnglesDeg.J3=90.0`。
- 未运行真实机械臂实验。

## 2026-07-26 19:10 +0800
- 修复 full 同步实机链路中第二段轨迹任务重复写工具坐标系的问题。
- 问题现象：MoveJ 到共用初始角可能已经成功，但随后 `run_kinematics_experiment_sync_ready.py` 再次调用 `SetToolCoord(...)` 返回错误码 `14`，导致未进入 `ServoMoveStart/ServoJ`。
- `run_kinematics_experiment_sync_ready.py` 新增 `--skip-tool-config`，用于已完成前置 MoveJ 配置后的同步轨迹阶段。
- `run_fr5_web_input_kinematics_experiment_sync_ready.py` 已透传 `--skip-tool-config`。
- 8093 后端在 `start_kinematics_job_with_gate()` 中自动给第二段 gated 轨迹任务设置 `skipToolConfig=true`，普通 full 单脚本运行默认不变。
- 日志摘要现在识别 `工具坐标系配置失败，错误码: 14`，提示检查自动模式、使能、报警、急停或暂停状态。
- 启动器 `fr5_launcher.py status/check` 现在会忽略并清理已失效 PID，避免旧 PID 误导。
- 已通过 `py_compile`、`node --check static/app.js` 和本地命令构造检查；构造出的第二段命令已包含 `--skip-start-move --skip-tool-config --wait-for-start-file ...`。
- 已在沙箱外重启 8093，当前状态 `running=false`，PID `4190349`。
- 未发送任何实机运动命令，未运行真实机械臂实验。

## 2026-07-26 19:20 +0800
- 继续修复实机同步链路：前一轮只跳过第二段 gated 轨迹任务的 `SetToolCoord`，但最新日志显示第一段 `move_to_joint_angle.py` 在 MoveJ 前也被 `SetToolCoord` 错误码 `14` 拦住。
- `move_to_joint_angle.py` 新增 `--skip-tool-config`，用于关节空间 MoveJ 时跳过重复工具坐标系写入。
- 8093 后端 `build_move_to_start_command()` 现在给同步 full 的前置 MoveJ 命令自动追加 `--skip-tool-config`。
- 修复同步失败状态被 theory-only 结果覆盖的问题：`kinematics_status()` 在同步任务失败时优先返回同步失败 payload，避免页面误判为完成或按钮状态异常。
- 已验证构造出的前置 MoveJ 命令包含 `--skip-tool-config`，第二段轨迹命令也包含 `--skip-start-move --skip-tool-config --wait-for-start-file ...`。
- 已通过 `py_compile` 和 `node --check static/app.js`。
- 已在沙箱外重启 8093，当前 PID `10154`，状态 `running=false`。
- 未发送任何实机运动命令。

## 2026-07-26 19:30 +0800
- 用户反馈页面仍显示“正在同步机械臂到起点”，开始按钮像是被卡住。
- 复查 `/api/kinematics/status`：后端已返回 `running=false`、`returnCode=1`、`syncPhase=failed`，不是后端仍在 `move_to_start`。
- 修复前端释放逻辑：`updateKinematicsStatus()` 在收到 `syncPhase=failed/stopped` 时立即清除 `syncRunning`、隐藏 viewer overlay、释放开始按钮，并把虚拟仿真状态改为“同步失败/已停止”。
- `templates/index.html` 脚本版本更新为 `20260726-syncfail-release1`，避免浏览器继续使用旧 `app.js`。
- 复查最新 MoveJ 日志发现：跳过工具坐标配置后，当前关节角已几乎在目标起点，但仍发送 MoveJ，控制器返回 `MoveJ 错误码: 14`。
- `move_to_joint_angle.py` 增加当前位置容差判断，默认 `0.25 deg`；运动前读取关节角若已在目标容差内，则直接跳过 MoveJ。
- 已通过 `python3 -m py_compile move_to_joint_angle.py` 和 `node --check static/app.js`。
- 未发送任何实机运动命令。

## 2026-07-26 19:40 +0800
- 继续排查最新 full 同步失败：前置 MoveJ 已成功，虚拟仿真 ready 已释放，真实轨迹阶段进入采集后失败在 `ServoMoveStart(cmdType=1)`，错误码 `14`。
- 对比历史成功日志发现：历史成功链路在第二段轨迹任务中会先成功配置工具坐标系，再 `ServoMoveStart` 成功；上一轮把第二段工具坐标配置完全跳过，可能导致 Servo 模式启动被控制器拒绝。
- `run_kinematics_experiment_sync_ready.py` 新增本地 `configure_tool_for_servo()`：第二段轨迹任务恢复尝试 `SetToolCoord(...)`，错误码 `0` 正常继续，错误码 `14` 记录警告后继续，其他错误仍失败。
- `run_kinematics_experiment_sync_ready.py` 新增 `start_servo_with_retry()`：`ServoMoveStart` 首次返回 `14` 时，先调用一次 `ServoMoveEnd` 恢复，再等待 `0.2 s` 重试一次 `ServoMoveStart`。
- `run_joint_trajectory_with_actual_kinematics_chrono_cad.py` 补导出工具坐标相关常量，供 sync-ready 脚本使用。
- 8093 后端第二段 gated 轨迹任务不再自动传 `--skip-tool-config`；前置 MoveJ 仍保留 `--skip-tool-config`。
- 已通过 `py_compile`、`node --check static/app.js` 和命令构造检查：前置 MoveJ 命令包含 `--skip-tool-config`，第二段轨迹命令不包含 `--skip-tool-config`。
- 已在沙箱外重启 8093，当前 PID `33317`，状态 `running=false`。
- 未发送任何实机运动命令。

## 2026-07-26 19:35 +0800
- 继续排查 ServoMoveStart 错误码 `14`：只读状态检查确认控制器当前 `robot_mode=1(MANUAL)`，且存在主/子故障码 `(1,149)`；因此外部 Servo 轨迹控制被控制器拒绝。
- `run_kinematics_experiment_sync_ready.py` 新增控制器状态快照输出，并在第二段 Servo 轨迹开始前做实机预检；非自动模式、故障码、急停、安全停止、碰撞、队列未清、未使能等会提前失败并写明原因。
- `move_to_joint_angle.py` 新增同类实机预检，第一段 MoveJ 前若控制器状态不允许外部控制，会直接停止，不再继续下发 MoveJ。
- `ActualJointCollector` 现在保存最近一帧完整 8083 状态，便于 ServoMoveStart 失败后在日志中同时输出 20004 和 8083 状态。
- 8093 日志摘要新增“实机状态”和“阻断原因”，并识别“机器人不在自动模式”和“控制器有主/子故障码”给出页面提示。
- 已通过 `py_compile` 和 `node --check static/app.js`，并重启 8093。
- 未自动调用 `Mode(0)` 或 `ResetAllError()`；需要现场确认安全后在示教器/控制器切回自动模式并清除故障码。
- 补充修复重启后的历史状态恢复：`restore_latest_completed_context()` 会读取 `metadata.txt` 中的运动/采集错误、`ServoMoveStart` 失败或实机预检失败标记，把失败结果恢复为 `returnCode=1`，避免历史失败被页面误报成成功。
