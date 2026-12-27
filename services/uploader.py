import logging
from pathlib import Path
from typing import Optional

from aiogram.types import FSInputFile, Message

from database.settings import get_settings
from services.media_info import human_size
from utils.progress import ProgressTracker

log = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".m4v", ".ts", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".aac", ".flac", ".opus", ".ogg", ".m4a", ".ac3", ".wma"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

LOCAL_UPLOAD_LIMIT = 2000 * 1024 * 1024  # 2 GB ceiling


class ProgressFSInputFile(FSInputFile):
    """
    Same as FSInputFile, but reports upload progress synchronously on each read().
    NOTE: read() MUST stay synchronous — aiohttp calls it directly while building multipart form.
    """

    def __init__(self, path: Path, tracker: ProgressTracker, filename: Optional[str] = None):
        super().__init__(
            path=path,
            filename=filename or path.name,
            chunk_size=1024 * 1024,
        )
        self.tracker = tracker
        total = path.stat().st_size
        self.tracker.set_phase("Uploading", total_bytes=total)
        self.tracker.current_bytes = 0
        self.tracker.percent = 0.0

    def read(self, chunk_size: int = -1) -> bytes:  # <-- synchronous!
        chunk = super().read(chunk_size)
        if chunk:
            self.tracker.update_bytes(self.tracker.current_bytes + len(chunk))
            if self.tracker.total_bytes and self.tracker.current_bytes >= self.tracker.total_bytes:
                self.tracker.mark_upload_finalizing()
        return chunk


def _safe_err(e: Exception) -> str:
    """Escape < and > so Telegram HTML parser does not reject the message."""
    text = f"{e.__class__.__name__}: {str(e)[:200]}"
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def upload_result(
    message: Message,
    user_id: int,
    file_path: Path,
    caption_override: Optional[str] = None,
    tracker: Optional[ProgressTracker] = None,
) -> bool:
    if not file_path.exists():
        await message.answer(f"❌ Output missing: {file_path.name}")
        return False

    size = file_path.stat().st_size
    if size > LOCAL_UPLOAD_LIMIT:
        await message.answer(
            f"❌ Output is {human_size(size)} — above the 2 GB Telegram limit."
        )
        return False

    st = await get_settings(user_id)
    caption = caption_override if caption_override is not None else st.get("caption", "")
    mode = st.get("upload_mode", "document")
    thumb_id = st.get("thumbnail_file_id", "")
    ext = file_path.suffix.lower()
    size_txt = human_size(size)

    if tracker:
        tracker.set_phase("Uploading", total_bytes=size)
        await tracker.force_edit()
        input_file = ProgressFSInputFile(file_path, tracker)
    else:
        input_file = FSInputFile(file_path, filename=file_path.name)

    try:
        if ext in VIDEO_EXTS:
            cap = caption or f"🎬 {file_path.name} ({size_txt})"
            if mode == "media" or thumb_id:
                kwargs = {"caption": cap}
                if thumb_id:
                    kwargs["thumbnail"] = thumb_id
                await message.answer_video(input_file, **kwargs)
            else:
                await message.answer_document(input_file, caption=cap)
        elif ext in AUDIO_EXTS:
            cap = caption or f"🎵 {file_path.name} ({size_txt})"
            if mode == "media":
                await message.answer_audio(input_file, caption=cap)
            else:
                await message.answer_document(input_file, caption=cap)
        elif ext in IMAGE_EXTS:
            await message.answer_photo(input_file, caption=caption or f"🖼 {file_path.name}")
        else:
            await message.answer_document(
                input_file, caption=caption or f"📁 {file_path.name} ({size_txt})"
            )

        if tracker:
            tracker.percent = 100.0
            tracker.finalizing = False
            await tracker.stop()
            try:
                await tracker.message.delete()
            except Exception:
                pass
        return True
    except Exception as e:
        log.exception("upload failed")
        await message.answer(f"❌ Upload failed: {_safe_err(e)}")
        if tracker:
            await tracker.stop()
        return False
