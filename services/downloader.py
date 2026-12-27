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

    log.info("Bot API base: %s", bot.session.api.base)
    log.info("is_local flag: %s", bot.session.api.is_local)

    if getattr(obj, "file_size", 0) and obj.file_size > MAX_BYTES:
        raise ValueError(
            f"File too large: {obj.file_size / (1024*1024):.1f} MB "
            f"(limit {settings.MAX_LOCAL_DOWNLOAD_MB} MB)"
        )

    file = await bot.get_file(obj.file_id)
    log.info("getFile returned file_path: %s", file.file_path)
    log.info("file_size: %s", file.file_size)

    file_name = getattr(obj, "file_name", None) or name_hint or f"{obj.file_id}"
    dest = dest_dir / Path(file_name).name

    # If the local server returned an absolute path, copy it directly
    if file.file_path and file.file_path.startswith("/"):
        log.info("Using absolute local path: %s", file.file_path)
        import shutil
        shutil.copy2(file.file_path, dest)
    else:
        log.info("Downloading over HTTP from local server")
        await bot.download(file.file_id, destination=dest)

    log.info("Downloaded %s (%s bytes)", dest.name, dest.stat().st_size)
    return dest
