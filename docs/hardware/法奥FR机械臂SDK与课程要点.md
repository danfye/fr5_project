# 法奥 FR 机械臂 SDK 与课程要点

本文是一份工程笔记，整理了《法奥XMLRPC库(akai-fr-xmlrpc)-使用手册》中与实机接入有关的事实：
接线、网络、维护、SDK 调用、力与力矩、状态反馈协议、错误码，以及这些内容和本项目脚本
的对应关系。内容是自行归纳的，没有转录课程正文或长代码；需要看细节时，按文中链接打开本地镜像。

- 链接都指向 `akai_fr_course/`。这个目录是课程的**本地镜像，已被 `.gitignore` 排除**，只存在于
  下载过它的机器上；在 GitHub/Gitee 上打开这些链接会是 404。
- 标注「课程未覆盖」的内容在 75 篇文章里都没有出现，不要当作课程结论引用。
- 标注「厂商协议表」的内容来自课程里引用的厂商 xlsx 截图（`FR示教器-控制器状态反馈协议V3.4.1-2022.11.30`），
  不是课程正文。
- 课程中的默认登录口令和维护模式口令属于凭据，本文不转录；需要时查看镜像
  [01/04](<akai_fr_course/course/01.机械臂基础使用/04.法奥机械臂网络配置-Windows.md>) 和
  [01/09](<akai_fr_course/course/01.机械臂基础使用/09.机械臂维护模式.md>)。
- 本文第 1–8 节的内容来自课程。2026-12-17 已在实验室 FR5（控制器 Web v3.9.4）上安装 SDK 并完成实测，实测结论见 [FR5实机联调报告_20261217](FR5实机联调报告_20261217.md)，各物理量的含义、单位和准确性见 [FR5实机物理量手册](FR5实机物理量手册.md)；与课程不一致的地方，在下文用「实测」标出。
- 与控制器匹配的 SDK（案例包 V20260424）已入库：源码在 `src/robot/vendor/akai_fr_xmlrpc/`，示例在 [akai_fr_sdk_cases/](akai_fr_sdk_cases/VENDOR.md)。

## 1. 资料来源与版本

| 项目 | 内容 |
| --- | --- |
| 课程 | 《法奥XMLRPC库(akai-fr-xmlrpc)-使用手册》，成都深感机器人科技有限责任公司（作者「阿凯」） |
| 来源站点 | `anyi.deepsenserobot.com`，课程 ID `akai-fr-xmlrpc-python-sdk-course`；75 篇文章，其中 33 篇公开、42 篇需登录 |
| 抓取日期 | 2026-12-17；镜像结构见 `akai_fr_course/index.json`（章/篇/标题/是否公开/路径） |
| 版权 | 课程声明仅限被授权用户个人学习，不得复制、传播、镜像（[00/02](<akai_fr_course/course/00.关于课程/02.版权说明.md>)）。本仓库只提交本笔记，不提交镜像 |
| 对应控制器 | 课程写明的 Web Software 版本为 `v3.9.5`（部分示例截于 `v3.9.4`，控制器内核如 `V3.9.22-QX`、`V3.9.25-QX`） |
| 对应 SDK | 官方 `Python_SDK_v2.2.5`；`akai_fr_xmlrpc` 是课程作者在官方 `Robot.py` 基础上的重构版，API 层面与 `Robot.py` 兼容 |
| 硬件 | 课程示例机型是 FR3（型号串 `FR3-V1-001(V6.0)`），配钧舵 EPG/RG 夹爪、鑫精诚六维力传感器 |
| 目录缺口 | 课程介绍列出了「15. 机械臂运动学」，但镜像和 `index.json` 里都没有这一章 |

配套案例包（[00/03](<akai_fr_course/course/00.关于课程/03.配套资料下载.md>)，需登录）通过百度网盘分发，本文不记录分享链接和提取码：

| 案例包文件名 | Web Software | Python SDK | 对应官方 Gitee release tag |
| --- | --- | --- | --- |
| `法奥XMLRPC库(akai-fr-xmlrpc)案例-V20260606.zip` | v3.9.5 | v2.2.5 | `v2.2.5_robot_v3.9.5` |
| `法奥XMLRPC库(akai-fr-xmlrpc)案例-V20260520.zip` | v3.9.5 | v2.2.5 | `v2.2.5_robot_v3.9.5` |
| `法奥XMLRPC库(akai-fr-xmlrpc)案例-V20260421.zip`（页面标题写作 V20260424） | v3.9.4 | v2.2.4 | `v2.2.4_robot3.9.4` |

`akai_fr_xmlrpc` 的源码、`arm_jog_config.py`、`akai_transform`、示例 Notebook、轨迹样例
`data/joint_trajectory_8ms.txt`、8083 状态 GUI 脚本，以及厂商协议 xlsx/pdf 都在案例包里，**镜像中没有**。
本项目历史日志引用的是 `V20260421`（SDK 2.2.4 / Web 3.9.4）；采用哪一版，要看实机控制器的 Web 版本。实测：实验室 FR5 是 Web v3.9.4，入库的是 V20260424（下载到的文件名，课程页面写作 V20260421）。

厂商公开资料：文档首页 `https://fairino-doc-zhs.readthedocs.io/latest/`，Python SDK 手册在同站
`SDKManual/python_intro.html`，官方 SDK 仓库是 `gitee.com/fair-innovation/fairino-python-sdk`
（GitHub 镜像 `FAIR-INNOVATION/fairino-python-sdk`）。课程提醒：官方文档里导入库的写法有误；
API 调不通时，多半是控制器固件需要升级。

## 2. 硬件、网络与控制器维护

### 2.1 FR3C / FR5C 接线（[01/10](<akai_fr_course/course/01.机械臂基础使用/10.法奥FR3C接线说明.md>)、[01/03](<akai_fr_course/course/01.机械臂基础使用/03.机械臂选购指南与常见问题.md>)）

本项目的设备是 FR5（`FR5-V1-002(V6.0)`），控制箱外置。下面关于 C 型的内容，仅在换成 FR3C/FR5C 时适用。

- [ ] 全程断电接线，所有端子都不允许热插拔。
- [ ] C 型的控制器内置在本体里，用 48 V 直流供电，电源要自备。课程推荐明纬 `LRS-350-48`（48 V 7.3 A，350 W），并提醒注意假冒品。
- [ ] 电源线三根：`48V` 接 `+V`，`0V` 接 `-V`，`PE` 接开关电源交流输入侧的地线。交流电源线选国标 10 A，截面积 ≥ 0.75 mm²。
- [ ] 本体引出三根线：电源、网线（接 PC）、M12-A 12 pin。12 pin 上有 24 V 输出 ×1、可配置数字 IO ×5（每路只能选输入或输出）、可配置模拟 IO ×2、RS485 ×1（控制器侧 ModbusRTU）。不用的线要做绝缘处理。
- [ ] 控制器的 RS485 和 24 V 与末端板上的**相互独立**，两者不连通。
- [ ] 末端板与 FR3 相同：M12 5 pin 是 RS485，M12 8 pin 是 IO。自制航空插头时，按插头内部印的 PIN 号对线。
- [ ] C 型没有急停按钮和急停接口，也不能接示教器。J5 范围是 0°~355°；常规 FR3/FR5 的 J5 是 −175°~175°。
- [ ] 基座必须足够牢固之后才能上电（安装规范见厂商手册 3.4.1）。

### 2.2 网络配置（[01/04 Windows](<akai_fr_course/course/01.机械臂基础使用/04.法奥机械臂网络配置-Windows.md>)、[01/05 Ubuntu](<akai_fr_course/course/01.机械臂基础使用/05.法奥机械臂网络配置-Ubuntu.md>)）

| 项目 | 值 |
| --- | --- |
| 控制器默认 IP | `192.168.58.2`（急停按钮盒上的网口，即网卡 1，默认用于 Web APP） |
| 控制箱网口 | 网卡 0，默认 `192.168.57.2`，用于 Web Recovery（降级/重置）；可以在 Web APP 里把 Web APP 改到网卡 0 |
| PC 地址 | 静态 `192.168.58.10/24`（最后一段不能是 2），网关留空，DNS 自动 |
| 连通检查 | `ping 192.168.58.2`；浏览器打开 `http://192.168.58.2` 进入 Web APP |
| 链路 | 用 PC 主板自带的有线网卡直连；伺服模式下不要用 USB 网卡、无线或路由器桥接 |
| 双工 | 课程要求把 PC 网卡固定为 **100 Mbps 半双工**。控制器网卡最高 100 Mbps，自动协商出的全双工被认为不稳定 |

Ubuntu 检查清单：
- [ ] 在 IPv4 设置里选手动，填上面的地址，然后断开再重连有线连接，配置才会生效。
- [ ] 临时设置：`sudo ethtool -s <网卡> speed 100 duplex half autoneg off`；用 `sudo ethtool <网卡>` 确认显示 `Duplex: Half`。
- [ ] 重启后设置会丢失。课程的做法是写一个脚本（循环等待网卡出现，然后执行 ethtool）加一个 `Type=oneshot` 的 systemd 服务，开机执行。

Windows 检查清单：
- [ ] 适配器属性 → IPv4，填静态地址；网卡「高级」里把「速度和双工」设为 100 Mbps 半双工（每改一项点一次确定）。
- [ ] 可选项：减小收发缓冲区，中断裁决设为「最小」，关闭流控、节能以太网（EEE）、超低功耗和系统闲时节能；巨帧设为 9000（课程说与控制器网卡一致）；电源计划选高性能。
- [ ] 防火墙：只有一块网卡时可以直接关闭；多网卡时为远程地址 `192.168.58.2` 各建一条入站、一条出站的「允许所有端口」规则（专用网络）。
- [ ] 多网卡时，把直连网卡的接口跃点数设为 10，其他网卡设得更大（例如 20）。全部改完后重启。

### 2.3 端口一览

| 端口 | 方向 | 用途 | 出处 |
| --- | --- | --- | --- |
| 80（HTTP） | PC→控制器 | Web APP | 课程 01/04、01/05 |
| 8080 | PC 作为 TCP 客户端 | 字符串控制指令协议 | 课程第 10 章 |
| 8083 | 控制器主动推送 | 二进制状态反馈，周期在维护模式里设置 | 课程第 9 章 |
| 20004 | 控制器→SDK | `akai_fr_xmlrpc` 状态缓冲线程使用的状态端口（课程只在介绍里提到） | 课程 00/01 |
| 20005 | 控制器作为服务端 | CNDE 二进制状态订阅，周期 8–1000 ms | 课程第 13 章 |
| 502 | 双向 | ModbusTCP（机械臂做从站，或做主站去连 PC 上的 502） | 课程第 11 章 |
| 20003 / 20007 | — | XMLRPC 和 UDP（`cmdType=1`）通道的端口号，**课程未给出**；这两个数字来自本仓库已有的官方 SDK 调研 | [实机控制依赖与配置说明](实机控制依赖与配置说明.md) |

### 2.4 激活（[01/06](<akai_fr_course/course/01.机械臂基础使用/06.机械臂激活.md>)）

- [ ] 先检查外观有无磕碰；有异常时不要激活，直接联系卖家换货。
- [ ] 激活用的是**控制箱上的序列号**，不是本体铭牌上的 SN。两者配对使用；C 型的控制器序列号印在出厂检测报告上。
- [ ] PC 设为 `192.168.58.10/24`，浏览器打开 `192.168.58.2`，输入控制器序列号，然后**断电重启**，再登录 Web APP。
- [ ] 激活不可逆。如果不激活就能直接进入 Web APP，说明这台机器被用过。
- [ ] 维护模式里能查到激活日期。控制器日志可以导出为压缩包，日志不可删除，可以用来核实这台机器的使用历史。

### 2.5 修改控制器 IP（[01/07](<akai_fr_course/course/01.机械臂基础使用/07.配置运动控制器的IP地址.md>)）

入口在 Web APP `系统设置 / 通用设置`。课程建议非必要不改，改了容易忘。同一页面可以切换 Web APP 使用哪块网卡，以及打开「示教器启用」。

### 2.6 软件升级（[01/08](<akai_fr_course/course/01.机械臂基础使用/08.机械臂软件升级.md>)）

- [ ] 查看 Web 版本：3.9.0 之前在 `系统设置 / 关于`，3.9.0 之后入口有变化，仍在「关于」页。
- [ ] 在官方 Python SDK 的 Gitee release 页面核对 SDK 与 Web 版本的对应关系。版本不匹配时，通信协议可能不兼容。
- [ ] 下载软件包时先区分控制器硬件后缀 `QX` 或 `LA`（一般是 QX），选错会导致升级失败。解压后得到 `software.tar.gz` 再上传。
- [ ] **不能跨版本直接升级**，必须依次经过关键版本：3.7.8 → 3.8.0 → 3.8.4 → 3.8.7 → 3.9.0 → 3.9.5。升级前先咨询法奥技术支持。
- [ ] 每升一级都要断电重启。关节电机固件一般不需要升级；确需升级时依次执行进入 boot → 选关节 → 上传，J1–J6 都做完后断电重启。

### 2.7 维护模式（[01/09](<akai_fr_course/course/01.机械臂基础使用/09.机械臂维护模式.md>)）

入口是 `系统设置 / 维护模式`，分两级口令（见镜像）。课程反复强调：没有把握就不要改，先问技术支持。

| 级别 | 可配置项 |
| --- | --- |
| 普通维护 | 机器人状态反馈采样周期（8083）、TCP 速度/加速度、关节加速度、动力学版本、上电是否使能、关节使能与零点矫正 |
| 工厂维护 | 运动到打包姿态、DH 补偿参数文件的导出/导入、单关节零点设定 |

### 2.8 关节零点（[12/01 456 轴](<akai_fr_course/course/12.机械臂关节零点与DH补偿值配置/01.机械臂关节零点配置-456轴.md>)、[12/02 123 轴](<akai_fr_course/course/12.机械臂关节零点与DH补偿值配置/02.机械臂关节零点配置-123轴.md>)）

前提是已有几何标定得到的关节偏移量（课程案例包里的 `joint_offset_deg.txt`）。目标零点取「偏移量的相反数」。

- [ ] 尽量拆掉末端工具；工具不方便拆时，逐轴设定零点。
- [ ] 在 `初始设置 / 关节 / 软限位` 点击「恢复」，先恢复出厂软限位。
- [ ] 速度先设很低（课程用 `SetSpeed(5)`）；工具号用 `GetActualTCPNum()` 读回的当前值。
- [ ] 456 轴：`MoveJ` 到 `[0,-90,90,z4,z5,z6]`，等机械臂静止后用 `GetActualJointPosDegree()` 确认，误差在 0.01° 以内算正常。**不要重复执行**（课程说重复执行误差会变大）。
- [ ] 123 轴：先到过渡姿态 `[0,-90,90,-180,0,0]`，再到 `[z1,z2,z3,-180,0,0]`。J1 默认补偿为 0，可以手动转到机械刻度对齐的位置。
- [ ] 进入工厂维护 → 零点矫正 → 先「去使能」 → 选「单关节矫正」，对 J4、J5、J6（或 J1、J2、J3）**逐个**点「零点设定」 → 断电重启。
- 课程提示：高精度激光标定版**不补偿关节零点**，只靠刻度线对齐，可能残留最多约 0.15° 的偏差。

### 2.9 DH 补偿（[12/03](<akai_fr_course/course/12.机械臂关节零点与DH补偿值配置/03.机械臂DH补偿参数设置.md>)）

- [ ] `GetDHCompensation()` 返回 `(err, [6 个值])`，课程没有说明这 6 个值分别对应哪个参数。
- [ ] 生成 `dhpara.config`（INI 格式：`[QBOT]` 段写 `VERSION`，`[DH_PARAM]` 段写 `DH_DELTA_D1..D6`、`A1..A6`、`SITA1..6`、`ALPHA1..6`、`BETA1..6`）。课程只填了 D1、A2、A3、D4、D5、D6 这几项连杆补偿（单位 mm），其余为 0。
- [ ] 工厂维护 → `DH参数操作` → 导入，**导入前先导出备份**（激光标定版尤其要备份） → 等提示成功后断电重启。
- [ ] 用 ROS 时，还要同步修改 `kinematic.yaml` 和 `fr_dh_compensation.xacro`，并重新编译；只用 Python SDK 时不需要。

## 3. SDK 安装与对象生命周期

### 3.1 安装（[00/05](<akai_fr_course/course/00.关于课程/05.安装akai_fr_xmlrpc.md>)）

在案例包的 `akai_fr_xmlrpc` 源码目录里执行 `python -m pip install .`。课程给出的写法：Ubuntu 20.04 用 `sudo`，Ubuntu 24.04 加
`--break-system-packages`。本项目用 conda 环境，在已激活的环境里直接 `python -m pip install .` 即可，不需要 `sudo`（这是本笔记的建议，不是课程原话）。
也可以不装 `akai_fr_xmlrpc`，把官方 `Robot.py` 复制到脚本旁边，用 `from Robot import RPC as AkaiFrXmlRPC` 导入，课程示例里都保留了这行注释。

### 3.2 版本核对（[02/02](<akai_fr_course/course/02.机械臂基础运动控制/02.查询软件版本.md>)）

| 调用 | 返回 |
| --- | --- |
| `GetSoftwareVersion()` | `(err, robot_model, web_version, controller_version)`，例如 `FR3-V1-001(V6.0)`、`v3.9.4`、`V3.9.22-QX` |
| `GetSDKVersion()` | `(err, (sdk_version, target_web_version))`，例如 `SDK:V2.2.4`、`Robot:V3.9.4` |
| `GetRobotSN()` | `(err, sn)` |

SDK 版本和 Web 版本**必须匹配**。判断 C 型机时，课程用 `robot_model == "FR3(C)"`；FR5C 的型号串课程没有给出。

### 3.3 生命周期（[02/01](<akai_fr_course/course/02.机械臂基础运动控制/01.创建机械臂对象.md>)、[00/01](<akai_fr_course/course/00.关于课程/01.课程介绍.md>)）

```python
arm = AkaiFrXmlRPC(ip="192.168.58.2")      # 示例里也有直接传位置参数的写法 AkaiFrXmlRPC("192.168.58.2")
err, ip = arm.GetControllerIP()            # 只读，确认连上的是哪台控制器
err, com = arm.GetSDKComState()            # com == 0 表示通信正常
arm.CloseRPC()                             # 打印 "AkaiFrXmlRPC connection closed."，返回 0
```

- 课程介绍里说 `akai_fr_xmlrpc` 相比 `Robot.py` 做了这些改进：用 Mixin 拆成 20 多个模块、461 个以上方法；类变量改成实例变量，多实例之间状态不会互相污染；完善了 `close()`，支持 `with` 上下文管理器；超时自动重连。
- 构造函数除 `ip` 外还有哪些参数，`with` 的具体写法，重连的超时和次数，**课程都没有给出**，要到案例包源码里查。
- 本项目脚本统一在 `finally` 里调用 `CloseRPC()`，和课程写法一致。

### 3.4 20004 状态缓冲与重连（仅课程介绍提及）

- 状态缓冲区更新线程是可选的，通过 20004 端口接收状态。SDK 会检测 20004 是否已被占用并给出提示。
- 缓冲区有约 32 ms 的过期检测，超过时效视为过期；读缓冲失败时自动退回到 XMLRPC 请求。
- 推论（未经实测）：同一台 PC 上同时开多个 SDK 实例并都启用状态线程，可能会争用 20004。课程没有说明如何关闭这个线程。

## 4. API 索引（按课程章节）

### 4.0 通用约定

- 返回值：只设置的方法返回 `err`；查询方法返回 `(err, data...)`，`err == 0` 表示成功。
- 单位：关节角为 °，位置为 mm，姿态是 RPY（°），负载质量为 kg，质心为 mm，速度和加速度一般为 %。
- **速度相乘**：`SetSpeed(g)` 设置全局速度 g%；运动指令里的 `vel`、`acc` 是相对全局值的百分比，例如全局 30、`vel=50`，实际为 15%。`vel=0` 表示直接使用全局速度。100% 对应的平移速度由 `GetDefaultTransVel()` 查询（课程示例为 1000 mm/s）。
- **工具号一致**：运动指令传入的 `tool`，必须和 Web APP 当前的工具号一致。工具号 0 固定表示法兰（TCP 只能是全 0），自定义工具不要用 0。
- **阻塞方式**：`blendT=-1` 或 `blendR=-1` 时阻塞，直到运动到位；取 >0 的值时非阻塞，指令进入控制器的运动队列。所以连续多段运动时，最后一段要用阻塞方式。
- 课程示例的位姿都是针对作者那台 FR3 的，换机器后不能直接照搬；先拖到安全位置，读出位姿，再填进代码。

### 4.1 第 2 章 基础运动控制

| 篇 | 方法与参数 | 返回、单位与注意事项 |
| --- | --- | --- |
| [02/03 使能](<akai_fr_course/course/02.机械臂基础运动控制/03.机械臂使能控制.md>) | `RobotEnable(0/1)`：下使能/上使能 | 返回 `err`；课程示例在下使能和上使能之间等了 5 s |
| [02/04 速度](<akai_fr_course/course/02.机械臂基础运动控制/04.全局速度与加速度设定.md>) | `SetSpeed(%)`，`SetOaccScale(%)`，`GetDefaultTransVel()` | 全局速度会显示在 Web APP 右上角；`GetDefaultTransVel()` 返回 mm/s |
| [02/05 工具坐标](<akai_fr_course/course/02.机械臂基础运动控制/05.设置工具坐标系.md>) | `SetToolCoord(id, tcp[6], type, install, tool_id, load_num)`：`type` 0=工具，1=传感器；`install` 0=末端，1=外部 | 调用后 `GetActualTCPNum()` 读回 id；另有 `GetToolCoordWithID(id)` 和 `GetCurToolCoord()`，都返回 `(err, [x,y,z,rx,ry,rz])` |
| [02/06 关节](<akai_fr_course/course/02.机械臂基础运动控制/06.关节角度查询与设定.md>) | `GetActualJointPosDegree()`；`MoveJ(joint_pos, tool, user, desc_pos, vel=20, acc=0, ovl=100, exaxis_pos, blendT=-1, offset_flag=0, offset_pos)` | 角度单位 °；`blendT` 取值 0–500 时为平滑过渡（非阻塞），数值越大越快，但轨迹偏差也越大；`offset_flag` 0=不偏移，1=基/工件坐标系下偏移，2=工具坐标系下偏移 |
| [02/07 工具位姿](<akai_fr_course/course/02.机械臂基础运动控制/07.工具姿态查询与设定.md>) | `GetActualTCPPose()`，`GetActualToolFlangePose()`，`MoveCart(pose, tool, user, vel=)`，`WaitMs(ms)` | TCP 和法兰位姿都在基坐标系下，单位 mm/°；`MoveCart` 是关节空间点到点运动到笛卡尔目标，**不能做 offset**，跨度大、`MoveL` 走不通时用它 |
| [02/08 直线](<akai_fr_course/course/02.机械臂基础运动控制/08.空间直线插值运动.md>) | `MoveL(desc_pos, tool, user, joint_pos, vel=20, acc=0, ovl=100, blendR=-1, blendMode=0, exaxis_pos, search=0, offset_flag, offset_pos, oacc=100, config=-1, velAccParamMode=0, overSpeedStrategy=0, speedPercent=10)` | `velAccParamMode=1` 时，`ovl` 表示线速度（mm/s），`oacc` 表示线加速度（mm/s²），此时要求 `ovl ≤ 1000 × 全局% × vel%`；`blendR` 0–1000 mm；`blendMode` 0=内切，1=角点；`config` −1 表示参考当前关节求逆解，0–7 指定构型；`overSpeedStrategy` 0 关闭，1 标准，2 超速报错停止，3 自适应降速。整条路径都必须在工作空间内 |
| [02/09 圆弧](<akai_fr_course/course/02.机械臂基础运动控制/09.空间圆弧运动.md>) | `MoveC(p_pose, tool_p, user_p, t_pose, tool_t, user_t, …, vel_p, acc_p, vel_t, acc_t, ovl, blendR, oacc, config, velAccParamMode)` | 先给中间点 p，再给终点 t；物理速度超过上限时报错 **182** |
| [02/10 整圆](<akai_fr_course/course/02.机械臂基础运动控制/10.空间整圆运动 .md>) | `Circle(...)`，参数与 `MoveC` 类似，`acc_p` 和 `acc_t` 默认为 0，只有一组 `offset_flag/offset_pos` | 终点就是起点；`ovl` 超限同样报 182 |
| [02/11 负载](<akai_fr_course/course/02.机械臂基础运动控制/11.负载配置.md>) | `SetLoadWeight(load_id, kg)`，`SetLoadCoord(x, y, z)`（mm，相对法兰） | 课程建议在 Web APP `初始设置/基础/负载/末端` 配置；用 SDK 设置后，课程作者在界面上没看到数值变化 |
| [02/12 软限位](<akai_fr_course/course/02.机械臂基础运动控制/12.关节角度软限位查询与设定.md>) | `GetJointSoftLimitDeg()` 返回 12 个值，按 `[min1,max1,…,min6,max6]` 交错排列；`SetLimitNegative([6])`，`SetLimitPositive([6])` | Web APP 里的「关节限位保护」开关不起作用，软限位始终生效。课程建议收窄软限位，只保留常规构型，减少多解。FR 常规机型的推荐范围：J1 ±175，J2 −160~0，J3 0~150，J4 −220~85，J5 −175~−5，J6 ±175；C 型的 J5 为 185~355 |
| [02/13 正逆解](<akai_fr_course/course/02.机械臂基础运动控制/13.机械臂正逆向运动学.md>) | `GetForwardKin(joints)`；`GetInverseKinHasSolution(type, pose, ref_joints)`；`GetInverseKinRef(type, pose, ref_joints)`；`GetInverseKin(type, pose, config=-1)` | `type` 0=绝对位姿（基坐标系），1=相对位姿（基坐标系），2=相对位姿（工具坐标系）；正解算出的位姿应与 `GetActualTCPPose()` 一致，可以用来校核本项目的理论正解 |
| [02/14 关节伺服](<akai_fr_course/course/02.机械臂基础运动控制/14.执行关节轨迹-关节伺服位置控制.md>) | `ServoMoveStart(cmdType)`，循环调用 `ServoJ(joint_deg, axis_pos[4], cmdT=0.008, id=n, cmdType=)`，最后 `ServoMoveEnd(cmdType)` | `cmdType` 0=XML-RPC，1=UDP 透传（实时性更好）；`cmdT` 的单位是秒（代码注释写成了 ms），8 ms 一个点；`id` 逐点递增。先用 `MoveJ` 移到轨迹第一个点，再进入伺服；课程示例里全局速度设为 30 |
| [02/15 笛卡尔伺服](<akai_fr_course/course/02.机械臂基础运动控制/15.执行笛卡尔轨迹-笛卡尔伺服位置控制.md>) | `ServoCart(mode, pose, exaxis=, cmdT=, cmdType=0)`，`mode` 的取值同上面的 `type` | 法奥尚未实现 `ServoCart` 的 UDP 通道，只能用 `cmdType=0`；先用 `MoveCart` 移到起点 |
| [02/16 暂停恢复](<akai_fr_course/course/02.机械臂基础运动控制/16.动作暂停与恢复.md>) | `PauseMotion()`，`ResumeMotion()` | 也可以在 `基础/IO设置/DI` 把 CI0 配成「暂停/恢复」，接物理按钮（断电接线）。用普通按钮时，松开就恢复；用自锁按钮时，第一次按暂停、第二次按恢复 |

### 4.2 第 3 章 JOG 点动（[03/01](<akai_fr_course/course/03.机械臂点动JOG/01.机械臂点动(JOG)-关节控制.md>)、[03/02](<akai_fr_course/course/03.机械臂点动JOG/02.机械臂点动(JOG)-机械臂基坐标系.md>)、[03/03](<akai_fr_course/course/03.机械臂点动JOG/03.机械臂点动(JOG)-工具坐标系.md>)）

- `StartJOG(ref, axis, dir, max_dis, vel=, acc=)`：`ref` 取 `JOG_JOINT`、`JOG_BASE` 或 `JOG_TOOL`；`axis` 取 `JOG_JOINT1..6`，或 `JOG_X/Y/Z/ROLL/PITCH/YAW`；`dir` 取 `JOG_DIR_POSI` 或 `JOG_DIR_NEGI`；`max_dis` 是单次最大位移（° 或 mm）。这些常量定义在案例包的 `arm_jog_config.py` 里，**课程没有给出数值**。
- 这个调用是非阻塞的；上一次点动还在运动时，新发的运动指令（包括 `StartJOG`）会被丢弃。
- 停止有两种：`StopJOG(ref)` 减速停止，`ImmStopJOG()` 立即停止。点动已经结束时再调用停止，会返回 **−1**。
- 方向参考（课程的 FR3 实测）：J1 正方向是逆时针，J2 正方向是向下；基坐标系下 +X 向后，+Z 向上。

### 4.3 第 4 章 TCP 标定（[04/01](<akai_fr_course/course/04.机械臂TCP标定/01.工具TCP标定-四点法.md>)、[04/02](<akai_fr_course/course/04.机械臂TCP标定/02.工具TCF标定-六点法.md>)）

- 标定前先把工具号 0 设成全零 TCP，以法兰为参考。
- 四点法：用 4 个差别尽量大的姿态，让工具尖端触碰同一个固定尖点，每个姿态调用一次 `SetTcp4RefPoint(i)`；最后 `ComputeTcp4()` 返回 `(err, [x,y,z,0,0,0])`。这个方法只标定位置。
- 六点法：前 4 个点同四点法（第 4 点要求工具 Z 轴垂直于桌面）；第 5 点从第 4 点沿工具 X 方向平移，第 6 点从第 4 点沿工具 Z 方向平移，每点调用 `SetToolPoint(i)`；最后 `ComputeTool()` 返回 `(err, tcf)`，**数据异常时直接返回整数 25**。第 5、6 点要用 Web APP 平移来保证正交，手拖不行。回到第 4 点前，先把末端抬到上方，避免撞到尖点。
- 得到结果后，用 `SetToolCoord(1, tcp, 0, 0, 1, 0)` 写入工具 1。夹爪类精度要求不高的工具，可以直接手填 TCP，不必标定。

### 4.4 第 5 章 夹爪（[05/01](<akai_fr_course/course/05.外设-夹爪/01.夹爪控制.md>)、[05/02](<akai_fr_course/course/05.外设-夹爪/02.夹爪搬运案例.md>)、[05/03](<akai_fr_course/course/05.外设-夹爪/03.使用自定义夹爪协议-乐白.md>)、[05/04](<akai_fr_course/course/05.外设-夹爪/04.编写自定义夹爪协议LUA脚本.md>)、[05/05](<akai_fr_course/course/05.外设-夹爪/05.夹爪航空插头制作-乐白.md>)）

| 方法 | 含义 |
| --- | --- |
| `GetGripperConfig()` | 返回 `(err, [number, company_id, device, softversion])`。不知道某款夹爪的厂商和型号编码时，先在 Web APP 里配好，再用它查 |
| `SetGripperConfig(company, device, softversion=0, bus=0)` | 钧舵为 `company=6`；EPG 和 RG 共用协议，`device=0`；ERG 为 `device=1` |
| `ActGripper(index, 0/1)` | 0=复位，1=激活；`GetGripperActivateStatus()` 返回 `(err, index, action)` |
| `GetGripperCurPosition/CurSpeed/CurCurrent()` | 返回 `(err, fault, %)` |
| `GetGripperTemp()` / `GetGripperVoltage()` | 返回 `(err, fault, ℃)` 和 `(err, fault, 0.1 V)` |
| `GetGripperMotionDone()` | 返回 `(err, [fault, status])` |
| `MoveGripper(index, pos%, vel%, force%, maxtime_ms≤30000, block, type, rotNum, rotVel, rotTorque)` | `block` 0=阻塞，1=非阻塞；`type` 0=平行夹爪，1=旋转夹爪 |

- 接线前断电。钧舵自带插头的线序和法奥末端 M12 5 pin **不一样**，必须用转接线，不能直插。
- 使用法奥内置已适配的夹爪时，要关掉「末端协议启用」；使用自定义 Lua 末端协议（如乐白）时保持开启，并且不能再用 `SetGripperConfig` 配型号。
- 自定义末端协议的流程：上传 `AXLE_LUA_End_*.lua` → 机械臂去使能 → 应用 → 断电重启 → 配置通讯参数 → 打开末端协议 → 填设备 ID → 依次点配置、激活。脚本里**不要写注释**（中文注释可能导致解析失败）。
- Lua 侧的接口：用 `GetGripCmd()` 取指令，用 `EndTxGripData` / `EndRxGripData` 收发 RTU 帧，用 `CrcValue` 算 CRC，用 `GripStateBack` 回报状态。法奥的功能码：0x02 初始化，0x03/04/05 设置位置/速度/力矩（%），0x07 读状态（0 未使能、1 运动中、2 到位或夹住），0x08 读初始化状态，0x0A/0B/0C 读位置/速度/力矩。阻塞式指令会一直等到状态变成 0x02。
- 乐白夹爪接法奥 5 pin 的对应关系：24 V 接 3，GND 接 5，485-A 接 1，485-B 接 2。

### 4.5 第 7 章 IO（[07/01](<akai_fr_course/course/07.IO读取与控制/01.工具数字量输出.md>)–[07/08](<akai_fr_course/course/07.IO读取与控制/08.控制箱模拟量输入.md>)）

| 对象 | 写 | 读 / 等待 | 编号与单位 |
| --- | --- | --- | --- |
| 末端 DO | `SetToolDO(id, status, smooth=0, block=0)` | `GetToolDO()` 返回位掩码 | id 0–1 |
| 末端 DI | — | `GetToolDI(id, block)`；`WaitToolDI(id, status, maxtime_ms, opt)` | `opt` 0=超时报错停止，1=忽略超时继续，2=一直等 |
| 末端按钮 | — | `GetAxlePointRecordBtnState()` | 0 表示按下，1 表示松开 |
| 末端 AO / AI | `SetToolAO(id, %, block)` | `GetToolAI(id, block)` | 0–100% 对应 0–20 mA 或 0–10 V |
| 控制箱 DO | `SetDO(id, status, smooth, block)` | `GetDO()` 返回 `(err, [h, l])` | id 0–7 为 DO0–7，8–15 为 CO0–7；l 的 bit0–7 对应 DO0–7，h 的 bit0–7 对应 CO0–7 |
| 控制箱 DI | — | `GetDI(id, block)`；`WaitDI(id, status, maxtime, opt)` | id 0–7 为 DI0–7，8–15 为 CI0–7；CI 可以配置特殊功能 |
| 控制箱 AO / AI | `SetAO(id, %, block)` | `GetAI(id, block)` | 同末端 |

接线：负载正极接 `E-24V`，负极接 DO 端子（负载额定电压须为 24 V）；开关接在 DI 与 `E-0V` 之间。
在 `初始设置/基础/I/O设置` 可以设置高/低电平有效，以及上电期间 DO 的输出状态。

### 4.6 第 8 章 轨迹录制与复现（[08/01](<akai_fr_course/course/08.轨迹录制与复现/01.轨迹录制.md>)–[08/04](<akai_fr_course/course/08.轨迹录制与复现/04.轨迹文件上传.md>)）

- 录制：`DragTeachSwitch(1)` 进入拖动模式 → `SetTPDParam(name, period_ms)` → `SetTPDStart(name, period_ms)` → 拖动机械臂 → `SetWebTPDStop()` → `DragTeachSwitch(0)`。课程示例的录制周期是 2 ms。删除轨迹用 `SetTPDDelete(name)`。用 Web APP 的 TPD 按钮录制更方便，还可以掐头去尾。
- 复现：`LoadTPD(name)` → `GetTPDStartPose(name)` → 用当前工具号和工件号（`GetActualTCPNum()`、`GetActualWObjNum()`）`MoveCart` 到起点（**必须先到起点**）→ `SetTrajectoryJSpeed(%)` → `MoveTPD(name, blend, ovl)`。这一步是**非阻塞**的，需要轮询 `GetRobotMotionDone()`，返回 `(err, 0/1)`。复现速度受全局速度约束。
- 文件格式：首行是「点数, 类型(1=关节), 周期 ms, 工具号, DI 配置, DO 配置」；之后每行是 6 个关节角 + 6 个位姿量 + 关节构型 + 控制箱 DI + 末端 DI。
- 上传与备份：`TrajectoryJUpLoad(本地绝对路径)`；或在 Web APP `辅助应用/工具应用/数据备份` 下载 `fr_user_data.tar.gz`，修改后重新打包上传。
- 课程代码里注释掉了 `Mode(state)`：0=自动，1=手动。

## 5. 力与力矩

### 5.1 哪些需要六维力传感器

| 数据或功能 | 来源 | 是否需要外装六维力传感器 |
| --- | --- | --- |
| 关节力矩 `jt_cur_tor` | 8083 状态帧（`AkaiFrStatus().status.joint_torques`）；CNDE `ActualJointTorque` | **不需要**，由机械臂自身上报 |
| 关节驱动器力矩、指令力矩、指令/实际电流、驱动器温度 | CNDE：`JointDriverTorque`、`TargetJointTorque`(`jt_tgt_tor`)、`TargetJointCurrent`、`ActualJointCurrent`、`JointDriverTemperature` | 不需要（只能通过 CNDE 获取） |
| 碰撞状态、碰撞等级 | CNDE：`CollisionState`、`CollisionLevel`（UINT8×6） | 不需要；**设置碰撞等级的 API 课程未覆盖** |
| 末端负载质量和质心 | `SetLoadWeight` / `SetLoadCoord`；8083 的 `load_weight` / `load_cog` | 不需要 |
| 末端力 `ActualTCPForce` | CNDE 字段，表中注为「末端力矩」 | **课程没有说明**它是由关节力矩估算的，还是来自传感器；未验证前不要当作外力测量值 |
| 六维力和力矩 | `FT_GetForceTorqueRCS()`、`FT_GetForceTorqueOrigin()`；8083 的 `force_sensor`；CNDE 的 `FtSensorData` / `FtSensorRawData` | **需要**；传感器未激活时 8083 读到全 0 |
| 力控、柔顺、插入、螺旋搜孔、碰撞守护、传感器辅助拖动 | `FT_*` 系列 | **需要** |

**课程没有给出用 XMLRPC 读取关节力矩的方法**（例如 `GetJointTorques`）。本仓库
[FR5实机物理量手册](FR5实机物理量手册.md) 3.1 节记录了 `GetJointTorques()` 和 8083 力矩之间正好 1000 倍的缩放（2026-12-17 实测），见 7.3 节。

### 5.2 传感器配置、零点与负载辨识（[06/01](<akai_fr_course/course/06.外设-六维力传感器/01.六维力传感器-零点校准与负载辨识-WebApp.md>)、[06/03](<akai_fr_course/course/06.外设-六维力传感器/03.六维力传感器配置与数据读取.md>)、[06/04](<akai_fr_course/course/06.外设-六维力传感器/04.六维力传感器零点校准与负载辨识.md>)）

- [ ] 断电安装。先把 J6 转到 0°，让传感器出线和法奥末端出线对齐。最初只装传感器，不装工具。
- [ ] 安装工具时，螺丝不能太长，不能顶到传感器的应变片区域，否则读数异常，严重时传感器报废。
- [ ] 配置传感器：`FT_SetConfig(company=24, device=0, softversion=0, bus=0)`，对应鑫精诚 XJC-6F-D82（兼容坤维协议）、挂在末端 1 号口；也可在 Web APP 里选型号。配置后传感器处于复位状态，要调用 `FT_Activate(1)` 激活（`FT_Activate(0)` 为复位）。
- [ ] 零点：`MoveJ` 到 `[0,-90,90,-90,-90,0]`，使法兰 Z 轴竖直向下 → 负载清零（`SetForceSensorPayload(0)`、`SetForceSensorPayloadCog(0,0,0)`）→ 依次 复位/激活 → `FT_SetZero(0)` 去除零点 → `FT_SetZero(1)` 零点矫正。完成后 `FT_GetForceTorqueRCS()` 应接近 0。
- [ ] 传感器坐标系：`FT_SetRCS(ref, coord)`，`ref` 0=工具坐标系，1=基坐标系；鑫精诚只沿 Z 方向偏移传感器厚度 28 mm。Web APP 里还要建一个「传感器」类型的工具坐标（课程用的是 2 号）。
- [ ] 负载辨识（工具装上之后）：质量在 Z 轴朝下的姿态测，调用 `FT_PdIdenRecord(sensor_id)` 记录，`FT_PdIdenCompute()` 返回 kg；质心在 J5 取 −135°、−90°、−45° 三个姿态，分别调用 `FT_PdCogIdenRecord(sensor_id, 1..3)`，再用 `FT_PdCogIdenCompute()` 得到 `[x,y,z]` mm；结果写回 `SetForceSensorPayload` 和 `SetForceSensorPayloadCog`，可用 `Get…` 读回核对。**每换一次工具都要重新辨识。**
- 读数单位：力为 N，力矩为 N·m（力控参数注释写的是「N 或 Nm」，Web APP 曲线标的是 `fzRcs(N)`）。`…RCS` 是参考坐标系下、扣除零点和负载后的值，`…Origin` 是原始值。

### 5.3 力控模式（[06/05](<akai_fr_course/course/06.外设-六维力传感器/05.力控-恒力控制.md>)–[06/08](<akai_fr_course/course/06.外设-六维力传感器/08.力控-碰撞守护.md>)）

| 方法 | 参数要点 | 注意事项 |
| --- | --- | --- |
| `FT_Control(flag, sensor_id, select[6], ft[6], pid[6], adj_sign, ILC_sign, max_dis, max_ang)` | `flag` 1 开、0 关；`select` 指定哪些方向生效；`ft` 为目标力（N 或 N·m）；`pid` 为力和力矩的 PID；`ILC_sign` 0 停止、1 训练、2 实操；`max_dis` 单位 mm，`max_ang` 单位 ° | 恒力控制要包在 `MoveL` 外面；PID 要按接触面单独整定（课程用的值在 1e-3 量级）；表面涂油可以减小摩擦 |
| `FT_ComplianceStart(p, force)` / `FT_ComplianceStop()` | `p` 为柔顺系数，`force` 为开启阈值（N） | 课程作者在波形上**没有看到效果** |
| `FT_LinInsertion(rcs, force_threshold, max_distance, dir, lin_v=, lin_a=)` | `rcs` 0=工具坐标系，1=基坐标系；距离单位 mm，`lin_v` 单位 mm/s | 必须放在 `FT_Control` 开启和关闭之间；碰到刚性表面时速度要很低（课程用 1 mm/s）；结束后的延时不能省 |
| `FT_SpiralSearch(rcs, force_threshold, dr=, max_t_ms=, max_vel=)` | `dr` 为每圈半径增量（mm），`max_vel` 单位 mm/s | 阈值必须小于起始接触力，否则机械臂不动；速度过快会错过孔位 |
| `FT_Guard(flag, sensor_num, select, force_torque, max_thr, min_thr)` | 检测窗口为 (目标值 − min, 目标值 + max) | 触发后，普通运动和力控指令都会报错中断；有时要**断电重启**后才能手动把工具拖离接触面 |

课程里的传感器编号前后不一致：`FT_Control` 用的是 2，`FT_Guard` 和负载辨识用的是 1。实际使用前要在实机上确认。

## 6. 状态反馈与通信接口

### 6.1 8083 状态端口（[09/01](<akai_fr_course/course/09.机械臂状态反馈端口8083/01.机械臂状态反馈端口8083-VOFA调试.md>)–[09/04](<akai_fr_course/course/09.机械臂状态反馈端口8083/04.通过定时器自动更新状态信息.md>)）

- 启用：在维护模式里设置「机器人状态采样周期」，端口选 8083，周期课程可视化用 100 ms，控制场景可设 8 ms；**设置后重启控制器**。控制器是 TCP 服务端，主动推送；PC 连上就开始收数据。
- 帧格式（厂商协议表 V3.4.1）：帧头 `0x5A5A`（uint16）| 帧计数（uint8，0–255 循环）| 数据长度（uint16）| 数据 | 和校验（**uint16**，帧头到数据所有字节之和）。协议表的备注写着「更新周期 100 ms」。字节序表里没有写。
- 数据前段字段（厂商协议表）：`program_state` u8（1 停止、2 运行、3 暂停、4 拖动），`error_code` u8，`robot_mode` u8（0 自动、1 手动、2 拖动），`jt_cur_pos[6]` double **deg**，`tl_cur_pos[6]` double，单位 mm 和 deg，`toolNum` int，`jt_cur_tor[6]` double **N·m**，`program_name` char[20]，`prog_total_line`，`prog_cur_line`，`cl_dgt_output_h/l`，`tl_dgt_output_l`（只有 bit0–1 有效），后面是 DI 等字段（截图到此为止）。
- SDK 解析：调用 `AkaiFrStatus(period_ms=…)` 创建状态对象，`period_ms` 要和维护模式里设的周期一致；`update()` 收一帧，返回 bool；读值通过 `.status.<字段>`；`.frame_count` 是帧计数；结束时 `close()`。缓冲区可能残留旧帧，课程建议在读之前调用 `empty_cache()`；循环读取可以用 `threading.Timer`。课程**没有展示**怎么传入 IP。
- `.status` 上的字段：`robot_mode(_msg)`、`error_code(_msg)`、`program_state(_msg)`、`main_err_code`、`sub_err_code`、`joint_positions`、`joint_torques`、`tool_id`、`tool_coord`、`wobj_coord`、`extool_coord`、`exAxis_coord`、`tcp_position`、`load_weight`、`load_cog`、`program_name`、`program_all_line_num`、`program_cur_line`、`ctlbox_do[2]`、`ctlbox_di[2]`、`tool_do`、`tool_di`、`ctlbox_ai`、`ctlbox_ao`、`tool_ai`、`tool_ao`、`force_sensor_active`、`force_sensor`、`gripper_position`、`gripper_speed`、`gripper_current`、`gripper_tmp`、`gripper_voltage`、`weld_state`、`servo_*`、`exaxis_*`。
- 单位存在矛盾：课程打印时把 `joint_positions` 标成「(rad)」，但打印出的数值明显是度，厂商表也写 deg。力矩标的是 N·m，但示例数值达到几十到上百，见 7.3 节。

### 6.2 8080 字符串控制指令（[10/01](<akai_fr_course/course/10.机械臂控制指令端口8080/01.TCP通信-给机械臂发送控制指令.md>)）

- 帧格式：`/f/b III 帧号 III 指令类型ID III 数据长度 III 数据 III /b/f`（各字段之间以 `III` 分隔，实际帧里没有空格）。数据是「函数名(参数,逗号分隔)」，数据长度等于这个字符串的长度。应答的帧号和指令类型 ID 与请求相同，数据部分是逗号分隔的数值。
- 指令类型 ID 查厂商表 `FR示教器-控制器通讯指令协议V3.4.1-2022.11.17.xls`。例如 `GetActualTCPPose()` 对应 377，`MoveJ(...)` 对应 201；课程把 `GetForwardKin(...)` 也按 377 发送。
- 8080 上的 `MoveJ` 要同时给出关节目标和笛卡尔目标（课程先调正解算出位姿）。应答 `1` 表示成功，`0` 表示失败，**和 XMLRPC 的 0=成功正好相反**。出错时应答里带 `errcode`。
- 实测往返约 7 ms，XMLRPC 约 2 ms，课程认为这是控制器侧的问题。查询类指令的超时可以设短，运动类指令要设长（课程用 60 s）；发送前要清空接收缓冲。

### 6.3 CNDE 20005（[13/01](<akai_fr_course/course/13.CNDE协议通信20005端口/01.CNDE协议详细介绍.md>)、[13/02](<akai_fr_course/course/13.CNDE协议通信20005端口/02.CNDE通信使用案例.md>)）

- 协议：TCP，机器人是服务端，客户端订阅需要的字段，数据为小端序。帧格式：帧头 `0x5A5A`(2) | 帧计数(1) | 帧类型(1) | 数据长度(2) | 数据（≤4096 字节）| 帧尾 `0xA5A5`(2)。周期 8–1000 ms，默认 8 ms。
- 帧类型：0x00 输入配置，0x01 输出配置，0x02 开始输出，0x03 停止输出，0x04 输出数据，0x05 输入数据，0x06 消息，0x07 设置协议版本，0x08 获取版本。
- 课程没有提到需要在 Web APP 里开关什么，直接用 SDK 连接即可：

```python
cnde = AkaiFrCNDEClient(ip="192.168.58.2")
cnde.SetRobotRealtimeStateConfig([RobotStateEnum.RobotTime, RobotStateEnum.JointCurPos], period=8)
cnde.Start()   # 返回 0 表示成功；之后用 GetRobotState() 或 SetCallback(cb) 取数据，最后 Stop()、close()
```

- 其余方法：`AddRobotRealtimeState`、`DeleteRobotRealtimeState`、`SetRobotRealtimeStatePeriod`、`GetRobotRealtimeStateConfig`。`GetRobotState()` 返回 `RobotStatePkg`，还没有数据时返回 `None`。
- 课程给出的 v2.2.5 状态枚举共 133 项（序号 0–132），和本项目最相关的有：`RobotTime`（年、月、日、时、分、秒、毫秒）、`JointCurPos`、`ActualJointVel`(`actual_qd`)、`ActualJointAcc`(`actual_qdd`)、`TargetJointPos/Vel/Acc`、`ToolCurPos`、`FlangeCurPos`、`ActualTCPSpeed`(×6)、`ActualTCPCmpSpeed`(×2)、`TargetTCPPos/Speed`、`ActualJointTorque`、`TargetJointTorque`、`JointDriverTorque`、`ActualJointCurrent`、`ActualTCPForce`、`FtSensorData`、`FtSensorRawData`、`MotionDone`、`McQueueLen`、`RobotMode`、`ProgramState`、`RobotState`、`MainCode`、`SubCode`、`RbtEnableState`、`EmergencyStop`、`CollisionState`、`CollisionLevel`、`SafetyStop0/1State`、`OutSoftLimitError`、`StrangePosFlag`（奇异位姿）、`ServoJCmdNum`、`LastServoTarget`、`UdpCmdState`。枚举表**没有给出任何字段的单位**。

### 6.4 ModbusTCP（[11/01](<akai_fr_course/course/11.机械臂ModbusTCP通信/01.机械臂ModbusTCP-主站模式.md>)–[11/03](<akai_fr_course/course/11.机械臂ModbusTCP通信/03.ModbusTCP通信-机械臂从站寄存器读写实验.md>)）

- 入口：`示教程序 / 程序编程` 页面右上角的网络拓扑图标。
- 机械臂做主站：从站设为 PC `192.168.58.10:502`，从站号 1。Lua 里用 `ModbusMasterReadDO(从站名, 寄存器名, n)` 和 `ModbusMasterWriteDO(从站名, 寄存器名, n, {…})`。Web APP 里所谓的「DO」类型，实际是线圈。
- 机械臂做从站：地址 `192.168.58.2:502`，从站 ID 1，各类寄存器起始地址都是 100。

| 法奥名称 | Modbus 类型 | 机械臂权限 | 外部主站权限 | 编码 |
| --- | --- | --- | --- | --- |
| 通用 DI | 线圈 0x01 | 只读 | 读写 | bit |
| 通用 DO | 离散输入 0x02 | 读写 | 只读 | bit |
| 模拟输入 AI | 保持寄存器 | — | 读写 | AI0–15 为 uint16（地址 100 起），AI16–31 为 int16（地址 116 起），AI32 起为 float32，每个占 2 个寄存器、大端（地址 132 起） |
| 模拟输出 AO | 输入寄存器 | 写 | 只读 | 布局同 AI |

- 从站模式下，机械臂端不能把 DI 线圈清零，复位逻辑只能放在主站一侧。Lua 里用 `ModbusSlaveReadDI`、`ModbusSlaveWriteDO`，`RegisterVar` 可以把变量显示在程序信息栏。完整寄存器表在厂商手册 `协作机器人ModbusTCP通信用户手册 V1.0 2024.06.21` 的附录里，镜像中没有。
- 课程的 pymodbus 示例混用了 `unit=`、`slave=` 和位置参数，这几种写法分别对应不同的 pymodbus 版本，使用前先核对本机安装的版本。Modbus Slave 模拟器不授权时，每次只能连接 10 分钟。

### 6.5 ModbusRTU（[14/01](<akai_fr_course/course/14.机械臂ModbusRTU通信/01.ModbusRTU通信基础.md>)）

这篇讲的是通用 RTU 知识：功能码 01/02/03/04/05/06/0F/10，异常应答的功能码是原功能码最高位置 1，CRC-16 初值 0xFFFF、结果低字节在前，单次最多读 125 个、写 123 个寄存器。法奥上的实际用途是末端 RS485（夹爪 Lua 协议，见 4.4 节）和 C 型控制器的 RS485。**没有专门的 Python SDK 接口**。

### 6.6 遥测字段对照

| 量 | XMLRPC 查询 | 8083（`AkaiFrStatus`） | CNDE 20005 |
| --- | --- | --- | --- |
| 关节位置 | `GetActualJointPosDegree()`（°） | `joint_positions`（协议表为 deg） | `JointCurPos`，指令值 `TargetJointPos` |
| 关节速度 / 加速度 | 课程未覆盖 | 无 | `ActualJointVel` / `ActualJointAcc`，指令值 `TargetJointVel/Acc` |
| 关节力矩 / 电流 | 课程未覆盖 | `joint_torques`（标为 N·m） | `ActualJointTorque`、`JointDriverTorque`、`TargetJointTorque`、`Actual/TargetJointCurrent` |
| TCP 位姿 | `GetActualTCPPose()`（mm/°） | `tcp_position` | `ToolCurPos`，指令值 `TargetTCPPos` |
| 法兰位姿 | `GetActualToolFlangePose()` | 无 | `FlangeCurPos` |
| TCP 速度 | 课程未覆盖 | 无 | `ActualTCPSpeed`(×6)、`ActualTCPCmpSpeed`(×2)，指令值 `TargetTCPSpeed` |
| 六维力 | `FT_GetForceTorqueRCS/Origin()` | `force_sensor`、`force_sensor_active` | `FtSensorData`、`FtSensorRawData`、`FtSensorActive`、`ActualTCPForce` |
| 模式与程序状态 | — | `robot_mode`、`program_state` | `RobotMode`、`ProgramState`、`RobotState` |
| 故障码 | — | `error_code`、`main_err_code`、`sub_err_code` | `MainCode`、`SubCode`，以及各类报警位 |
| 使能、急停、碰撞 | — | 无 | `RbtEnableState`、`EmergencyStop`、`CollisionState`、`SafetyStop0/1State` |
| 到位与队列 | `GetRobotMotionDone()` | 无 | `MotionDone`、`McQueueLen` |
| 控制器时间戳 | — | 无 | `RobotTime`（ms 分辨率） |
| 工具号、负载 | `GetActualTCPNum()` | `tool_id`、`load_weight`、`load_cog` | `Tool`、`Load`、`LoadCog` |
| IO | `GetDI/GetDO/GetAI/...` | `ctlbox_*`、`tool_*` | `ClDgt*`、`TlDgt*`、`ClAnalog*` |

## 7. 错误码与常见问题

### 7.1 课程中出现过的返回码

| 码 | 出现场景 | 含义 |
| --- | --- | --- |
| 0 | 所有 XMLRPC 方法 | 成功 |
| −1 | `StopJOG`、`ImmStopJOG` | 点动已经结束，再发停止指令 |
| 25 | `ComputeTool()` | 六点法数据异常，需要重新标定；此时返回的是整数，不是元组 |
| 182 | `MoveC`、`Circle` 在 `velAccParamMode=1` 时 | `ovl` 超过 1000 mm/s × 全局% × vel%（`MoveL` 一节给出了同一上限，但没有写对应的错误码） |
| `com_state != 0` | `GetSDKComState()` | SDK 与控制器之间通信异常 |
| 8080 应答 `0` 或含 `errcode` | 8080 上的 `MoveJ` 等指令 | 执行失败（8080 用 1 表示成功） |
| 8083 `error_code`、`main/sub_err_code` | 状态帧 | 含义对照厂商 xlsx 的「4-错误码明细」工作表，镜像中没有这张表 |

本项目脚本把 `SetToolCoord` 和 `ServoMoveStart` 返回的 **14** 当作「已存在或已处于伺服状态」处理，见
`src/fr5lab/robot/arm.py` 的 `configure_tool`、`start_servo`。这个含义**课程没有给出**，需要用厂商错误码表核实。

### 7.2 常见问题与处理

- API 调不通：先核对 SDK 和 Web 版本是否匹配；不匹配时按 2.6 节逐级升级。升级失败多半是 QX 和 LA 选错了。
- 网络通信不稳：PC 网卡固定为 100 Mbps 半双工，使用主板网卡直连，关闭 EEE 和流控。
- 碰撞守护触发后无法恢复：断电重启控制器，再手动把工具拖离接触面。
- `SetLoadWeight` 和 `SetLoadCoord` 设置后 Web APP 不显示：课程认为界面不刷新；以 Web APP 里配置的值为准。
- `FT_GetConfig` 读回的厂商号是 23，而设置的是 24：课程认为是法奥这个接口的 bug。
- 多点 `MoveJ` 的 `vel` 和 `acc` 看起来不起作用：课程观察到速度似乎只受全局加速度约束，原因未说明。
- 自定义末端 Lua 脚本里含中文注释时可能解析失败；`.lua` 文件命名要符合 `AXLE_LUA_End_XXX.lua`。
- 零点和标定类操作「不要重复执行」，并且只能在低速下做。

### 7.3 单位与数值口径尚未解决的问题

- 关节角：8083 的协议表写 deg，课程正文却标成 rad（打印值是度），本项目旧的 `机械臂相关参数.md` 也曾写 rad（2026-12-17 已更正，2026-12-19 并入 [FR5实机物理量手册](FR5实机物理量手册.md)）。本项目已删除的脚本 `rebuild_actual_kinematics_from_bad_degrees.py`（git 历史可查）的注释明确说「旧脚本把已经是度的值又做了 `np.degrees()`」。**现有证据都指向 deg**。实测：8083、20004 和 `GetActualJointPosDegree()` 三者读数一致，单位是度。
- 关节力矩：课程 8083 示例的力矩是几十到上百（例如 J3 约 −173），CNDE 示例只有 0.01–0.12 量级，本项目文档还记录了 `GetJointTorques()` 与 8083 之间约 1000 倍的差异。两个示例的姿态和时间不同，不能直接拿来比。实机接入后，要在已知静止姿态下用重力矩估算来确定真实单位。实测：20004 `jt_cur_tor` 与 `GetJointTorques()` 相同，8083 `jt_cur_tor` 是它们的 1000 倍；静止时 J2 约为 −0.244，粗估乘以 100 大致对应 N·m，仍需标定。

## 8. 与本项目的对应关系

### 8.1 实验需要的量从哪里取

| 实验量 | 推荐来源 | 说明 |
| --- | --- | --- |
| J4 实测角度 | 20004 `jt_cur_pos[3]`（当前做法：`fr5lab.robot.state.StateReader` 逐帧读取）；单点核对用 `GetActualJointPosDegree()` | 20004 每帧带控制器时间，比 PC 端打的时间戳更适合做差分；CNDE `JointCurPos` 也带 `RobotTime`，项目没有用 |
| J4 实测角速度 / 角加速度 | 角速度：20004 `actual_qd`（°/s，当前做法）；角加速度：对关节角做局部二次拟合（默认 ±144 ms） | `actual_qd`、`actual_qdd` 是关节角的 10 ms 后向差分链，不是独立测量，`actual_qdd` 不用于定量，见[物理量参考](../experiments/理论仿真实测物理量参考.md)第 4 节 |
| TCP 位姿 / 速度 | `GetActualTCPPose()`、8083 `tcp_position`；速度只能从 CNDE `ActualTCPSpeed` 取 | 要先确认工具号和 TCP 与 Web APP 一致 |
| 正解校核 | `GetForwardKin(joints)`，和项目的理论正解、关节中心模型对比 | 只读调用，不会让机械臂运动 |
| 关节力矩（动力学实验） | 20004 `jt_cur_tor`（与 `GetJointTorques()` 相同，现在的 `actual_state_20004.csv` 用这个口径）；8083 `jt_cur_tor` 是它的 1000 倍（旧 CSV 的口径）；CNDE `ActualJointTorque` / `JointDriverTorque` / `ActualJointCurrent` | 单位见 7.3 节，需要先标定 |
| 外力 | 六维力传感器：`FT_GetForceTorqueRCS()`、20004 `ft_sensor_data`（N、N·m） | 实测：实验室 FR5 末端**装有**传感器并已激活（`FT_GetConfig` 返回 `[0, 23, 0, 0]`）；CNDE `ActualTCPForce` 的来源未知 |
| 离线轨迹记录 | TPD 录制（2 ms 或 8 ms，包含关节角和位姿） | 拖动示教的数据也可以作为实测轨迹 |

### 8.2 项目脚本使用的 SDK 调用

| 脚本 | 调用 |
| --- | --- |
| `src/robot/move_to_joint_angle.py` | `SetToolCoord`、`SetSpeed`、`MoveJ(vel=global_speed)`、`GetActualJointPosDegree`；预检状态来自 `fr5lab.robot.state` 读取的 20004 |
| `src/fr5lab/experiments/kinematics/run.py`（阶段 4 由 `src/kinematics/run_kinematics_experiment_sync_ready.py` 迁入；旧版 `run_kinematics_experiment.py` 已在阶段 2 删除） | `SetSpeed`、`SetToolCoord`、`MoveJ(vel=move_to_start_speed)`、`ServoMoveStart`/`ServoJ`/`ServoMoveEnd`、`GetActualJointPosDegree`，经 `fr5lab.robot.arm` 调用；预检和实测数据来自 20004，`ServoMoveStart` 遇到 14 时先 `ServoMoveEnd` 再重试 |
| `src/fr5lab/robot/arm.py`、`src/fr5lab/robot/state.py` | 伺服调用同上（ServoJ 按固定截止时刻发送，卡顿超过一个周期后整体顺延，不补发）；SDK 以 `enable_robot_state_socket=False` 连接，只发 XMLRPC 命令，`connect` 发现 SDK 仍连了 20004（未装补丁版）时报错；20004 由自写读取器读取 |

原表中的 `connectarm`、`duqujiaoduq`、`test*.py`、`getinva`、`read_torque*`、`raw_8083_probe`、`live_torque_monitor`、`run_joint_trajectory*` 等早期脚本已在重构阶段 0 删除（其中 7 个在导入时就会让机械臂运动），需要时从 git 历史查看。

### 8.3 项目写法与课程不一致之处（需要处理或在实机上核实）

1. **8083 角度单位**：`run_joint_trajectory_with_torque_log.py` 对 `jt_cur_pos` 做了 `np.degrees()`，`raw_8083_probe.py` 把打印标签写成 `joint_pos_rad`，旧的 `机械臂相关参数.md` 也写成 rad；但厂商协议表、课程示例的数值，以及 `run_joint_trajectory_with_actual_kinematics.py` 都按度处理。torque_log 脚本得到的角度会被放大 57.3 倍。（这两个脚本已删除，现有代码都按度处理。）
2. **8083 校验和长度**：厂商协议表写的是 uint16，项目里的 4 个解析器都只读 1 个字节，再和 `& 0xFF` 比较。如果实际是小端 uint16，低字节恰好能对上，多出的高字节会在下一次找帧头时被跳过，所以可能是碰巧能用。需要用原始字节核实；同时确认 LEN 字段确实是小端。实测：校验和是 2 字节小端，LEN 是小端，相邻帧头相距 657 字节；1 字节解析之所以能用，正是上面说的原因。`probe_robot_readonly.py` 已按 2 字节读取。
3. **`AkaiFrStatus` 的用法**：`getinva.py` 用的是 `joint_posi_list`、`joint_force_list`、`ctlbox_do_15_8`、`tcf_pose`、`print_status()` 这类扁平属性，课程是 `robot_status.status.<字段>`，前者可能对应更早的 SDK 版本。`ip_address=` 这个关键字在课程里也没有出现。（`getinva.py` 已删除。）
4. **状态周期要和控制器一致**：课程要求 `period_ms` 等于维护模式里设置的 8083 周期，项目脚本里 100 ms 和 8 ms 都有。实机上只有一个设置值，需要统一。
5. **速度重复缩放**：`move_to_joint_angle.py` 先 `SetSpeed(g)`，再 `MoveJ(vel=g)`，实际速度是 g²/100（g=30 时只有 9%）。`run_kinematics_experiment*.py` 默认把 `move_to_start_speed` 设成全局速度，情况相同。如果本意是按 g% 运动，应改为 `vel=0` 或 `vel=100`。
6. **满速风险**：`test01.py`、`test_includeangularv*.py`、`duqujiaoduq.py` 等脚本先 `SetSpeed(100)`，再调用 `MoveJ(vel=0)`，也就是 100% 速度。第一次在教学机上测试前，要把速度改低。（这些脚本已删除。）
7. **伺服周期与全局速度**：项目和课程一样，在每次 `ServoJ` 调用之后 `sleep(0.008)`，实际周期是 8 ms 加上调用耗时，执行时间会比轨迹规划的长，这会直接影响 J4 实测速度、加速度与理论值的对比。2026-12-17 的 J2 15° 实验中，实测 5%–95% 行程用时比指令长 2.7%，J4 匀速段实测 39.66 mm/s、理论 40.87 mm/s，与此一致。阶段 3 起 `fr5lab.robot.arm.send_servo_trajectory` 按固定截止时刻发送，调用耗时不再累积（待实机复核）。另外，课程**没有说明** `ServoJ` 是否受 `SetSpeed` 缩放，需要在实机上用 `ServoJCmdNum` 或时间戳核对。
8. **依赖未公开的接口**：`_state_received`、`_last_state_update_time`、`robot_state_pkg` 是 SDK 内部属性，课程没有记载，换 SDK 版本可能失效。阶段 3 起项目代码不再使用它们，20004 由 `fr5lab.robot.state` 自己读取。错误码 14 的含义课程没有记载。第 8 次 Codex 工作日志（2026-07-26，已删除，可从 git 历史查看）引用厂商 SDK 错误码表：14 = Interface execution failed（接口执行失败，即控制器拒绝执行），建议先检查机器人状态反馈。当时 20004 状态包的主/子故障码是 `(1,149)`：主码 1 = Command Point Error，子码 149 = Joint status word feedback abnormal（关节状态字反馈异常，可复位，需排查通信线路干扰），控制器同时处于手动模式。在这种状态下 `SetToolCoord`、`MoveJ`、`ServoMoveStart` 都返回 14。处理方法：在 WebApp 查看报警、复位故障、切到自动模式并使能后再试。
9. **软限位**：旧的 `机械臂相关参数.md` 记录的 J2 −265~85、J3 ±160、J4 −265~85，和课程示例中的控制器读数（J2 −160~0、J3 1~150、J4 −210~80）以及推荐值（J4 −220~85）相差很大。实机上要用 `GetJointSoftLimitDeg()` 读出实际值，再写入项目文档。实测：控制器读数与它一致，现记录在 [FR5实机物理量手册](FR5实机物理量手册.md) 1.1 节。
10. **版本**：项目日志引用的案例包是 V20260421（SDK 2.2.4 / Web 3.9.4），课程当前版本是 2.2.5 / 3.9.5。实机的 Web 版本决定用哪一版。实测：控制器是 Web v3.9.4，案例包 V20260606 按 v3.9.5 编写，20004 偏移 582 之后的字段因此读错；已改用并入库 V20260424，见联调报告 6.1 节。
11. **替身模块**（已处理）：原来的 SDK 替身 `src/sim/akai_fr_xmlrpc/` 只有 `AkaiFrXmlRPC` 和 `AkaiFrStatus`，旧网页 `src/sim/web_server.py` 把它放在子进程 `PYTHONPATH` 最前，网页任务因此导入替身，不能跑实机。2026-12-19 替身和旧网页都已删除：理论和仿真路径不导入 SDK，网页改由 `src/web/app.py` 提供，只有用 `FR5_ENABLE_REAL_ROBOT=1` 启动时才提供并接受完整实机实验和同步实验（仍需勾选确认），见 [实机控制依赖与配置说明](实机控制依赖与配置说明.md) 第 1 节。以后改用 CNDE 也不再需要补替身。2026-12-19 网页的直接 full 和同步流程已在实机上各跑一次。
12. **重试与超时**（2026-12-18 代码审查发现，2026-12-19 已在仓库内 SDK 打补丁处理）：原 SDK 中 `rpc_methods/` 下的所有方法（包括 `ServoMoveEnd`、`ServoJ`、`MoveJ`）遇到 `socket.error` 都会无限重试且不等待，XMLRPC 调用也没有超时（`_verify_connection` 临时改进程级默认超时，结束时又设回 `None`）。控制器断线时，运行脚本的收尾会卡在这些调用里，而不是逐步报错。补丁（`connection.py` 的 `_BoundedTransport`，见 SDK 的 `VENDOR.md`）给 XMLRPC 连接加了按连接设置的超时：一般调用 5 s；`Move*`、`Circle`、`Wait*` 等可能阻塞到运动到位或等待结束的调用 600 s（够 1% 有效速度走完一个关节全行程，并留 3 倍余量）。连接类错误（拒绝、复位、不可达）最多尝试 3 次，间隔 0.5 s；超时不重试，因为请求可能已被执行。放弃时抛 `RobotError`，它不是 `socket.error`，会穿过 SDK 的重试循环，被 `run.py` 收尾的逐步 `try` 记下后继续下一步。这些值是 `akai_fr_xmlrpc.connection` 的模块常量，调用方可以修改。`_verify_connection` 也不再改进程级默认超时，20004 读取器等其他 socket 不受影响。`ServoJ` 按 `cmdType=1` 走 UDP，发送失败只返回 -1，不会卡住。另一方面，Ctrl+C 打断一次 XMLRPC 调用后，下一次调用抛 `http.client.CannotSendRequest`（不是 `socket.error`，SDK 和补丁都不重试），再下一次才恢复；`run.py` 的收尾因此在 `ServoMoveEnd` 失败时再试一次，这一点保持不变。
13. **只读状态缓存的查询**（2026-12-19 实测）：SDK 关闭自己的 20004 线程（`enable_robot_state_socket=False`，本项目的做法）后，`GetRobotEmergencyStopState`、`GetSafetyStopState`、`GetActualJointAccDegree`、`GetJointDriverTorque`、`GetJointDriverTemperature`、`GetCurToolCoord`、`GetCurWObjCoord` 抛 `RobotError`（“UDP状态获取未启用或缓冲区已过期”）；`GetRobotErrorCode`、`GetMotionQueueLength`、`GetProgramState` 走 RPC 回退分支，但分支里用了未定义的变量 `flag`，抛 `UnboundLocalError`（SDK 2.2.4 的缺陷，参考实现 `ref/v2.2.4/Robot.py` 中这三个方法只读缓存）。这些量都在 20004 帧中，项目从 `fr5lab.robot.state` 读取，只读探针也不再调用这些方法；SDK 未打补丁。

### 8.4 资料本身含糊或矛盾之处

- `GetSDKVersion` 一节的说明把「SDK V2.2.4-robot v3.9.4」解释成当前版本是 V2.2.5.0，前后矛盾。
- 第 9 章打印时把关节角标成 rad，数值却是度；伺服示例中 `cmdT=0.008` 的注释写的单位是 ms。
- 零点一节：12/01 的目标 J4、J5 分别是 0.3483° 和 0.1898°，日志读回的却是 0.6964° 和 0.3809°（约为目标的 2 倍），课程没有解释；同一篇里 `SetSpeed` 返回的是 `True` 而不是 0，构造函数打印的日志也和其他篇不同，说明这一篇用的可能是另一个封装类。12/02 在算完目标之后才改 `joint_offset_deg[0]`，所以这次修改不会生效。
- CNDE 案例 2 的代码与案例 1 完全相同，但日志里出现了回调模式和速度、加速度、力矩、TCP 速度等字段，两者对不上。CNDE 帧结构里有「帧类型」和「帧尾 0xA5A5」，而状态枚举表里只有 `FrameHead/FrameCnt/DataLen` 和 `CheckSum`，两处说法不一致。
- 传感器编号 1 和 2 混用（见 5.3 节）。`ImmStopJOG` 的代码注释写成了「带加减速」。`GetToolDO` 的位定义注释自相矛盾（先说 bit1–2，又说从 bit0 开始）。
- 选购指南有几处数值随图片丢失，在文字里是空的：锂电池允许的电压浮动百分比、激光标定版的出厂精度指标。ModbusRTU 一篇把保持寄存器范围写成 0–4095，但 16 位寄存器的实际范围是 0–65535。
- 轨迹文件格式一节，说明文字用的是一个示例的首行数值，配的却是另一个示例的数据行。ModbusTCP 主站一节的起始地址一处写 `100`，另一处写 `0x100`。
