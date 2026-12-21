"""Station configuration: read and validate ``station.toml``; maintenance mode writes it back.

The file lives outside the repository (``~/.config/fr5/station.toml`` or ``FR5_STATION_CONFIG``;
template ``src/desk/station.example.toml``). A missing or invalid file never stops the software:
the station is then ``robot.enabled = false`` and the problems are shown, so the real-arm steps
stay locked until maintenance mode fixes the file.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import tomllib
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fr5desk import config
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
    Field("station.id", "工位号", "text", "", help="会话记录的目录名使用，学生界面不显示；只用字母、数字、连字符"),
    Field("station.name", "显示名", "text", ""),
    Field("station.institution", "报告单位行", "text", "", help="报告封面的单位，留空则不印"),
    Field("robot.enabled", "接实机", "bool", False, help="关闭时实机步骤锁住（备课电脑）"),
    Field("robot.ip", "控制器地址", "text", "", help="接实机时必填；环境变量 FR5_ROBOT_IP 优先"),
    Field("robot.global_speed", "全局速度", "number", 30, "%", minimum=1, maximum=100),
    Field("robot.move_speed", "MoveJ 速度上限", "number", 20, "%", minimum=1, maximum=100),
    Field("robot.restore_manual_on_exit", "退出时切回手动并去使能", "bool", True),
    Field("motion.beat_timeout_ms", "页面心跳超时", "number", 200, "ms", minimum=100, maximum=1000),
    Field("motion.shell_timeout_ms", "外壳心跳超时", "number", 300, "ms", minimum=150, maximum=2000),
    Field("motion.stop_accel_deg_s2", "受控停止减速度", "number", 500, "°/s²", minimum=100,
          maximum=robot_config.MAX_SERVO_ACCEL_DEG_S2),
    Field("motion.stop_ramp_min_s", "最短停止斜坡", "number", 0.1, "s", minimum=0.05, maximum=1.0),
    Field("server.control_port", "控制站点端口", "number", config.DEFAULT_CONTROL_PORT, minimum=1024, maximum=65535),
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
    def name(self) -> str:
        return str(self.get("station.name")) or "未配置工位"

    @property
    def robot_enabled(self) -> bool:
        """Real-arm steps are allowed only with a valid file that enables the robot."""
        return self.exists and not self.problems and bool(self.get("robot.enabled"))

    @property
    def robot_ip(self) -> str:
        return os.environ.get("FR5_ROBOT_IP") or str(self.get("robot.ip") or "") or robot_config.robot_ip()

    @property
    def control_port(self) -> int:
        return int(self.get("server.control_port"))

    def summary(self) -> Dict[str, object]:
        return {"id": self.id, "name": self.name, "robot_enabled": self.robot_enabled,
                "problems": list(self.problems), "config_path": str(self.path), "exists": self.exists,
                "institution": str(self.get("station.institution") or "")}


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
        problems.append("缺少工位号（station.id）")
    elif not all(ch.isalnum() or ch == "-" for ch in station_id):
        problems.append("工位号（station.id）只能用字母、数字和连字符")
    ip = str(cleaned.get("robot.ip", ""))
    if cleaned.get("robot.enabled") and (not ip or ip.startswith("<")):
        problems.append("接实机时必须填写控制器地址（robot.ip）")
    return cleaned, problems


def load(path: Optional[Path] = None) -> Station:
    path = Path(path) if path is not None else config.station_path()
    if not path.is_file():
        return Station({}, path, exists=False,
                       problems=[f"没有工位配置文件 {path}，请在维护模式中填写（模板 src/desk/station.example.toml）"])
    raw = path.read_bytes()
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        return Station({}, path, exists=True, sha256=hashlib.sha256(raw).hexdigest(),
                       problems=[f"工位配置无法解析：{error}"])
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
