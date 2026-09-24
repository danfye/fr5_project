# FR5 Chrono Kinematics Lab

面向法奥 FR5 机械臂的运动学实验与 Chrono 虚拟仿真工作台。项目提供
轨迹生成、理论运动学计算、实际数据采集、虚拟仿真对比和浏览器实验界面，
用于分析关节角度、角速度、关节中心速度以及加速度等数据。

## 项目内容

- FR5 关节轨迹生成与同步控制脚本
- 理论运动学、实际运动数据和 Chrono 仿真结果对比
- 关节中心点、速度、加速度和误差分析工具
- 基于 Python HTTP 服务的浏览器实验前端
- noVNC 仿真画面、实验状态、曲线和 CSV 结果展示
- FR5 实机控制辅助脚本和安全确认流程

## 网页入口

最新网页版本位于：

```text
frontend_kinematics_work/kinematics_web_8094
```

版本目录：

| 目录 | 用途 | 默认端口 |
| --- | --- | --- |
| `kinematics_web` | 稳定版 | `8090` |
| `kinematics_web_dev` | 早期开发版 | `8091` |
| `kinematics_web_8092` | 第二次大改试验版 | `8092` |
| `kinematics_web_8093` | 加速度与同步实验基线 | `8093` |
| `kinematics_web_8094` | 当前最新网页版本 | `8094` |
| `fr5_reference` | 原始 FR5 Chrono 前端参考副本 | `8080` |

启动最新网页版本：

```bash
cd frontend_kinematics_work/kinematics_web_8094
./start_kinematics_web.sh
```

然后访问 `http://127.0.0.1:8094/`。也可以直接运行：

```bash
python3 app.py
```

## Chrono 依赖

网页前端默认从本机以下目录读取 Chrono 可执行文件和库：

```text
/home/fengyeshan/fr5_project
```

如果 Chrono 工程位于其他位置，可通过环境变量指定：

```bash
export FR5_CHRONO_PROJECT_ROOT=/path/to/fr5_project
```

该仓库主要保存控制脚本、实验逻辑和网页前端；大型编译产物、运行日志、
仿真帧和实验结果默认不纳入 Git 版本库。

## 重要安全说明

项目包含真实 FR5 机械臂控制脚本。运行实际机械臂实验前，必须确认：

1. 机械臂周围无人员和障碍物。
2. 急停装置可用，且操作者能够立即停止设备。
3. 关节角度、速度、时间和负载参数已经检查。
4. 未明确确认安全条件时，只运行理论计算或虚拟仿真。

## 目录说明

- `frontend_kinematics_work/`：网页实验前端及版本副本
- `fr5_launcher/`：FR5 启动和控制辅助工具
- `run_*.py`：轨迹、运动学和实验流程脚本
- `calculate_*.py`：关节中心与理论模型计算工具
- `compare_*.py`：理论、实际和仿真结果对比工具
- `机械臂控制规划日志.md`：项目总体规划与实验约束
- `frontend_kinematics_work/frontend_version_record.md`：前端版本记录

## 环境建议

- Linux
- Python 3.8+
- 已安装项目脚本所需的 Python 依赖
- Chrono、Xvfb、x11vnc 和 noVNC（运行完整虚拟仿真界面时）
- 真实机械臂实验需要对应控制器网络和厂商接口环境

## 项目状态

当前默认维护和验证的网页版本是 `kinematics_web_8094`。后续前端修改应
优先在该目录中进行，并保留其他版本作为回退参考。
