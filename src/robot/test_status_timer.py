import threading
import time

from akai_fr_xmlrpc import AkaiFrStatus


# 更新周期跟机械臂示教器界面配置相同
period_ms = 8
# 创建机械臂状态类
print(f"准备创建 AkaiFrStatus(period_ms={period_ms})", flush=True)
robot_status = AkaiFrStatus(period_ms=period_ms)
print("AkaiFrStatus 创建成功", flush=True)


timer = None
max_updates = 5
update_count = 0


def timer_func():
    '''定时器回调函数'''
    global timer
    global robot_status
    global update_count

    # 清空缓冲区
    # robot_status.empty_cache()
    # 更新机器人状态
    ret = robot_status.update()
    if not ret:
        print("[ERROR] 通信错误, 状态信息更新失败", flush=True)
    else:
        # 获取状态访问接口
        s = robot_status.status
        print(f"接收到状态反馈帧: {robot_status.frame_count}", flush=True)
        print(f"关节角度: {s.joint_positions}", flush=True)
        print(f"关节力矩: {s.joint_torques}", flush=True)

    update_count += 1
    if update_count >= max_updates:
        return

    # 开启下一个定时器
    timer = threading.Timer(period_ms / 1000.0, timer_func)
    timer.start()


# 开启定时器
timer = threading.Timer(period_ms / 1000.0, timer_func)
timer.start()

while update_count < max_updates:
    time.sleep(0.1)

# 关闭定时器
if timer is not None:
    timer.cancel()
# 关闭Socket通信
robot_status.close()
print("测试结束", flush=True)
