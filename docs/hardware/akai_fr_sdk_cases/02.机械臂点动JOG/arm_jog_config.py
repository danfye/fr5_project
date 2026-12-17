'''
机械臂JOG运动的配置文件

----------------------------------------------------------------
作者: 阿凯爱玩机器人 | 微信: xingshunkai  | QQ: 244561792
官网: deepsenserobot.com
B站: https://space.bilibili.com/40344504
淘宝店铺: https://shop140985627.taobao.com
'''
# 关节坐标系下的JOG
JOG_JOINT = 0
# 基坐标系下的JOG
JOG_BASE = 2
# 工具坐标系的JOG
JOG_TOOL = 4

# 运动方向
# - 负方向
JOG_DIR_NEGI = 0
# - 正方向
JOG_DIR_POSI = 1

# 关节轴ID
JOG_JOINT1 = 1
JOG_JOINT2 = 2
JOG_JOINT3 = 3
JOG_JOINT4 = 4
JOG_JOINT5 = 5
JOG_JOINT6 = 6
# JOG 关节 默认
JOG_JOINT_DEFAULT = JOG_JOINT6

# 姿态轴ID
JOG_X = 1
JOG_Y = 2
JOG_Z = 3
JOG_ROLL = 4
JOG_PITCH = 5
JOG_YAW = 6

# 默认参数
# - 默认加速度
JOG_ACCEL_DEFAULT = 50
# - 默认速度
JOG_SPEED_DEFAULT = 10
# - 速度调整的步进值
JOG_SPEED_STEP = 5
# - 速度最小值
JOG_SPEED_MIN = 5
# - 速度最大值
JOG_SPEED_MAX = 100

# - 默认运动幅度
JOG_MAX_DISTANCE_DEFAULT = 5
# - 运动幅度步进值
JOG_MAX_DISTANCE_STEP = 1
# - 运动幅度最小值
JOG_MAX_DISTANCE_MIN = 1
# - 运动服务最大值
JOG_MAX_DISTANCE_MAX = 30