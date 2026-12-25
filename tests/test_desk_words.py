"""fr5desk.words: what the controller, the SDK and the motion module report, in the student's words."""

import re
import sys
import unittest
from types import SimpleNamespace

from _support import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

from fr5desk import config, words  # noqa: E402

CASES = {
    "机械臂不是停止状态(robot_state=2)": "机械臂还没有停稳",
    "程序不是停止状态(program_state=2)；运动队列未清空(queue=3)": "控制器中的程序没有停止；控制器还有没完成的运动",
    "控制器有主/子故障码(1,149)": "故障代码 1-149",
    "控制器报告：故障代码 1-149；急停已按下": "控制器报告：故障代码 1-149；急停已按下",
    "控制器报告：安全停止有效(1,0)": "控制器报告：安全停止已触发",
    "实机预检失败（轨迹开始前）：急停被按下；碰撞检测被触发": f"{config.ESTOP_PRESSED}；检测到碰撞",
    "实机预检失败（轨迹起点）: J3 实际 35.740°，轨迹起点 20.740°，相差 +15.000°，超过 0.5°": "机械臂不在轨迹起点，请先移到起点",
    "第 74 个轨迹点 ServoJ 失败，错误码 14": words.REFUSED,
    "ServoMoveStart 失败，错误码 14": words.REFUSED,
    "MoveJ 到轨迹起点失败，错误码 14": words.REFUSED,
    "MoveJ 到轨迹起点 失败：TimeoutError: timed out": words.REFUSED,
    "运动线程异常：ConnectionResetError: [Errno 104] Connection reset by peer": words.REFUSED,
    "20004 连接失败：TimeoutError: timed out": words.NO_CONTROLLER,
    "连接机械臂失败：ConnectionRefusedError: [Errno 111] Connection refused": words.NO_CONTROLLER,
    "未安装厂商 SDK akai_fr_xmlrpc（No module named 'akai_fr_xmlrpc'），请运行 scripts/install_robot_sdk.sh": words.SDK_MISSING,
    "实时数据中断（112 ms 未收到）": words.STREAM_LOST,
    "实时数据中断：[Errno 104] Connection reset by peer": words.STREAM_LOST,
    "软件界面没有响应（203 ms 未收到）": "软件界面没有响应",
    "软件窗口没有响应（从未收到），不能运行": "软件窗口没有响应，不能运行",
    "轨迹执行完成（保存运行数据失败：[Errno 28] No space left on device）": "这次运行的数据没有保存好，请重新运行一次",
}
# Texts that are plain already, and those the page matches to tell a student's own stop from a fault.
UNCHANGED = ("松开运行按钮", "窗口失去焦点", "已取消运行", "断开实机连接", "软件退出", "控制连接断开", "机械臂未使能", "机械臂不在自动模式",
             "机械臂未连接，请先点「连接机械臂」", "请先完成：仿真", "正在仿真，请稍候", "J2 转角 40°，允许 5°～30°；时长 8 s，允许 1.5～4 s")


class WordsTest(unittest.TestCase):
    def test_reports_become_plain_words(self):
        for raw, expected in CASES.items():
            with self.subTest(raw=raw):
                self.assertEqual(words.plain(raw), expected)
                self.assertEqual(words.plain(expected), expected)      # translating twice changes nothing

    def test_plain_texts_stay(self):
        for text in UNCHANGED:
            self.assertEqual(words.plain(text), text)

    def test_every_blocking_reason_has_words(self):
        try:
            from fr5lab.robot import arm
        except ImportError:
            self.skipTest("needs the vendor SDK")
        pkg = SimpleNamespace(program_state=2, robot_state=2, main_code=1, sub_code=149, EmergencyStop=1, collisionState=1,
                              safety_stop0_state=1, safety_stop1_state=1, mc_queue_len=2, rbtEnableState=0, robot_mode=1)
        reasons = arm.blocking_reasons(SimpleNamespace(pkg=pkg))
        self.assertEqual(len(reasons), 9)
        for text in map(words.plain, reasons):
            self.assertIsNone(re.search(r"[A-Za-z_=()]", text), text)


if __name__ == "__main__":
    unittest.main()
