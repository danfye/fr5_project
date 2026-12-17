"""
机械臂状态更新 - GUI界面 V3
---------------------------------------------------------------
作者: 阿凯爱玩机器人 | 微信: xingshunkai  | QQ: 244561792
官网: deepsenserobot.com
B站: https://space.bilibili.com/40344504
---------------------------------------------------------------
依赖: PySide6
安装: pip install PySide6

V3 重构:
- 页签式布局,按功能分组
- Dashboard: 核心状态总览
- 关节状态: 关节角度/力矩
- 末端状态: 工具ID/末端位姿
- IO状态: 数字IO/模拟IO
- 力传感器: 六维力数据
- 夹爪: 夹爪数据
- 外部设备: 外部伺服/焊接
- 坐标负载: 坐标系/负载
"""

import sys
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QTextEdit,
    QSpinBox, QMessageBox, QGridLayout, QFrame,
    QTabWidget, QFormLayout
)
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QFont

from akai_fr_xmlrpc import AkaiFrStatus


# ============================================================================
# 配色
# ============================================================================
BG_DARK = "#1e1e1e"
BG_CARD = "#2a2a2a"
BG_INPUT = "#333333"
TEXT = "#e0e0e0"
TEXT_DIM = "#888888"
GREEN = "#4caf50"
ORANGE = "#ff9800"
RED = "#f44336"
BLUE = "#4a9eff"
BORDER = "#404040"


STYLESHEET = f"""
QWidget {{
    background-color: {BG_DARK};
    color: {TEXT};
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QLineEdit, QSpinBox {{
    background-color: {BG_INPUT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 4px 8px;
    color: {TEXT};
}}

QPushButton {{
    border: none;
    border-radius: 4px;
    padding: 6px 16px;
    font-weight: bold;
}}

QPushButton#startBtn {{ background-color: {GREEN}; color: white; }}
QPushButton#startBtn:disabled {{ background-color: {TEXT_DIM}; }}
QPushButton#stopBtn {{ background-color: {RED}; color: white; }}
QPushButton#stopBtn:disabled {{ background-color: {TEXT_DIM}; }}

QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    background-color: {BG_DARK};
    padding: 8px;
}}

QTabBar::tab {{
    background-color: {BG_CARD};
    color: {TEXT_DIM};
    padding: 8px 20px;
    border: 1px solid {BORDER};
    border-bottom: none;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
    margin-right: 2px;
}}

QTabBar::tab:selected {{
    background-color: {BG_DARK};
    color: {TEXT};
}}

QTextEdit {{
    background-color: {BG_CARD};
    border: 1px solid {BORDER};
    border-radius: 6px;
    color: {TEXT};
    padding: 8px;
}}

QLabel {{ color: {TEXT}; }}
QLabel.dim {{ color: {TEXT_DIM}; font-size: 12px; }}
QLabel.mono {{ font-family: "JetBrains Mono", "Consolas", monospace; font-size: 12px; }}
QLabel.value {{ font-family: "JetBrains Mono", "Consolas", monospace; font-size: 13px; color: {TEXT}; }}
"""


# ============================================================================
# 辅助组件
# ============================================================================

class LED(QFrame):
    """状态指示灯"""
    def __init__(self, on=False):
        super().__init__()
        self._on = on
        self.setFixedSize(10, 10)
        self._update()

    def _update(self):
        self.setStyleSheet(f"border-radius: 5px; background-color: {'#4caf50' if self._on else '#666666'};")

    def set_on(self, on):
        self._on = on
        self._update()


class IOBitLED(QFrame):
    """单比特LED"""
    def __init__(self):
        super().__init__()
        self._on = False
        self.setFixedSize(12, 12)
        self._update()

    def _update(self):
        self.setStyleSheet(f"border-radius: 2px; background-color: {'#4caf50' if self._on else '#333333'}; border: 1px solid #555555;")

    def set_on(self, on):
        self._on = on
        self._update()


class IOLedRow(QWidget):
    """一行LED位显示"""
    def __init__(self, label, n_bits=16, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(4)

        self.name_label = QLabel(label)
        self.name_label.setFixedWidth(80)
        self.name_label.setStyleSheet("color: #888888; font-size: 12px;")
        layout.addWidget(self.name_label)

        self.leds = []
        led_layout = QHBoxLayout()
        led_layout.setSpacing(3)
        for i in range(n_bits):
            led = IOBitLED()
            self.leds.append(led)
            led_layout.addWidget(led)
        # 反转, bit0在右边
        for led in reversed(self.leds):
            led_layout.removeWidget(led)
            led_layout.insertWidget(0, led)
        layout.addLayout(led_layout)

        self.hex_label = QLabel("0x0000")
        self.hex_label.setFont(QFont("JetBrains Mono", 9))
        self.hex_label.setStyleSheet("color: #666666;")
        self.hex_label.setFixedWidth(60)
        layout.addWidget(self.hex_label)

        layout.addStretch()

    def set_bits(self, value):
        hex_str = f"0x{value & ((1 << len(self.leds)) - 1):0{((len(self.leds) + 3) // 4)}X}"
        self.hex_label.setText(hex_str)
        for i, led in enumerate(reversed(self.leds)):
            bit_pos = len(self.leds) - 1 - i
            led.set_on(bool(value & (1 << bit_pos)))


class SectionLabel(QLabel):
    """分组成员标签"""
    def __init__(self, text):
        super().__init__(text)
        self.setStyleSheet(f"color: {BLUE}; font-weight: bold; font-size: 13px; padding: 4px 0;")


# ============================================================================
# 主窗口
# ============================================================================

class RobotStatusGUI(QWidget):

    def __init__(self):
        super().__init__()
        self.robot_status = None
        self.timer = None
        self.is_updating = False
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("机械臂状态监控 - V3.9.3")
        self.setMinimumSize(800, 600)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # 导航栏
        main_layout.addWidget(self._create_nav())

        # 页签
        self.tabs = QTabWidget()
        self._create_dashboard_tab()
        self._create_joint_tab()
        self._create_tcp_tab()
        self._create_io_tab()
        self._create_force_tab()
        self._create_gripper_tab()
        self._create_extdev_tab()
        self._create_coord_tab()
        self._create_log_tab()
        main_layout.addWidget(self.tabs, 1)

    # ------------------------------------------------------------------------
    # 导航栏
    # ------------------------------------------------------------------------
    def _create_nav(self):
        nav = QFrame()
        nav.setStyleSheet(f"background-color: {BG_CARD}; border: 1px solid {BORDER}; border-radius: 6px; padding: 8px;")
        layout = QHBoxLayout(nav)
        layout.setContentsMargins(8, 4, 8, 4)

        # 标题
        title_layout = QHBoxLayout()
        self.led = LED(False)
        title = QLabel("机械臂状态监控")
        title.setFont(QFont("Microsoft YaHei", 15, QFont.Bold))
        title_layout.addWidget(self.led)
        title_layout.addWidget(title)
        layout.addLayout(title_layout)

        layout.addStretch()

        # 连接配置
        layout.addWidget(QLabel("IP:"))
        self.ip_input = QLineEdit("192.168.58.2")
        self.ip_input.setFixedWidth(110)
        layout.addWidget(self.ip_input)
        layout.addWidget(QLabel("端口:"))
        self.port_input = QSpinBox()
        self.port_input.setRange(1, 65535)
        self.port_input.setValue(8083)
        self.port_input.setFixedWidth(70)
        layout.addWidget(self.port_input)
        layout.addWidget(QLabel("周期:"))
        self.period_input = QSpinBox()
        self.period_input.setRange(10, 5000)
        self.period_input.setValue(100)
        self.period_input.setSuffix(" ms")
        self.period_input.setFixedWidth(90)
        layout.addWidget(self.period_input)

        self.start_btn = QPushButton("开始监控")
        self.start_btn.setObjectName("startBtn")
        self.start_btn.setFixedWidth(85)
        self.start_btn.clicked.connect(self.start_update)
        self.stop_btn = QPushButton("停止")
        self.stop_btn.setObjectName("stopBtn")
        self.stop_btn.setFixedWidth(60)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_update)
        layout.addWidget(self.start_btn)
        layout.addWidget(self.stop_btn)

        return nav

    # ------------------------------------------------------------------------
    # Tab: 仪表盘总览
    # ------------------------------------------------------------------------
    def _create_dashboard_tab(self):
        tab = QWidget()
        layout = QGridLayout(tab)
        layout.setSpacing(12)

        # --- 机器人状态 ---
        layout.addWidget(SectionLabel("机器人状态"), 0, 0, 1, 4)

        r = 1
        layout.addWidget(QLabel("运行模式:"), r, 0)
        self.d_mode = QLabel("-")
        self.d_mode.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.d_mode, r, 1)

        layout.addWidget(QLabel("错误码:"), r, 2)
        self.d_error = QLabel("-")
        self.d_error.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.d_error, r, 3)

        r += 1
        layout.addWidget(QLabel("程序状态:"), r, 0)
        self.d_program = QLabel("-")
        self.d_program.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.d_program, r, 1)

        layout.addWidget(QLabel("主故障码:"), r, 2)
        self.d_main_err = QLabel("-")
        self.d_main_err.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.d_main_err, r, 3)

        r += 1
        layout.addWidget(QLabel("子故障码:"), r, 0)
        self.d_sub_err = QLabel("-")
        self.d_sub_err.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.d_sub_err, r, 1)

        layout.addWidget(QLabel("帧号:"), r, 2)
        self.d_frame = QLabel("-")
        self.d_frame.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.d_frame, r, 3)

        # --- 关节角度 ---
        r += 1
        layout.addWidget(SectionLabel("关节角度 [rad]"), r, 0, 1, 4)
        r += 1
        self.d_joints = QLabel("-")
        self.d_joints.setFont(QFont("JetBrains Mono", 12))
        self.d_joints.setWordWrap(True)
        layout.addWidget(self.d_joints, r, 0, 1, 4)

        # --- 末端位姿 ---
        r += 1
        layout.addWidget(SectionLabel("末端位姿 [X Y Z mm | RX RY RZ °]"), r, 0, 1, 4)
        r += 1
        self.d_tcp = QLabel("-")
        self.d_tcp.setFont(QFont("JetBrains Mono", 12))
        self.d_tcp.setWordWrap(True)
        layout.addWidget(self.d_tcp, r, 0, 1, 4)

        # --- 关节力矩 ---
        r += 1
        layout.addWidget(SectionLabel("关节力矩 [N·m]"), r, 0, 1, 4)
        r += 1
        self.d_torque = QLabel("-")
        self.d_torque.setFont(QFont("JetBrains Mono", 12))
        self.d_torque.setWordWrap(True)
        layout.addWidget(self.d_torque, r, 0, 1, 4)

        # --- 程序信息 ---
        r += 1
        layout.addWidget(SectionLabel("程序信息"), r, 0, 1, 4)
        r += 1
        layout.addWidget(QLabel("程序名:"), r, 0)
        self.d_prog_name = QLabel("-")
        self.d_prog_name.setFont(QFont("JetBrains Mono", 11))
        layout.addWidget(self.d_prog_name, r, 1, 1, 3)

        self.tabs.addTab(tab, "Dashboard")

    # ------------------------------------------------------------------------
    # Tab: 关节状态
    # ------------------------------------------------------------------------
    def _create_joint_tab(self):
        tab = QWidget()
        layout = QGridLayout(tab)
        layout.setSpacing(10)

        layout.addWidget(SectionLabel("关节角度 [rad]"), 0, 0, 1, 6)
        self.j_joints = []
        for i in range(6):
            layout.addWidget(QLabel(f"J{i+1}:"), 1, i * 2)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 13))
            self.j_joints.append(lbl)
            layout.addWidget(lbl, 1, i * 2 + 1)

        layout.addWidget(SectionLabel("关节力矩 [N·m]"), 3, 0, 1, 6)
        self.j_torques = []
        for i in range(6):
            layout.addWidget(QLabel(f"J{i+1}:"), 4, i * 2)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 13))
            self.j_torques.append(lbl)
            layout.addWidget(lbl, 4, i * 2 + 1)

        self.tabs.addTab(tab, "关节状态")

    # ------------------------------------------------------------------------
    # Tab: 末端状态
    # ------------------------------------------------------------------------
    def _create_tcp_tab(self):
        tab = QWidget()
        layout = QGridLayout(tab)
        layout.setSpacing(10)

        layout.addWidget(SectionLabel("工具信息"), 0, 0, 1, 2)
        layout.addWidget(QLabel("工具ID:"), 1, 0)
        self.t_tool_id = QLabel("-")
        self.t_tool_id.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.t_tool_id, 1, 1)

        layout.addWidget(SectionLabel("末端位置 [mm]"), 3, 0, 1, 3)
        pos_labels = ["X:", "Y:", "Z:"]
        self.t_pos = []
        for i, lbl_text in enumerate(pos_labels):
            layout.addWidget(QLabel(lbl_text), 4, i * 2)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 13))
            self.t_pos.append(lbl)
            layout.addWidget(lbl, 4, i * 2 + 1)

        layout.addWidget(SectionLabel("末端姿态 [°]"), 6, 0, 1, 3)
        rpy_labels = ["RX:", "RY:", "RZ:"]
        self.t_rpy = []
        for i, lbl_text in enumerate(rpy_labels):
            layout.addWidget(QLabel(lbl_text), 7, i * 2)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 13))
            self.t_rpy.append(lbl)
            layout.addWidget(lbl, 7, i * 2 + 1)

        layout.addWidget(SectionLabel("工具坐标系"), 9, 0, 1, 3)
        self.t_tool_coord = QLabel("-")
        self.t_tool_coord.setFont(QFont("JetBrains Mono", 11))
        self.t_tool_coord.setWordWrap(True)
        layout.addWidget(self.t_tool_coord, 10, 0, 1, 3)

        layout.addWidget(SectionLabel("工件坐标系"), 11, 0, 1, 3)
        self.t_wobj_coord = QLabel("-")
        self.t_wobj_coord.setFont(QFont("JetBrains Mono", 11))
        self.t_wobj_coord.setWordWrap(True)
        layout.addWidget(self.t_wobj_coord, 12, 0, 1, 3)

        layout.addWidget(SectionLabel("外部工具坐标系"), 13, 0, 1, 3)
        self.t_extool_coord = QLabel("-")
        self.t_extool_coord.setFont(QFont("JetBrains Mono", 11))
        self.t_extool_coord.setWordWrap(True)
        layout.addWidget(self.t_extool_coord, 14, 0, 1, 3)

        layout.addWidget(SectionLabel("扩展轴坐标系"), 15, 0, 1, 3)
        self.t_exaxis_coord = QLabel("-")
        self.t_exaxis_coord.setFont(QFont("JetBrains Mono", 11))
        self.t_exaxis_coord.setWordWrap(True)
        layout.addWidget(self.t_exaxis_coord, 16, 0, 1, 3)

        self.tabs.addTab(tab, "末端状态")

    # ------------------------------------------------------------------------
    # Tab: IO状态
    # ------------------------------------------------------------------------
    def _create_io_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)

        # 数字输出
        layout.addWidget(SectionLabel("控制箱数字输出 DO"))
        self.io_do_h = IOLedRow("DO[15-8]", 8)
        self.io_do_l = IOLedRow("DO[7-0]", 8)
        layout.addWidget(self.io_do_h)
        layout.addWidget(self.io_do_l)

        # 数字输入
        layout.addWidget(SectionLabel("控制箱数字输入 DI"))
        self.io_di_h = IOLedRow("DI[15-8]", 8)
        self.io_di_l = IOLedRow("DI[7-0]", 8)
        layout.addWidget(self.io_di_h)
        layout.addWidget(self.io_di_l)

        # 工具端
        layout.addWidget(SectionLabel("工具末端数字IO"))
        self.io_tool_do = IOLedRow("TO[1-0]", 2)
        self.io_tool_di = IOLedRow("TI[1-0]", 2)
        tool_layout = QHBoxLayout()
        tool_layout.addWidget(self.io_tool_do)
        tool_layout.addWidget(self.io_tool_di)
        layout.addLayout(tool_layout)

        # 模拟量
        layout.addWidget(SectionLabel("模拟量输入/输出"))
        sim_layout = QGridLayout()
        sim_layout.addWidget(QLabel("控制箱AI:"), 0, 0)
        self.io_ai = QLabel("-")
        self.io_ai.setFont(QFont("JetBrains Mono", 12))
        sim_layout.addWidget(self.io_ai, 0, 1)
        sim_layout.addWidget(QLabel("工具AI:"), 0, 2)
        self.io_tool_ai = QLabel("-")
        self.io_tool_ai.setFont(QFont("JetBrains Mono", 12))
        sim_layout.addWidget(self.io_tool_ai, 0, 3)
        sim_layout.addWidget(QLabel("控制箱AO:"), 1, 0)
        self.io_ao = QLabel("-")
        self.io_ao.setFont(QFont("JetBrains Mono", 12))
        sim_layout.addWidget(self.io_ao, 1, 1)
        sim_layout.addWidget(QLabel("工具AO:"), 1, 2)
        self.io_tool_ao = QLabel("-")
        self.io_tool_ao.setFont(QFont("JetBrains Mono", 12))
        sim_layout.addWidget(self.io_tool_ao, 1, 3)
        layout.addLayout(sim_layout)

        layout.addStretch()
        self.tabs.addTab(tab, "IO状态")

    # ------------------------------------------------------------------------
    # Tab: 力传感器
    # ------------------------------------------------------------------------
    def _create_force_tab(self):
        tab = QWidget()
        layout = QGridLayout(tab)
        layout.setSpacing(10)

        layout.addWidget(SectionLabel("力传感器状态"), 0, 0, 1, 2)
        layout.addWidget(QLabel("激活状态:"), 1, 0)
        self.f_active = QLabel("-")
        self.f_active.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.f_active, 1, 1)

        layout.addWidget(SectionLabel("力/扭矩数据"), 3, 0, 1, 6)
        force_labels = ["Fx[N]:", "Fy[N]:", "Fz[N]:"]
        self.f_labels = []
        for i, lbl_text in enumerate(force_labels):
            layout.addWidget(QLabel(lbl_text), 4, i * 2)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 13))
            self.f_labels.append(lbl)
            layout.addWidget(lbl, 4, i * 2 + 1)

        torque_labels = ["Tx[N·m]:", "Ty[N·m]:", "Tz[N·m]:"]
        for i, lbl_text in enumerate(torque_labels):
            layout.addWidget(QLabel(lbl_text), 5, i * 2)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 13))
            self.f_labels.append(lbl)
            layout.addWidget(lbl, 5, i * 2 + 1)

        self.tabs.addTab(tab, "力传感器")

    # ------------------------------------------------------------------------
    # Tab: 夹爪
    # ------------------------------------------------------------------------
    def _create_gripper_tab(self):
        tab = QWidget()
        layout = QGridLayout(tab)
        layout.setSpacing(10)

        grip_labels = [
            ("位置:", "g_pos"),
            ("速度:", "g_spd"),
            ("电流:", "g_cur"),
            ("温度[°C]:", "g_tmp"),
            ("电压[V]:", "g_volt"),
        ]
        self.g_labels = {}
        for i, (lbl_text, key) in enumerate(grip_labels):
            layout.addWidget(QLabel(lbl_text), i, 0)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 13))
            self.g_labels[key] = lbl
            layout.addWidget(lbl, i, 1)

        layout.addWidget(SectionLabel("旋转夹爪"), 6, 0, 1, 2)
        layout.addWidget(QLabel("圈数:"), 7, 0)
        self.g_rot_num = QLabel("-")
        self.g_rot_num.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.g_rot_num, 7, 1)
        layout.addWidget(QLabel("速度:"), 8, 0)
        self.g_rot_spd = QLabel("-")
        self.g_rot_spd.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.g_rot_spd, 8, 1)
        layout.addWidget(QLabel("力矩:"), 9, 0)
        self.g_rot_torque = QLabel("-")
        self.g_rot_torque.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.g_rot_torque, 9, 1)

        self.tabs.addTab(tab, "夹爪")

    # ------------------------------------------------------------------------
    # Tab: 外部设备
    # ------------------------------------------------------------------------
    def _create_extdev_tab(self):
        tab = QWidget()
        layout = QGridLayout(tab)
        layout.setSpacing(10)

        # 外部伺服
        layout.addWidget(SectionLabel("外部伺服"), 0, 0, 1, 4)
        servo_items = [
            ("驱动器ID:", "s_id"),
            ("位置:", "s_pos"),
            ("速度:", "s_spd"),
            ("转矩:", "s_tor"),
            ("故障码:", "s_err"),
            ("状态:", "s_state"),
        ]
        self.s_labels = {}
        for i, (lbl_text, key) in enumerate(servo_items):
            r, c = divmod(i, 2)
            layout.addWidget(QLabel(lbl_text), r + 1, c * 2)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 11))
            self.s_labels[key] = lbl
            layout.addWidget(lbl, r + 1, c * 2 + 1)

        # 焊接
        r = 4
        layout.addWidget(SectionLabel("焊接状态"), r, 0, 1, 4)
        r += 1
        layout.addWidget(QLabel("焊接中断状态:"), r, 0)
        self.weld_breakoff = QLabel("-")
        self.weld_breakoff.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.weld_breakoff, r, 1)
        layout.addWidget(QLabel("焊接电弧状态:"), r, 2)
        self.weld_arc = QLabel("-")
        self.weld_arc.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.weld_arc, r, 3)

        # 外部轴
        r += 1
        layout.addWidget(SectionLabel("外部轴"), r, 0, 1, 4)
        r += 1
        layout.addWidget(QLabel("激活标志:"), r, 0)
        self.exa_act = QLabel("-")
        self.exa_act.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.exa_act, r, 1)
        layout.addWidget(QLabel("运动状态:"), r, 2)
        self.exa_motion = QLabel("-")
        self.exa_motion.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.exa_motion, r, 3)

        self.tabs.addTab(tab, "外部设备")

    # ------------------------------------------------------------------------
    # Tab: 坐标与负载
    # ------------------------------------------------------------------------
    def _create_coord_tab(self):
        tab = QWidget()
        layout = QGridLayout(tab)
        layout.setSpacing(10)

        coord_items = [
            ("工具坐标系:", "c_tool", 0),
            ("工件坐标系:", "c_wobj", 1),
            ("外部工具坐标系:", "c_extool", 2),
            ("扩展轴坐标系:", "c_exaxis", 3),
        ]
        self.c_labels = {}
        for lbl_text, key, row in coord_items:
            layout.addWidget(QLabel(lbl_text), row * 2, 0)
            lbl = QLabel("-")
            lbl.setFont(QFont("JetBrains Mono", 11))
            lbl.setWordWrap(True)
            self.c_labels[key] = lbl
            layout.addWidget(lbl, row * 2 + 1, 0, 1, 3)

        # 负载
        layout.addWidget(SectionLabel("负载"), 9, 0, 1, 2)
        layout.addWidget(QLabel("重量[kg]:"), 10, 0)
        self.c_load_weight = QLabel("-")
        self.c_load_weight.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.c_load_weight, 10, 1)
        layout.addWidget(QLabel("质心[mm]:"), 11, 0)
        self.c_load_cog = QLabel("-")
        self.c_load_cog.setFont(QFont("JetBrains Mono", 12))
        layout.addWidget(self.c_load_cog, 11, 1)

        self.tabs.addTab(tab, "坐标负载")

    # ------------------------------------------------------------------------
    # Tab: 日志
    # ------------------------------------------------------------------------
    def _create_log_tab(self):
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.tabs.addTab(self.log_text, "日志")

    # ------------------------------------------------------------------------
    # 启动/停止
    # ------------------------------------------------------------------------
    def start_update(self):
        if self.is_updating:
            return
        try:
            self.robot_status = AkaiFrStatus(
                ip_address=self.ip_input.text().strip(),
                port=self.port_input.value(),
                period_ms=self.period_input.value()
            )
        except Exception as e:
            QMessageBox.critical(self, "连接错误", f"无法连接到机械臂:\n{e}")
            return

        self.is_updating = True
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.ip_input.setEnabled(False)
        self.port_input.setEnabled(False)
        self.period_input.setEnabled(False)
        self.led.set_on(True)

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_status)
        self.timer.start(self.period_input.value())

        self.log("[INFO] 连接成功，开始监控...")

    def stop_update(self):
        if not self.is_updating:
            return
        self.is_updating = False
        if self.timer:
            self.timer.stop()
            self.timer = None
        if self.robot_status:
            self.robot_status.close()
            self.robot_status = None

        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.ip_input.setEnabled(True)
        self.port_input.setEnabled(True)
        self.period_input.setEnabled(True)
        self.led.set_on(False)

        self.log("[INFO] 已停止监控")

    def log(self, msg):
        self.log_text.append(msg)

    # ------------------------------------------------------------------------
    # 数据更新
    # ------------------------------------------------------------------------
    def update_status(self):
        if not self.robot_status or not self.is_updating:
            return

        ret = self.robot_status.update()
        if not ret:
            self.log("[ERROR] 通信错误")
            return

        rs = self.robot_status.status

        # Dashboard
        self.d_frame.setText(str(self.robot_status.frame_count))
        self._set_mode_color(self.d_mode, f"{rs.robot_mode} - {rs.robot_mode_msg}", rs.robot_mode)
        self._set_error_color(self.d_error, f"{rs.error_code} - {rs.error_code_msg}", rs.error_code)
        self._set_prog_color(self.d_program, f"{rs.program_state} - {rs.program_state_msg}", rs.program_state)
        self.d_main_err.setText(str(rs.main_err_code))
        self.d_sub_err.setText(str(rs.sub_err_code))

        joints = ", ".join(f"{v:.2f}" for v in rs.joint_positions)
        self.d_joints.setText(joints)

        pos = rs.tcp_position
        self.d_tcp.setText(f"{pos[0]:.2f}, {pos[1]:.2f}, {pos[2]:.2f} | {pos[3]:.2f}, {pos[4]:.2f}, {pos[5]:.2f}")

        torque = ", ".join(f"{v:.1f}" for v in rs.joint_torques)
        self.d_torque.setText(torque)

        self.d_prog_name.setText(f"{rs.program_name} (行:{rs.program_cur_line}/{rs.program_all_line_num})")

        # 关节状态
        for i, val in enumerate(rs.joint_positions):
            self.j_joints[i].setText(f"{val:.4f}")
        for i, val in enumerate(rs.joint_torques):
            self.j_torques[i].setText(f"{val:.2f}")

        # 末端状态
        self.t_tool_id.setText(str(rs.tool_id))
        for i, val in enumerate(pos[:3]):
            self.t_pos[i].setText(f"{val:.3f}")
        for i, val in enumerate(pos[3:6]):
            self.t_rpy[i].setText(f"{val:.3f}")
        self.t_tool_coord.setText(", ".join(f"{v:.2f}" for v in rs.tool_coord))
        self.t_wobj_coord.setText(", ".join(f"{v:.2f}" for v in rs.wobj_coord))
        self.t_extool_coord.setText(", ".join(f"{v:.2f}" for v in rs.extool_coord))
        self.t_exaxis_coord.setText(", ".join(f"{v:.2f}" for v in rs.exAxis_coord))

        # IO
        self.io_do_h.set_bits(rs.ctlbox_do[0])
        self.io_do_l.set_bits(rs.ctlbox_do[1])
        self.io_di_h.set_bits(rs.ctlbox_di[0])
        self.io_di_l.set_bits(rs.ctlbox_di[1])
        self.io_tool_do.set_bits(rs.tool_do & 0x03)
        self.io_tool_di.set_bits(rs.tool_di & 0x03)
        self.io_ai.setText(str(rs.ctlbox_ai))
        self.io_tool_ai.setText(str(rs.tool_ai))
        self.io_ao.setText(str(rs.ctlbox_ao))
        self.io_tool_ao.setText(str(rs.tool_ao))

        # 力传感器
        active_str = "已激活" if rs.force_sensor_active else "未激活"
        self.f_active.setText(active_str)
        self.f_active.setStyleSheet(f"color: {'#4caf50' if rs.force_sensor_active else '#888888'}; font-weight: bold;")
        force_vals = list(rs.force_sensor)
        for i, val in enumerate(force_vals[:3]):
            self.f_labels[i].setText(f"{val:.4f}")
        for i, val in enumerate(force_vals[3:6]):
            self.f_labels[i + 3].setText(f"{val:.4f}")

        # 夹爪
        self.g_labels["g_pos"].setText(str(rs.gripper_position))
        self.g_labels["g_spd"].setText(str(rs.gripper_speed))
        self.g_labels["g_cur"].setText(str(rs.gripper_current))
        self.g_labels["g_tmp"].setText(str(rs.gripper_tmp))
        self.g_labels["g_volt"].setText(str(rs.gripper_voltage))
        self.g_rot_num.setText(str(rs.gripper_rot_num))
        self.g_rot_spd.setText(str(rs.gripper_rot_speed))
        self.g_rot_torque.setText(str(rs.gripper_rot_torque))

        # 外部设备
        self.s_labels["s_id"].setText(str(rs.servo_id))
        self.s_labels["s_pos"].setText(f"{rs.servo_actual_pos:.3f}")
        self.s_labels["s_spd"].setText(f"{rs.servo_actual_speed:.3f}")
        self.s_labels["s_tor"].setText(f"{rs.servo_actual_torque:.3f}")
        self.s_labels["s_err"].setText(str(rs.servo_errcode))
        self.s_labels["s_state"].setText(str(rs.servo_state))
        self.weld_breakoff.setText(str(rs.weld_state[0]))
        self.weld_arc.setText(str(rs.weld_state[1]))
        self.exa_act.setText(str(rs.exaxis_act_flag))
        self.exa_motion.setText(str(rs.exaxis_motion_state))

        # 坐标负载
        self.c_labels["c_tool"].setText(", ".join(f"{v:.2f}" for v in rs.tool_coord))
        self.c_labels["c_wobj"].setText(", ".join(f"{v:.2f}" for v in rs.wobj_coord))
        self.c_labels["c_extool"].setText(", ".join(f"{v:.2f}" for v in rs.extool_coord))
        self.c_labels["c_exaxis"].setText(", ".join(f"{v:.2f}" for v in rs.exAxis_coord))
        self.c_load_weight.setText(f"{rs.load_weight}")
        self.c_load_cog.setText(", ".join(f"{v:.2f}" for v in rs.load_cog))

    def _set_mode_color(self, label, text, val):
        label.setText(text)
        if val == 0:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #4caf50;")
        elif val == 1:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #ff9800;")
        else:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #f44336;")

    def _set_error_color(self, label, text, val):
        label.setText(text)
        if val == 0:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #4caf50;")
        else:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #f44336;")

    def _set_prog_color(self, label, text, val):
        label.setText(text)
        if val == 1:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #4caf50;")
        elif val in [3, 4]:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #ff9800;")
        else:
            label.setStyleSheet("font-family: JetBrains Mono, Consolas; font-size: 13px; color: #f44336;")

    def closeEvent(self, event):
        if self.is_updating:
            self.stop_update()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    window = RobotStatusGUI()
    window.show()
    sys.exit(app.exec())
