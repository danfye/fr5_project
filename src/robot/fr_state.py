"""Helpers for reading the SDK's 20004 realtime state buffer safely.

The vendored SDK (src/robot/vendor/akai_fr_xmlrpc, case package V20260424) defines the
20004 struct for controller software v3.9.4: 1236 bytes = 5-byte header + 1229-byte payload
+ 2-byte checksum. If the SDK and controller versions ever differ (for example the V20260606
package, built for v3.9.5, against this controller), the SDK copies the whole receive buffer
into a struct of the wrong size: fields past the payload hold stale bytes and fields after
the first layout change are shifted. ``layout_matches`` detects that case and ``read_field``
returns None for fields past the payload.
"""
from __future__ import annotations

import ctypes
import time

# frame_head (2) + frame_cnt (1) + data_len (2) precede the payload; a 2-byte checksum follows.
_HEADER_BYTES = 5
_CHECKSUM_BYTES = 2


def layout_matches(pkg) -> bool:
    """True when the SDK struct size equals the packet the controller sent."""
    data_len = int(getattr(pkg, "data_len", 0))
    return data_len > 0 and ctypes.sizeof(type(pkg)) == _HEADER_BYTES + data_len + _CHECKSUM_BYTES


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


def controller_time(pkg):
    """Controller timestamp of the frame as (year, month, day, hour, minute, second, ms).

    The SDK field for the month is spelled ``mouth``. Returns None if not sent.
    """
    names = ("year", "mouth", "day", "hour", "minute", "second", "millisecond")
    values = [read_field(pkg, n) for n in names]
    return None if any(v is None for v in values) else tuple(int(v) for v in values)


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
