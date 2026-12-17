from akai_fr_xmlrpc import AkaiFrStatus
import time
import matplotlib.pyplot as plt

period_ms = 100
robot_status = AkaiFrStatus(period_ms=period_ms)

robot_status.empty_cache()

# ===== 初始化一次数据（用于确定关节数）=====
robot_status.update()
s = robot_status.status
num_joints = len(s.joint_torques)

# ===== 创建6个子图 =====
plt.ion()
fig, axes = plt.subplots(num_joints, 1, figsize=(8, 10), sharex=True)

# 如果只有1个关节，axes不是数组，这里统一处理
if num_joints == 1:
    axes = [axes]

lines = []
for i in range(num_joints):
    line, = axes[i].plot([], [])
    axes[i].set_ylabel(f"J{i+1} (Nm)")
    axes[i].grid()
    lines.append(line)

axes[-1].set_xlabel("Time (s)")

# ===== 数据缓存 =====
time_list = []
torque_history = [[] for _ in range(num_joints)]

start_time = time.time()

print("开始6子图实时绘图... Ctrl+C退出")

try:
    while True:
        ret = robot_status.update()
        if not ret:
            continue

        s = robot_status.status
        torque = s.joint_torques

        t = time.time() - start_time
        time_list.append(t)

        for i in range(num_joints):
            torque_history[i].append(torque[i])
            lines[i].set_data(time_list, torque_history[i])

            axes[i].relim()
            axes[i].autoscale_view()

        plt.pause(0.001)
        time.sleep(period_ms / 1000.0)

except KeyboardInterrupt:
    print("停止")

robot_status.close()
plt.ioff()
plt.show()
