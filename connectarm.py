# from Robot import RPC as AkaiFrXmlRPC
from akai_fr_xmlrpc import AkaiFrXmlRPC
# 机械臂IP地址
ROBOT_ARM_IP = "192.168.58.2"
arm = AkaiFrXmlRPC(ip=ROBOT_ARM_IP)
error_code, ip_address = arm.GetControllerIP()
print(f"错误码: {error_code}")
print(f"运动控制器IP地址: {ip_address}")
error_code, com_state = arm.GetSDKComState()
print(f"错误码: {error_code}")
if com_state == 0:
    print("通信正常")
else:
    print("通信异常")
arm.CloseRPC()
