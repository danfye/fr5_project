import time
import threading
from akai_fr_xmlrpc import AkaiFrXmlRPC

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
    global running

    prev_angles = None
    prev_time = None

    while running:
        error_code, joint_angle_deg = arm.GetActualJointPosDegree()
        current_time = time.time()

        if error_code != 0:
            continue

        if prev_angles is not None:
            dt = current_time - prev_time
            if dt < 1e-3:
                continue

            joint_velocity = [
                angle_diff(joint_angle_deg[i], prev_angles[i]) / dt
                for i in range(len(joint_angle_deg))
            ]

            joint_velocity = [filter_velocity(v) for v in joint_velocity]

            print("角速度:", joint_velocity)

        prev_angles = joint_angle_deg
        prev_time = current_time

        time.sleep(0.05)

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

print("程序安全退出")
