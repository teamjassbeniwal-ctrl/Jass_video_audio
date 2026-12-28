import asyncio
import logging
import time
from pathlib import Path
from typing import Optional

from aiogram.types import FSInputFile, Message

from database.settings import get_settings
from services.media_info import human_size
from utils.progress import ProgressTracker, make_bar

log = logging.getLogger(__name__)

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".m4v", ".ts", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".aac", ".flac", ".opus", ".ogg", ".m4a", ".ac3", ".wma"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}

LOCAL_UPLOAD_LIMIT = 2000 * 1024 * 1024  # 2 GB ceiling
UPLOAD_FAKE_DURATION_SEC = 25  # visual-only progress bar length


def _safe_err(e: Exception) -> str:
    text = f"{e.__class__.__name__}: {str(e)[:200]}"
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def _animate_upload(tracker: Optional[ProgressTracker], total_bytes: int, stop: asyncio.Event) -> None:
    """Ticks the bar up to 95% while upload is in flight. Stops when `stop` is set."""
    if tracker is None:
        return
    tracker.set_phase("Uploading", total_bytes=total_bytes)
    tracker.current_bytes = 0
    tracker.percent = 0.0
    start = time.monotonic()

    while not stop.is_set():
        elapsed = time.monotonic() - start
        # Asymptotic progress: climbs toward 95% over UPLOAD_FAKE_DURATION_SEC
        fake_pct = min(95.0, (elapsed / UPLOAD_FAKE_DURATION_SEC) * 95.0)
        tracker.percent = fake_pct
        tracker.current_bytes = int(total_bytes * (fake_pct / 100.0))
        tracker.speed_bps = tracker.current_bytes / max(0.1, elapsed)
        remaining = (100.0 - fake_pct) / 95.0 * UPLOAD_FAKE_DURATION_SEC
        tracker.eta_seconds = max(0.0, remaining)
        await tracker.force_edit()
        try:
            await asyncio.wait_for(stop.wait(), timeout=2.5)
        except asyncio.TimeoutError:
            pass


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

    input_file = FSInputFile(file_path, filename=file_path.name)

    stop_event = asyncio.Event()
    animator = None
    if tracker:
        tracker.set_phase("Uploading", total_bytes=size)
        await tracker.force_edit()
        animator = asyncio.create_task(_animate_upload(tracker, size, stop_event))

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

        stop_event.set()
        if animator:
            animator.cancel()
            try:
                await animator
            except asyncio.CancelledError:
                pass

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
        stop_event.set()
        if animator:
            animator.cancel()
            try:
                await animator
            except asyncio.CancelledError:
                pass
        log.exception("upload failed")
        await message.answer(f"❌ Upload failed: {_safe_err(e)}")
        if tracker:
            await tracker.stop()
        return False
