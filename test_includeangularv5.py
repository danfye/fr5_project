import time
import threading
from akai_fr_xmlrpc import AkaiFrXmlRPC

time_list = []
velocity_list = [[] for _ in range(6)]


running = True

ROBOT_ARM_IP = "192.168.58.2"
arm = AkaiFrXmlRPC(ip=ROBOT_ARM_IP)

# ================== 工具坐标系配置 ==================
axes_id = 1
tcp = [0, 0, 195.36, 0.0, 0.0, -90.0]
axes_type = 0
install_type = 0
tool_id = axes_id
load_num = 0

error_code = arm.SetToolCoord(axes_id, tcp, axes_type, install_type, tool_id, load_num)

print(f"错误码: {error_code}")
if error_code == 0:
    print("工具坐标系配置成功")

arm.SetSpeed(100)

# ================== 工具函数 ==================
def angle_diff(a, b):
    """处理角度跳变（防止 ±180° 问题）"""
    diff = a - b
    while diff > 180:
        diff -= 360
    while diff < -180:
        diff += 360
    return diff

def filter_velocity(v, threshold=0.5):
    return 0 if abs(v) < threshold else v

# ================== 线程1：实时角速度 ==================
def read_velocity():
    last_error = None
    global running

    prev_angles = None
    prev_time = None
    prev_filtered_velocity = None

    while running:
        error_code, joint_angle_deg = arm.GetActualJointPosDegree()
        current_time = time.time()

        if error_code != 0:
            if error_code != last_error:
                print(f"读取失败，错误码: {error_code}")
                last_error = error_code
            time.sleep(0.05)
            continue
        else:
            last_error = None  # 恢复正常

        if prev_angles is not None:
            dt = current_time - prev_time
            if dt < 1e-4:
                continue

            # 1️⃣ 原始角速度
            velocity = [
                angle_diff(joint_angle_deg[i], prev_angles[i]) / dt
                for i in range(len(joint_angle_deg))
            ]
            # 2️⃣ 低通滤波（核心）
            alpha = 0.2

            if prev_filtered_velocity is None:
                filtered_velocity = velocity
            else:
                filtered_velocity = [
                    alpha * velocity[i] + (1 - alpha) * prev_filtered_velocity[i]
                    for i in range(len(velocity))
                ]

            prev_filtered_velocity = filtered_velocity

            # 3️⃣ 死区过滤
            final_velocity = [filter_velocity(v) for v in filtered_velocity]
            time_list.append(current_time)
            for i in range(6):
                velocity_list[i].append(final_velocity[i])
            print("最终输出:", final_velocity)

        prev_angles = joint_angle_deg
        prev_time = current_time

        time.sleep(0.01)

# ================== 线程2：控制机械臂 ==================
def control_motion():
    # 第一段运动
    target_joint_angle_deg = [0, -117, 95, -67, -90, 0]
    user_id = 0
    vel = 30
    print("开始第一段运动")
    arm.MoveJ(target_joint_angle_deg, tool_id, user_id, vel=vel)

    # 第二段运动
    target_joint_angle_deg = [30, -117, 95, -67, -90, 90]
    vel = 0
    print("开始第二段运动")
    arm.MoveJ(target_joint_angle_deg, tool_id, user_id, vel=vel)

    print("运动完成")

# ================== 启动线程 ==================
t1 = threading.Thread(target=read_velocity)
t2 = threading.Thread(target=control_motion)

t1.start()
t2.start()

t2.join()   # 等运动结束

# 👇 先停线程
running = False

t1.join()   # 等读取线程退出

# 👇 再关闭连接
arm.CloseRPC()


import matplotlib.pyplot as plt

# 时间归一化（从0开始更好看）
t0 = time_list[0]
time_list_norm = [t - t0 for t in time_list]

for i in range(6):
    plt.figure()
    plt.plot(time_list_norm, velocity_list[i])
    plt.xlabel("Time (s)")
    plt.ylabel(f"Joint {i+1} Velocity (deg/s)")
    plt.title(f"Joint {i+1} Velocity vs Time")

plt.show()

print("程序安全退出")
