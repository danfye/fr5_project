"""Station configuration: read and validate ``station.toml``; maintenance mode writes it back.

The file lives outside the repository (``~/.config/fr5/station.toml`` or ``FR5_STATION_CONFIG``;
template ``src/desk/station.example.toml``). A missing or invalid file never stops the software:
the station is then ``robot.enabled = false`` and the problems are shown, so the real-arm steps
stay locked until maintenance mode fixes the file.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fr5desk import config
from fr5lab import ft
from fr5lab.experiments.statics.presets import WEIGHTS_G
from fr5lab.robot import config as robot_config


@dataclass(frozen=True)
class Field:
    key: str            # "section.name"
    label: str
    kind: str           # text | number | bool
    default: object
    unit: str = ""
    help: str = ""
    minimum: Optional[float] = None
    maximum: Optional[float] = None


FIELDS: Tuple[Field, ...] = (
    Field("station.id", "实验台编号", "text", "", help="实验数据文件夹的名称，只用字母、数字和连字符"),
    Field("station.institution", "单位名称", "text", "", help="印在报告标题下方，留空则不印"),
    Field("robot.enabled", "连接机械臂", "bool", False, help="没有机械臂的电脑不要启用"),
    Field("robot.ip", "控制器地址", "text", "", help="启用机械臂时必填"),
    Field("robot.global_speed", "全局速度", "number", 30, "%", minimum=1, maximum=100),
    Field("robot.move_speed", "移到起点的速度上限", "number", 20, "%", minimum=1, maximum=100),
    Field("robot.restore_manual_on_exit", "退出时切回手动模式并去使能", "bool", True),
    Field("motion.beat_timeout_ms", "界面无响应的停止时间", "number", 200, "ms", minimum=100, maximum=1000,
          help="运行时软件界面超过这段时间没有响应，机械臂就停止"),
    Field("motion.shell_timeout_ms", "窗口无响应的停止时间", "number", 300, "ms", minimum=150, maximum=2000,
          help="运行时软件窗口超过这段时间没有响应，机械臂就停止"),
    Field("motion.stop_accel_deg_s2", "停止时的减速度", "number", 500, "°/s²", minimum=100,
          maximum=robot_config.MAX_SERVO_ACCEL_DEG_S2),
    Field("motion.stop_ramp_min_s", "停止时的最短减速时间", "number", 0.1, "s", minimum=0.05, maximum=0.5),
    Field("motion.allow_slow", "允许慢速运动", "bool", False,
          help="老师试走或检查设备时打开，时长可以到 6 s；动作太慢时加速度不作判定"),
    Field("ft_sensor.thickness_mm", "传感器厚度", "number", ft.THICKNESS_MM, "mm", minimum=10, maximum=60,
          help="用卡尺量；传感器坐标系的原点在它的下端面"),
    Field("ft_sensor.calibration_valid_days", "传感器标定的有效期", "number", 180, "天", minimum=1, maximum=400),
    Field("statics.weights_g", "砝码", "text", ", ".join(map(str, WEIGHTS_G)), "g", help="每个砝码的标称质量，用逗号隔开"),
    Field("statics.hook_mass_g", "一个挂钩的质量", "number", 0, "g", minimum=0, maximum=200),
    Field("statics.g_m_s2", "重力加速度", "number", ft.GRAVITY_M_S2, "m/s²", minimum=9.7, maximum=9.9),
    Field("server.control_port", "软件端口", "number", config.DEFAULT_CONTROL_PORT, minimum=1024, maximum=65535),
)
FIELD_BY_KEY = {item.key: item for item in FIELDS}


@dataclass
class Station:
    values: Dict[str, object]
    path: Path
    exists: bool
    sha256: Optional[str] = None
    problems: List[str] = field(default_factory=list)

    def get(self, key: str) -> object:
        return self.values.get(key, FIELD_BY_KEY[key].default)

    @property
    def id(self) -> str:
        return str(self.get("station.id")) or "未配置"

    @property
    def robot_enabled(self) -> bool:
        """Real-arm steps are allowed only with a valid file that enables the robot."""
        return self.exists and not self.problems and bool(self.get("robot.enabled"))

    @property
    def robot_ip(self) -> str:
        return os.environ.get("FR5_ROBOT_IP") or str(self.get("robot.ip") or "") or robot_config.robot_ip()

    @property
    def weights_g(self) -> Tuple[int, ...]:
        return _weights(str(self.get("statics.weights_g")))

    @property
    def control_port(self) -> int:
        return int(self.get("server.control_port"))

    def summary(self) -> Dict[str, object]:
        return {"id": self.id, "robot_enabled": self.robot_enabled,
                "problems": list(self.problems), "config_path": str(self.path), "exists": self.exists,
                "institution": str(self.get("station.institution") or "")}


def _weights(text: str) -> Tuple[int, ...]:
    """The set of weights as entered, lightest first; ValueError when it is not a list of whole grams."""
    grams = sorted(int(part) for part in re.split(r"[,，、\s]+", text.strip()) if part)
    if not grams or grams[0] <= 0:
        raise ValueError("砝码（statics.weights_g）应为用逗号隔开的克数，如 100, 200, 500")
    return tuple(grams)


def _flatten(data: Dict[str, object]) -> Dict[str, object]:
    flat = {}
    for section, entries in data.items():
        if isinstance(entries, dict):
            for name, value in entries.items():
                flat[f"{section}.{name}"] = value
    return flat


def validate(values: Dict[str, object]) -> Tuple[Dict[str, object], List[str]]:
    """Known keys with their types checked; returns the cleaned values and the problems (Chinese)."""
    cleaned, problems = {}, []
    for item in FIELDS:
        if item.key not in values:
            continue
        value = values[item.key]
        if item.kind == "bool":
            if not isinstance(value, bool):
                problems.append(f"{item.label}（{item.key}）应为 true 或 false")
                continue
        elif item.kind == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                problems.append(f"{item.label}（{item.key}）应为数字")
                continue
            if (item.minimum is not None and value < item.minimum) or (item.maximum is not None and value > item.maximum):
                problems.append(f"{item.label}（{item.key}）= {value:g} 超出 {item.minimum:g}–{item.maximum:g}")
                continue
        else:
            value = str(value).strip()
        cleaned[item.key] = value
    station_id = str(cleaned.get("station.id", ""))
    if not station_id:
        problems.append("缺少实验台编号（station.id）")
    elif not all(ch.isalnum() or ch == "-" for ch in station_id):
        problems.append("实验台编号（station.id）只能用字母、数字和连字符")
    if "statics.weights_g" in cleaned:
        try:
            _weights(str(cleaned["statics.weights_g"]))
        except ValueError:
            problems.append("砝码（statics.weights_g）应为用逗号隔开的克数，如 100, 200, 500")
            del cleaned["statics.weights_g"]
    ip = str(cleaned.get("robot.ip", ""))
    if cleaned.get("robot.enabled") and (not ip or ip.startswith("<")):
        problems.append("启用机械臂时必须填写控制器地址（robot.ip）")
    return cleaned, problems


def load(path: Optional[Path] = None) -> Station:
    path = Path(path) if path is not None else config.station_path()
    if not path.is_file():
        return Station({}, path, exists=False,
                       problems=[f"还没有参数文件 {path}，请填写后保存"])
    raw = path.read_bytes()
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        return Station({}, path, exists=True, sha256=hashlib.sha256(raw).hexdigest(),
                       problems=[f"参数文件无法读取：{error}"])
    values, problems = validate(_flatten(data))
    return Station(values, path, exists=True, sha256=hashlib.sha256(raw).hexdigest(), problems=problems)


def save(values: Dict[str, object], path: Optional[Path] = None) -> Tuple[Station, Optional[Path]]:
    """Validate and write ``values``; the previous file is kept as ``station.toml.bak-<time>``.

    Raises ValueError with the problems when the values are invalid (nothing is written).
    """
    import tomli_w

    path = Path(path) if path is not None else config.station_path()
    cleaned, problems = validate(values)
    if problems:
        raise ValueError("；".join(problems))
    backup = None
    if path.is_file():
        backup = path.with_name(f"{path.name}.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
    nested: Dict[str, Dict[str, object]] = {}
    for key, value in cleaned.items():
        section, name = key.split(".", 1)
        nested.setdefault(section, {})[name] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(tomli_w.dumps(nested).encode("utf-8"))
    temporary.replace(path)
    return load(path), backup


def form(station: Station) -> Dict[str, object]:
    """What the maintenance page edits: current values, field descriptions and problems."""
    return {
        "path": str(station.path),
        "exists": station.exists,
        "values": {item.key: station.get(item.key) for item in FIELDS},
        "fields": [{"key": item.key, "label": item.label, "type": item.kind, "unit": item.unit, "help": item.help,
                    "min": item.minimum, "max": item.maximum} for item in FIELDS],
        "problems": list(station.problems),
    }
