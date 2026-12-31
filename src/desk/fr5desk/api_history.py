"""Routes of 历史数据 in maintenance mode: the recorded sessions, their results, a zip of them, deletion."""
from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path
from typing import List

from aiohttp import web

from fr5desk import history
from fr5desk.desk import DeskApp, body_of, desk_of, reply, teacher

routes = web.RouteTableDef()
BASE = "/api/maintenance/history"

log = logging.getLogger(__name__)


def zip_dir(desk: DeskApp) -> Path:
    """Where a zip waits to be saved; hidden, so that nobody chooses it to save the zip in."""
    return desk.sessions_root.parent / ".export"


async def clear_zip(desk: DeskApp) -> None:
    """No zip of student data stays behind. A disk that does not let go of it must not stop the software."""
    try:
        await asyncio.to_thread(history.clear, zip_dir(desk))
    except OSError:
        log.exception("暂存的 zip 没有删掉")


@contextlib.contextmanager
def _disk(text: str):
    """Say what did not work when the disk is full, read-only or gone."""
    try:
        yield
    except OSError as error:
        log.exception("%s", text)
        raise ValueError(f"{text}，请检查磁盘") from error


async def _keys(request: web.Request) -> tuple:
    body = await body_of(request)
    keys: List[str] = [str(key) for key in body.get("sessions") or []]
    return body, keys


async def _overview(desk: DeskApp) -> web.Response:
    found = await asyncio.to_thread(history.overview, desk.sessions_root)
    return reply({**found, "open": _open(desk)})


def _open(desk: DeskApp) -> List[str]:
    """What the group at the computer is doing."""
    return [desk.sessions[key].id for key in desk.begun]


@routes.get(BASE)
async def overview(request: web.Request) -> web.Response:
    return await _overview(teacher(request))


@routes.get(BASE + r"/results/{day:\d{8}}/{folder}/{name}")
async def result(request: web.Request) -> web.StreamResponse:
    info = request.match_info
    path = await asyncio.to_thread(history.result, teacher(request).sessions_root, f"{info['day']}/{info['folder']}", info["name"])
    if path is None:
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Cache-Control": "no-store"})


@routes.post(BASE + "/pack")
async def pack(request: web.Request) -> web.Response:
    desk = teacher(request)
    body, keys = await _keys(request)
    async with desk.busy_with("导出实验记录"):
        with _disk("导出没有完成"):
            path = await asyncio.to_thread(history.pack, desk.sessions_root, keys, str(body.get("what", "")), zip_dir(desk))
    return reply({"name": path.name, "url": f"{BASE}/zip/{path.name}"})


@routes.get(BASE + "/zip/{name}")
async def saved(request: web.Request) -> web.StreamResponse:
    folder = zip_dir(desk_of(request))
    path = folder / request.match_info["name"]
    if path.parent != folder or path.suffix != ".zip" or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


@routes.post(BASE + "/delete")
async def delete(request: web.Request) -> web.Response:
    desk = teacher(request)
    _, keys = await _keys(request)
    if set(_open(desk)) & set(keys):
        raise ValueError("正在做的实验不能删除")
    async with desk.busy_with("删除实验记录"):
        try:
            with _disk("有的文件没有删掉"):
                count = await asyncio.to_thread(history.delete, desk.sessions_root, keys)
        finally:
            desk.last_visit = [item for item in desk.last_visit if item.directory.is_dir()]      # still there to go on with
    desk.note(f"已删除 {count} 次实验的记录", "warn")
    return await _overview(desk)
