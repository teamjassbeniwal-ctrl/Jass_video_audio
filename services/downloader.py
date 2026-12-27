import logging
from pathlib import Path

from aiogram import Bot
from aiogram.types import Message

from config import settings

log = logging.getLogger(__name__)

MAX_BYTES = settings.MAX_LOCAL_DOWNLOAD_MB * 1024 * 1024


async def download_tg_file(bot: Bot, message: Message, dest_dir: Path, name_hint: str = "") -> Path:
    obj = message.document or message.video or message.audio
    if obj is None:
        raise ValueError("Message has no downloadable file")

    if getattr(obj, "file_size", 0) and obj.file_size > MAX_BYTES:
        raise ValueError(
            f"File too large: {obj.file_size / (1024*1024):.1f} MB "
            f"(limit {settings.MAX_LOCAL_DOWNLOAD_MB} MB)"
        )

    file_name = getattr(obj, "file_name", None) or name_hint or f"{obj.file_id}"
    dest = dest_dir / Path(file_name).name
    await bot.download(obj.file_id, destination=dest)
    log.info("Downloaded %s (%s bytes)", dest.name, dest.stat().st_size)
    return dest
