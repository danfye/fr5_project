import time
import threading
import matplotlib.pyplot as plt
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
def run_motion(target_joint_angle_deg, user_id, vel):
    global time_list, velocity_list

    # 清空数据（每次新任务）
    time_list = []
    velocity_list = [[] for _ in range(6)]

    print(f"开始运动: {target_joint_angle_deg}, vel={vel}")

    arm.MoveJ(target_joint_angle_deg, tool_id, user_id, vel=vel)

    print("运动完成")

  #===========================画图====================================

def plot_velocity():
    import matplotlib.pyplot as plt

    if len(time_list) == 0:
        print("没有数据")
        return

    t0 = time_list[0]
    t = [x - t0 for x in time_list]

    for i in range(6):
        plt.figure()
        plt.plot(t, velocity_list[i])
        plt.xlabel("Time (s)")
        plt.ylabel(f"Joint {i+1} Velocity (deg/s)")
        plt.title(f"Joint {i+1}")

    plt.show()

# ================== 启动线程 ==================
while True:
    cmd = input("输入关节角(6个,逗号分隔)，或输入 q 退出:\n")

    if cmd.lower() == 'q':
        break

    try:
        target = list(map(float, cmd.split(',')))
        if len(target) != 6:
            print("必须输入6个关节角")
            continue

        vel = float(input("输入速度 vel: "))
        user_id = int(input("输入 user_id: "))

    except:
        print("输入格式错误")
        continue

    # 👉 启动运动线程
    t2 = threading.Thread(target=run_motion, args=(target, user_id, vel))

    # 👉 启动采集线程
    running = True
    t1 = threading.Thread(target=read_velocity)

    t1.start()
    t2.start()

    t2.join()

    # 停止采集
    running = False
    t1.join()

    # 👉 画图
    plot_velocity()


arm.CloseRPC()

print("程序安全退出")

