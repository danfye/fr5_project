"""Helpers for reading the SDK's 20004 realtime state buffer safely.

The SDK struct ``RobotStatePkg`` follows controller software v3.9.5 (2673 bytes). Controller
v3.9.4, as on the lab FR5, sends a shorter payload (``data_len`` = 1229), and the SDK copies
the whole receive buffer into the struct, so fields past the payload (``rbtEnableState``,
``jointDriverTorque``, ``jointDriverTemperature``, the date fields, ``servoJCmdNum``) hold
stale bytes. ``read_field`` returns ``None`` for those instead of the stale value.
"""
from __future__ import annotations

import time

# frame_head (2) + frame_cnt (1) + data_len (2) precede the payload.
_HEADER_BYTES = 5


def field_received(pkg, name: str) -> bool:
    """Return False when ``name`` lies beyond the payload the controller sent."""
    descriptor = getattr(type(pkg), name, None)
    data_len = getattr(pkg, "data_len", None)
    if descriptor is None or data_len is None or not hasattr(descriptor, "offset"):
        return True
    return descriptor.offset + descriptor.size <= _HEADER_BYTES + int(data_len)


def read_field(pkg, name: str):
    """Return a scalar as int/float, an array as a list, or None if the field was not sent."""
    if not field_received(pkg, name):
        return None
    value = getattr(pkg, name)
    if isinstance(value, (int, float)):
        return value
    return list(value)


def wait_first_frame(robot, timeout: float = 3.0) -> bool:
    """Wait until the SDK has received a 20004 frame (data_len > 0) and the frame counter moves."""
    deadline = time.monotonic() + timeout
    first = None
    while time.monotonic() < deadline:
        pkg = getattr(robot, "robot_state_pkg", None)
        if pkg is not None and int(getattr(pkg, "data_len", 0)) > 0:
            if first is None:
                first = int(pkg.frame_cnt)
            elif int(pkg.frame_cnt) != first:
                return True
        time.sleep(0.01)
    return False
