import time
from akai_fr_xmlrpc import AkaiFrXmlRPC
ROBOT_ARM_IP = "192.168.58.2"
arm = AkaiFrXmlRPC(ip=ROBOT_ARM_IP)
# 配置工具坐标系
# 工具坐标系ID
axes_id = 1
# 工具坐标系TCP - 夹爪
tcp = [0, 0, 195.36, 0.0, 0.0, -90.0]
# 坐标系类型 (0-工具坐标系，1-传感器坐标系)
axes_type = 0
# 安装位置  (0-机器人末端，1-机器人外部)
install_type = 0
# 工具ID（工具坐标系别名, 不重要）
tool_id = axes_id
# 负载编号
load_num = 0

error_code = arm.SetToolCoord(axes_id, tcp, axes_type, install_type, tool_id, load_num)

print(f"错误码: {error_code}")
if error_code == 0:
    print("工具坐标系配置成功")

arm.SetSpeed(100)

error_code, joint_angle_deg = arm.GetActualJointPosDegree()
print(f"错误码: {error_code}")
print(f"关节角度(单位: 度): {joint_angle_deg}")

# 目标关节角度
target_joint_angle_deg = [0, -117, 95, -67, -90, 0]
# 用户坐标系ID
user_id = 0
# 速度 (百分比)
vel = 30
arm.MoveJ(target_joint_angle_deg, tool_id, user_id, vel=vel)

# 目标关节角度
target_joint_angle_deg = [30, -117, 95, -67, -90, 90]
# 速度 (百分比) - 使用全局速度
vel = 0
arm.MoveJ(target_joint_angle_deg, tool_id, user_id, vel=vel)

arm.CloseRPC()
