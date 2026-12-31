"""Plain words for what the controller, the vendor SDK and the motion module report.

The page, the run log and the report tell the student what happened and what to do. The original
text with its codes stays where a teacher or developer looks for it: the files of the run, the
session events and the backend log.
"""
from __future__ import annotations

import re

from fr5desk import config

NO_CONTROLLER = "连不上控制器，请检查控制器是否开机、网线是否插好"
NO_STREAM = "没有实时数据，请检查控制器是否开机"
STREAM_LOST = "实时数据中断，请检查控制器和网线"
SDK_MISSING = "控制机械臂的程序没有装好，请告诉老师"
REFUSED = "控制器没有接受运动指令，请告诉老师"
NO_REPLY = "控制器没有应答，请检查控制器和网线"

# First match wins and replaces the whole text.
_RULES = tuple((re.compile(pattern), words) for pattern, words in (
    (r"程序不是停止状态", "控制器中的程序没有停止"),
    (r"机械臂不是停止状态", "机械臂还没有停稳"),
    (r"运动队列未清空", "控制器还有没完成的运动"),
    (r"^控制器有主/子故障码\((\d+),(\d+)\)", r"故障代码 \1-\2"),
    (r"^急停被按下", config.ESTOP_PRESSED),
    (r"碰撞检测被触发", "检测到碰撞"),
    (r"安全停止有效", "安全停止已触发"),
    (r"轨迹起点 .*相差", "机械臂不在轨迹起点，请先移到起点"),
    (r"akai_fr_xmlrpc|厂商 SDK", SDK_MISSING),
    (r"^(20004 连接失败|连接机械臂失败)", NO_CONTROLLER),
    (r"没有应答|通信失败", NO_REPLY),
    (r"^实时数据不可用", NO_STREAM),
    (r"^实时数据中断", STREAM_LOST),
    (r"仍显示未使能", "机械臂没有使能，请再试一次，仍不成功时告诉老师"),
    (r"仍显示手动模式", "没有切换到自动模式，请再试一次，仍不成功时告诉老师"),
    (r"^轨迹检查没有通过", "这组参数的轨迹不能运行，请回到「选工况」修改"),
    (r"保存运行数据失败|(?:实测|测量)数据处理失败", "这次运行的数据没有保存好，请重新运行一次"),
    (r"错误码|\w+(Error|Exception|Fault|Timeout)\b", REFUSED),
))
_PREFLIGHT = re.compile(r"^实机预检失败（[^）]*）[:：]\s*")
_AGE = re.compile(r"（[^（）]*未收到[^（）]*）")


def _part(text: str) -> str:
    for pattern, words in _RULES:
        match = pattern.search(text)
        if match:
            return match.expand(words)
    return text


def plain(text: object) -> str:
    """``text`` as the student should read it; a text that is plain already comes back unchanged."""
    text = _AGE.sub("", _PREFLIGHT.sub("", str(text)))
    head, colon, rest = text.partition("控制器报告：")
    if colon and not head:
        return colon + plain(rest)
    seen = dict.fromkeys(_part(part) for part in text.split("；"))
    return "；".join(seen)
