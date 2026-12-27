import logging
from pathlib import Path

from aiogram import Bot
from aiogram.types import Message

log = logging.getLogger(__name__)


async def download_tg_file(bot: Bot, message: Message, dest_dir: Path, name_hint: str = "") -> Path:
    """Download the file attached to `message` (document/video/audio)."""
    obj = message.document or message.video or message.audio
    if obj is None:
        raise ValueError("Message has no downloadable file")

    file_name = getattr(obj, "file_name", None) or name_hint or f"{obj.file_id}"
    safe = Path(file_name).name
    dest = dest_dir / safe
    await bot.download(obj.file_id, destination=dest)
    log.info("Downloaded %s -> %s", obj.file_id[:12], dest)
    return dest
