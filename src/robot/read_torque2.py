from akai_fr_xmlrpc import AkaiFrStatus
import time
import matplotlib.pyplot as plt

period_ms = 100
robot_status = AkaiFrStatus(period_ms=period_ms)

robot_status.empty_cache()

# ===== 初始化图 =====
plt.ion()
fig, ax = plt.subplots()

num_joints = 6  # 按你机械臂实际改
lines = []
for i in range(num_joints):
    line, = ax.plot([], [], label=f'J{i+1}')
    lines.append(line)

ax.set_xlabel("Time (s)")
ax.set_ylabel("Torque (Nm)")
ax.legend()
ax.grid()

# ===== 数据缓存 =====
time_list = []
torque_history = [[] for _ in range(num_joints)]

start_time = time.time()

print("开始实时绘图... Ctrl+C退出")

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

            # 更新曲线
            lines[i].set_data(time_list, torque_history[i])

        # 自动缩放
        ax.relim()
        ax.autoscale_view()

        plt.pause(0.001)

        time.sleep(period_ms / 1000.0)

except KeyboardInterrupt:
    print("停止")

robot_status.close()
plt.ioff()
plt.show()
