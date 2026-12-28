import asyncio
import logging
import time
from pathlib import Path
from typing import Optional

import aiohttp
from aiogram import Bot
from aiogram.types import Message

from config import settings
from services.job_manager import JobCancelled
from utils.progress import ProgressTracker, make_bar, human_bytes

log = logging.getLogger(__name__)

MAX_BYTES = settings.MAX_LOCAL_DOWNLOAD_MB * 1024 * 1024
CHUNK_SIZE = 1024 * 1024  # 1 MB
COPY_CHUNK = 4 * 1024 * 1024  # 4 MB for fast local copy


async def _get_file_cancellable(bot: Bot, file_id: str, cancel_event: asyncio.Event):
    task = asyncio.create_task(bot.get_file(file_id))
    cancel_task = asyncio.create_task(cancel_event.wait())
    done, pending = await asyncio.wait(
        {task, cancel_task}, return_when=asyncio.FIRST_COMPLETED
    )
    if cancel_task in done and cancel_event.is_set():
        task.cancel()
        try:
            await task
        except Exception:
            pass
        raise JobCancelled("Cancelled while fetching file from Telegram")
    cancel_task.cancel()
    return await task


async def download_by_file_id(
    bot: Bot,
    file_id: str,
    dest_dir: Path,
    file_name: str,
    tracker: Optional[ProgressTracker] = None,
    cancel_event: Optional[asyncio.Event] = None,
    expected_size: int = 0,
) -> Path:
    if expected_size and expected_size > MAX_BYTES:
        raise ValueError(
            f"File too large: {expected_size / (1024*1024):.1f} MB "
            f"(limit {settings.MAX_LOCAL_DOWNLOAD_MB} MB)"
        )

    if cancel_event is None:
        cancel_event = asyncio.Event()

    safe_name = Path(file_name).name or f"{file_id[:10]}.bin"
    dest = dest_dir / safe_name

    if tracker:
        tracker.set_phase("Downloading", total_bytes=expected_size)
        await tracker.force_edit()

    # getFile — if local server is cold, this may take long (fetching from TG to disk)
    file = await _get_file_cancellable(bot, file_id, cancel_event)
    total_size = file.file_size or expected_size or 0
    file_path = file.file_path or ""

    if tracker:
        tracker.set_phase("Downloading", total_bytes=total_size)
        await tracker.force_edit()

    # ---- Case 1: Local Bot API absolute disk path (--local) ----
    local_path = Path(file_path) if file_path.startswith("/") else None
    if local_path and local_path.exists():
        log.info("Local Bot API absolute path: %s", local_path)
        size = local_path.stat().st_size
        if tracker:
            tracker.set_phase("Downloading", total_bytes=size)
            await tracker.force_edit()

        copied = 0
        t0 = time.monotonic()
        with open(local_path, "rb") as src_f, open(dest, "wb") as dst_f:
            while True:
                if cancel_event.is_set():
                    raise JobCancelled("Cancelled during local copy")
                chunk = src_f.read(COPY_CHUNK)
                if not chunk:
                    break
                dst_f.write(chunk)
                copied += len(chunk)
                if tracker:
                    tracker.update_bytes(copied)
                    # Force edit more frequently for small files, but keep 2.5s minimum
                    await tracker.force_edit()

        if tracker:
            tracker.percent = 100.0
            await tracker.force_edit()
        log.info("Local copy done: %s -> %s (%.2f MB in %.2fs)",
                 local_path, dest, copied / (1024*1024), time.monotonic() - t0)
        return dest

    # ---- Case 2: HTTP download ----
    url = bot.session.api.file_url(bot.token, file_path)
    downloaded = 0
    timeout = aiohttp.ClientTimeout(total=None, connect=60, sock_read=1800)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(url) as resp:
            resp.raise_for_status()
            if total_size == 0:
                total_size = int(resp.headers.get("Content-Length", 0) or 0)
                if tracker:
                    tracker.total_bytes = total_size
            with open(dest, "wb") as f:
                async for chunk in resp.content.iter_chunked(CHUNK_SIZE):
                    if cancel_event.is_set():
                        raise JobCancelled("Cancelled during HTTP download")
                    f.write(chunk)
                    downloaded += len(chunk)
                    if tracker:
                        tracker.update_bytes(downloaded)
                        await tracker.force_edit()

    if tracker:
        tracker.percent = 100.0
        await tracker.force_edit()
    return dest


async def download_tg_file(
    bot: Bot,
    message: Message,
    dest_dir: Path,
    name_hint: str = "",
) -> Path:
    obj = message.document or message.video or message.audio
    if obj is None:
        raise ValueError("Message has no downloadable file")
    file_name = getattr(obj, "file_name", None) or name_hint or f"{obj.file_id}"
    return await download_by_file_id(
        bot=bot,
        file_id=obj.file_id,
        dest_dir=dest_dir,
        file_name=file_name,
        expected_size=getattr(obj, "file_size", 0) or 0,
    )
