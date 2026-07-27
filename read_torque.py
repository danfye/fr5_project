from akai_fr_xmlrpc import AkaiFrStatus
import time

period_ms = 100
robot_status = AkaiFrStatus(period_ms=period_ms)

# 👉 建议初始化时清一次
robot_status.empty_cache()

print("开始实时输出关节力矩...\n按 Ctrl+C 退出")

try:
    while True:
        ret = robot_status.update()

        if not ret:
            print("[ERROR] 状态更新失败")
            continue

        # 👉 关键：拿 status
        s = robot_status.status

        # 👉 力矩（单位 N·m）
        torque = s.joint_torques

        # 👉 美化输出
        print(" | ".join([f"J{i+1}: {torque[i]:8.2f} Nm" for i in range(len(torque))]))

        time.sleep(period_ms / 1000.0)

except KeyboardInterrupt:
    print("\n停止输出")

robot_status.close()
