"""The recorded sessions as a whole, for the teacher (UI spec §9): list, exported results, a zip to take away, deletion.

A session is known by its id, ``<YYYYMMDD>/<folder>``. Whatever comes from the page is looked up among the ids
found on the disk, so nothing outside the sessions folder can be read or deleted. A session whose
``session.json`` cannot be read is listed too: its data can still be taken away.
"""
from __future__ import annotations

import csv
import io
import logging
import os
import re
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from fr5desk import config
from fr5desk.records import Session

log = logging.getLogger(__name__)

DAY = re.compile(r"\d{8}")
SPARE_BYTES = 200 * 1024 * 1024     # left free on the disk beside a zip
EXPORTED = "已导出结果"
UNREADABLE = "记录读不出来"
WHAT = {"results": "实验结果", "data": "实验数据"}
ZIP = re.compile(rf"({'|'.join(WHAT.values())})_\d{{8}}_\d{{6}}\.zip")


def folders(sessions_root: Path) -> Dict[str, Path]:
    """The folder of every session by its id, the latest first."""
    found = {}
    for path in Path(sessions_root).glob("*/*/session.json"):
        folder = path.parent
        if DAY.fullmatch(folder.parent.name) and not folder.is_symlink() and not folder.parent.is_symlink():
            found[f"{folder.parent.name}/{folder.name}"] = folder
    return dict(sorted(found.items(), reverse=True))


def _load(folder: Path) -> Optional[Session]:
    try:
        session = Session.load(folder)
    except ValueError:
        return None
    parts = [*session.data["progress"].values(), *session.data["events"]]
    return session if all(isinstance(item, dict) for item in parts) else None


def _results(folder: Path, session: Optional[Session]) -> List[Path]:
    """The exported results of every condition, as the page to look at. Of one that was changed after the export, the last one written."""
    exported = folder / "report"
    names = []
    if session is not None:
        for fingerprint in session.data["conditions"]:
            stored = session.progress(fingerprint).get("report")
            if isinstance(stored, dict) and stored.get("base_name"):
                names.append(f"{Path(str(stored['base_name'])).name}.html")
    current = [exported / name for name in names if (exported / name).is_file()]
    return current or sorted(exported.glob("*.html"), key=lambda path: path.stat().st_mtime)[-1:]


def _files(folder: Path) -> List[Path]:
    """Everything recorded in a session; OSError when a part of it cannot be read.

    A link is left out: what it points to is not part of the session.
    """
    def stop(error: OSError) -> None:
        raise error

    found = [Path(base) / name for base, _, names in os.walk(folder, onerror=stop) for name in names]
    return sorted(path for path in found if not path.is_symlink() and path.is_file())


def _started(folder: Path, session: Optional[Session]) -> str:
    if session is not None:
        return str(session.data["started_at"])[:16].replace("T", " ")
    day, clock = folder.parent.name, folder.name[:6]
    text = f"{day[:4]}-{day[4:6]}-{day[6:]}"
    return f"{text} {clock[:2]}:{clock[2:4]}" if clock.isdigit() else text


def _entry(key: str, folder: Path) -> Dict[str, object]:
    session = _load(folder)
    whole = True
    try:
        pages, size = _results(folder, session), sum(path.stat().st_size for path in _files(folder))
    except OSError as error:            # the others are listed all the same
        log.warning("%s 不能全部读出：%s", key, error)
        whole, pages, size = False, [], 0
    if session is None or not whole:
        state = UNREADABLE
    elif pages:
        state = EXPORTED
    else:
        state = f"做到「{dict(config.STEPS[session.experiment])[session.last_step()]}」"
    return {"id": key, "started": _started(folder, session), "experiment": session.experiment if session else None,
            "students": [str(item) for item in session.data["students"]] if session else [], "state": state,
            "results": [path.name for path in pages], "bytes": size}


def overview(sessions_root: Path) -> Dict[str, object]:
    entries = [_entry(key, folder) for key, folder in folders(sessions_root).items()]
    return {"sessions": entries, "free_bytes": _free(sessions_root)}


def _free(path: Path) -> int:
    path = Path(path)
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free


def result(sessions_root: Path, key: str, name: str) -> Optional[Path]:
    """The page of one export in the list, None when there is no such one."""
    folder = folders(sessions_root).get(key)
    if folder is None:
        return None
    return next((path for path in _results(folder, _load(folder)) if path.name == name), None)


def _chosen(sessions_root: Path, keys: Sequence[str]) -> Dict[str, Path]:
    known = folders(sessions_root)
    if not keys:
        raise ValueError("请先选择实验记录")
    if any(key not in known for key in keys):
        raise ValueError("有的实验记录已经不在了，请重新打开这一页")
    return {key: known[key] for key in known if key in set(keys)}


def _list(chosen: Dict[str, Path]) -> bytes:
    """What is in the zip, as a table for a spreadsheet (UTF-8 with a mark, or Excel shows the text wrongly)."""
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(["开始时间", "实验", "学号", "完成情况", "文件夹"])
    for key, folder in chosen.items():
        entry = _entry(key, folder)
        name = config.EXPERIMENT_NAMES.get(str(entry["experiment"]), "")
        writer.writerow([entry["started"], name, "、".join(entry["students"]), entry["state"], key])
    return text.getvalue().encode("utf-8-sig")


def pack(sessions_root: Path, keys: Sequence[str], what: str, target_dir: Path) -> Path:
    """Write a zip of the chosen sessions into ``target_dir``, instead of the one made before.

    ``results``: the exported results only, as PDF where there is one, with the workbook; a folder per day. ``data``: everything recorded.
    """
    if what not in WHAT:
        raise ValueError("只能导出实验结果或实验数据")
    chosen = _chosen(sessions_root, keys)
    files: List[tuple] = []
    for key, folder in chosen.items():
        if what == "results":
            for page in _results(folder, _load(folder)):
                pdf, sheet = page.with_suffix(".pdf"), page.with_suffix(".xlsx")
                files += [(path, f"{folder.parent.name}/{path.name}")
                          for path in (pdf if pdf.is_file() else page, sheet) if path.is_file()]
        else:
            files += [(path, f"{key}/{path.relative_to(folder).as_posix()}") for path in _files(folder)]
    if not files:
        raise ValueError("选中的实验还没有导出过结果")
    clear(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    if sum(path.stat().st_size for path, _ in files) + SPARE_BYTES > _free(target_dir):
        raise ValueError("磁盘空间不够，请少选一些")
    target = target_dir / f"{WHAT[what]}_{datetime.now():%Y%m%d_%H%M%S}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as archive:
        if what == "data":
            archive.writestr("清单.csv", _list(chosen))
        for path, name in files:
            archive.write(path, name)
    return target


def clear(target_dir: Path) -> None:
    """Remove the zips made here, nothing else; one that is being saved is still read to its end."""
    if not target_dir.is_dir():
        return
    for path in list(target_dir.iterdir()):
        if ZIP.fullmatch(path.name):
            path.unlink()
    if not any(target_dir.iterdir()):
        target_dir.rmdir()


def delete(sessions_root: Path, keys: Sequence[str]) -> int:
    """Delete the chosen sessions for good; how many.

    Each is moved out of the sessions folder first: one that cannot be removed completely, or the power going
    off, leaves no half session in the list. What was left over goes with a later deletion, if it can; OSError
    when something of the chosen ones is still on the disk.
    """
    chosen = _chosen(sessions_root, keys)
    leaving = Path(sessions_root).resolve().parent / ".deleted"      # beside the real folder: a move, not a copy
    leaving.mkdir(exist_ok=True)
    earlier = set(leaving.iterdir())
    for key, folder in chosen.items():
        target, number = leaving / key.replace("/", "_"), 1
        while target.exists():
            number += 1
            target = leaving / f"{key.replace('/', '_')}-{number}"
        folder.rename(target)
        try:
            folder.parent.rmdir()       # the day, when this was its last session
        except OSError:
            pass
    failed = None
    for folder in list(leaving.iterdir()):
        try:
            shutil.rmtree(folder)
        except OSError as error:
            log.warning("%s 没有删掉：%s", folder, error)
            failed = failed if folder in earlier else error
    if failed is not None:
        raise failed
    if not any(leaving.iterdir()):
        leaving.rmdir()
    return len(chosen)
