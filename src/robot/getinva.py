from akai_fr_xmlrpc import AkaiFrStatus

# 更新周期跟机械臂示教器界面配置相同
period_ms = 100
# 创建机械臂状态类
robot_status = AkaiFrStatus(period_ms=period_ms)

# 清空缓冲区
robot_status.empty_cache()
# 更新状态
robot_status.update()

robot_status.print_status()

print(f"当前机器人的运行模式: {robot_status.robot_mode} | {robot_status.robot_mode_msg}")
print(f"错误码信息: {robot_status.error_code} | {robot_status.error_code_msg}")
print(f"机械臂是否完成运动: {robot_status.arm_motion_done}")
print(f"急停标志位: {robot_status.emergency_stop}")

print(f"关节角度: \n{robot_status.joint_posi_list}")

print(f"关节力矩: \n{robot_status.joint_force_list}")

print(f"工具ID: {robot_status.tool_id}")
print(f"工具姿态: \n{robot_status.tcf_pose}")

print(f"程序执行状态: {robot_status.program_state} | {robot_status.program_state_msg}")
print(f"程序名称: {robot_status.program_name}")
print(f"总行数: {robot_status.program_all_line_num}")
print(f"当前行: {robot_status.program_current_line_num}")

print("数字输出")
print(format(robot_status.ctlbox_do_15_8, '08b'))
print(format(robot_status.ctlbox_do_7_0, '08b'))
print(format(robot_status.tool_do_1_0, '02b'))
print("数字输入")
print(format(robot_status.ctlbox_di_15_8, '08b'))
print(format(robot_status.ctlbox_di_7_0, '08b'))
print(format(robot_status.tool_di_1_0, '02b'))

print(f"六维力传感器激活状态: {robot_status.force_sensor_active}")
print(f"六维力数据: {robot_status.force_sensor_data}")

print(f"夹爪状态标志位: {robot_status.gripper_status}")
