"""Where the FR5 controller is and the fixed settings the experiments use with it.

This is the only place the controller address is defined. Set ``FR5_ROBOT_IP`` to use
another controller.
"""
from __future__ import annotations

import os

from fr5lab.model import TOOL_LENGTH_MM
from fr5lab.trajectory import SAMPLE_PERIOD_S

DEFAULT_ROBOT_IP = "192.168.58.2"
ROBOT_IP_ENV = "FR5_ROBOT_IP"
STATE_PORT = 20004

# Tool 1: 195.36 mm along the flange z axis (docs/hardware/FR5实机物理量手册.md, section 1).
TOOL_ID = 1
USER_ID = 0
TOOL_COORD = (0.0, 0.0, TOOL_LENGTH_MM, 0.0, 0.0, -90.0)
TOOL_TYPE = 0
TOOL_INSTALL = 0
TOOL_LOAD_NUM = 0

# ServoJ: joint-space commands, one per trajectory sample.
SERVO_CMD_TYPE = 1
SERVO_PERIOD_S = SAMPLE_PERIOD_S
SERVO_AXIS_POS = (0.0, 0.0, 0.0, 0.0)

DEFAULT_GLOBAL_SPEED = 30.0

# The first ServoJ point must be this close to where the arm is, or the controller gets a step.
START_POSE_TOLERANCE_DEG = 0.5

# Lab limits on the ServoJ stream, checked before any motion: a third of the FR5's rated
# 180 °/s, and an acceleration well above every planned run yet below a step from rest to
# 8 °/s within one 8 ms sample.
MAX_SERVO_RATE_DEG_S = 60.0
MAX_SERVO_ACCEL_DEG_S2 = 1000.0


def robot_ip() -> str:
    """Controller address: ``FR5_ROBOT_IP`` if set, otherwise the factory default."""
    return os.environ.get(ROBOT_IP_ENV, "").strip() or DEFAULT_ROBOT_IP
