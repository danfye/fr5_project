# akai_fr_xmlrpc

法奥机器人 XML-RPC SDK 重构版

## 简介

基于法奥机器人官方 `Robot.py` 重构的 SDK，主要解决以下问题：

1. **多脚本冲突** - 原版使用类变量导致多实例状态污染
2. **资源泄漏** - 原版 `CloseRPC()` 不完整
3. **调用卡死** - 原版 XML-RPC 无真正超时保护
4. **不支持多客户端** - 重构后支持多脚本同时控制

## 安装

```bash
pip install -e .
```

## 使用示例

### 基本使用

```python
from akai_fr_xmlrpc import AkaiFrXmlRPC

# 创建连接
robot = AkaiFrXmlRPC("192.168.58.2")

# 关节运动
robot.MoveJ([0, 0, 0, 0, 0, 0], 50, 0)

# 直线运动
robot.MoveL([500, 0, 300, 0, 180, 0], 50, 0, vel=30)

# 关闭连接
robot.close()
```

### 上下文管理器

```python
with AkaiFrXmlRPC("192.168.58.2") as robot:
    robot.MoveJ([0, 0, 0, 0, 0, 0], 50, 0)
    robot.MoveL([500, 0, 300, 0, 180, 0], 50, 0)
# 自动关闭连接
```

### 多脚本同时使用

```python
# 脚本A: 控制
import threading
from akai_fr_xmlrpc import AkaiFrXmlRPC

def control_task():
    with AkaiFrXmlRPC("192.168.58.2") as robot:
        robot.MoveJ([0, 0, 0, 0, 0, 0], 50, 0)

def monitor_task():
    with AkaiFrXmlRPC("192.168.58.2") as robot:
        for _ in range(100):
            state = robot.state
            print(f"关节位置: {state.joint_positions}")
            import time
            time.sleep(0.1)

t1 = threading.Thread(target=control_task)
t2 = threading.Thread(target=monitor_task)
t1.start()
t2.start()
t1.join()
t2.join()
```

## 核心改进

### 1. 实例变量替代类变量

```python
# 原版 Robot.py (问题)
class RPC:
    is_connect = True          # 类变量，所有实例共享
    closeRPC_state = False     # 旧脚本异常退出后状态残留

# 重构后
class AkaiFrXmlRPC:
    def __init__(self, ip):
        self.is_connect = True  # 实例变量，每个实例独立
```

### 2. 完善的资源清理

```python
def close(self):
    # 关闭 XML-RPC
    self.robot = None

    # 关闭 TCP socket
    if self.sock_cli_state:
        self.sock_cli_state.close()

    # 关闭 UDP 客户端 (原版遗漏)
    if self._udp_client:
        self._udp_client.close()

    # 停止所有线程
    self.stop_event.set()
```

### 3. 真正的超时保护

```python
@xmlrpc_timeout
def SetToolCoord(self, ...):
    # 装饰器提供真正的 socket 超时和重试机制
```

## 架构

```
akai_fr_xmlrpc/
├── __init__.py          # 包入口
├── connection.py         # 核心连接管理
├── state.py             # 状态数据结构
├── udp.py               # UDP 客户端
├── logging.py           # 日志系统
├── errors.py            # 错误码定义
├── rpc_methods/         # RPC 方法
│   ├── __init__.py
│   ├── motion.py        # 运动控制
│   └── config.py        # 配置相关
└── pyproject.toml       # 包配置
```

## 状态访问

```python
robot = AkaiFrXmlRPC("192.168.58.2")

# 通过 state 属性访问
state = robot.state
print(state.joint_positions)    # 关节位置
print(state.tcp_position)        # TCP 位置
print(state.tcp_velocity)        # TCP 速度
print(state.is_collision)        # 是否碰撞
print(state.is_motion_done)      # 运动是否完成
```

## 与原版兼容

```python
# 原版
from Robot import RPC
robot = RPC("192.168.58.2")

# 重构版
from akai_fr_xmlrpc import AkaiFrXmlRPC
robot = AkaiFrXmlRPC("192.168.58.2")
```

## 许可证

MIT License
