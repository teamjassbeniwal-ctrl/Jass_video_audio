import logging
from pathlib import Path

from aiogram.types import FSInputFile, Message

from database.settings import get_settings
from services.media_info import human_size

log = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".m4v", ".ts", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".aac", ".flac", ".opus", ".ogg", ".m4a", ".ac3", ".wma"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

LOCAL_UPLOAD_LIMIT = 2000 * 1024 * 1024  # 2 GB safe ceiling


async def upload_result(
    message: Message,
    user_id: int,
    file_path: Path,
    caption_override: str | None = None,
) -> bool:
    if not file_path.exists():
        await message.answer(f"❌ Output missing: {file_path.name}")
        return False

    size = file_path.stat().st_size
    if size > LOCAL_UPLOAD_LIMIT:
        await message.answer(
            f"❌ Output is {human_size(size)} — above the 2 GB Telegram limit.\n"
            f"This file cannot be uploaded through Telegram."
        )
        return False

    st = await get_settings(user_id)
    caption = caption_override if caption_override is not None else st.get("caption", "")
    mode = st.get("upload_mode", "document")
    thumb_id = st.get("thumbnail_file_id", "")
    ext = file_path.suffix.lower()

    input_file = FSInputFile(file_path, filename=file_path.name)
    size_txt = human_size(size)

    try:
        if ext in VIDEO_EXTS:
            if mode == "media" and not thumb_id:
                await message.answer_video(
                    input_file,
                    caption=caption or f"🎬 {file_path.name} ({size_txt})",
                )
            elif thumb_id:
                await message.answer_video(
                    input_file,
                    caption=caption or f"🎬 {file_path.name} ({size_txt})",
                    thumbnail=thumb_id,
                )
            else:
                await message.answer_document(
                    input_file,
                    caption=caption or f"📁 {file_path.name} ({size_txt})",
                )
        elif ext in AUDIO_EXTS:
            if mode == "media":
                await message.answer_audio(
                    input_file,
                    caption=caption or f"🎵 {file_path.name} ({size_txt})",
                )
            else:
                await message.answer_document(
                    input_file,
                    caption=caption or f"📁 {file_path.name} ({size_txt})",
                )
        elif ext in IMAGE_EXTS:
            await message.answer_photo(input_file, caption=caption or f"🖼 {file_path.name}")
        else:
            await message.answer_document(
                input_file, caption=caption or f"📁 {file_path.name} ({size_txt})"
            )
        return True
    except Exception as e:
        log.exception("upload failed")
        await message.answer(f"❌ Upload failed: {e.__class__.__name__}: {str(e)[:200]}")
        return False
