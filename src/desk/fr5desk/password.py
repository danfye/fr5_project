"""The teacher's password of this computer: only its salted hash is kept, beside the station file.

Without the file everybody can enter the maintenance mode; the teacher sets the password there, or with
``PYTHONPATH=src/desk python3 -m fr5desk.password`` (asked for twice, or read from a pipe). A forgotten
password is dealt with by deleting the file. It keeps students from changing settings by accident; whoever
may write in the home directory of the lab's account can get around it.
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import hmac
import os
import sys
from pathlib import Path

from fr5desk import config

NAME = "teacher-password"
MIN_LENGTH = 6
_COST = {"n": 2 ** 14, "r": 8, "p": 1}


def path_beside(station_file: Path) -> Path:
    return Path(station_file).with_name(NAME)


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, **_COST)


def is_set(path: Path) -> bool:
    return path.exists()


def store(path: Path, password: str) -> None:
    if len(password) < MIN_LENGTH:
        raise ValueError(f"密码至少 {MIN_LENGTH} 位")
    salt = os.urandom(16)
    text = "scrypt {} {}\n".format(*(base64.b64encode(part).decode("ascii") for part in (salt, _hash(password, salt))))
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.unlink(missing_ok=True)
    with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as handle:
        handle.write(text)
    temporary.replace(path)


def matches(path: Path, password: str) -> bool:
    """Whether it is the password; ValueError when the file cannot be used (nobody gets in by damaging it)."""
    try:
        kind, salt, wanted = path.read_text(encoding="ascii").split()
        salt, wanted = base64.b64decode(salt, validate=True), base64.b64decode(wanted, validate=True)
        if kind != "scrypt":
            raise ValueError(kind)
    except (OSError, ValueError) as error:
        raise ValueError(f"密码文件不能用，请删除 {path} 后重新设置") from error
    return hmac.compare_digest(_hash(password, salt), wanted)


def main() -> int:
    if sys.stdin.isatty():
        password = getpass.getpass("新的教师密码：")
        if password != getpass.getpass("再输入一次："):
            print("两次输入不一样，没有保存。")
            return 1
    else:
        password = sys.stdin.readline().rstrip("\r\n")
    path = path_beside(config.station_path())
    try:
        store(path, password)
    except ValueError as error:
        print(error)
        return 1
    print(f"密码已保存（{path}）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
