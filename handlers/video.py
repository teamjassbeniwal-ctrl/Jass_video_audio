import logging
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from keyboards.video import video_tools_menu, format_menu
from services import video_processor as vp
from services.downloader import download_tg_file, download_by_file_id
from services.job_manager import JobCancelled, job_manager
from services.media_info import ffprobe, human_size, human_duration
from services.uploader import upload_result
from utils.progress import ProgressTracker, progress_keyboard

log = logging.getLogger(__name__)
router = Router(name="video")


# ---------------------------------------------------------------------------
# Entry: video received
# ---------------------------------------------------------------------------

@router.message(F.video | (F.document & F.document.mime_type.startswith("video/")))
async def on_video(message: Message, state: FSMContext) -> None:
    await state.clear()
    obj = message.video or message.document
    await state.update_data(
        kind="video",
        src_file_id=obj.file_id,
        src_file_name=getattr(obj, "file_name", None) or f"{obj.file_id[:8]}.mp4",
        src_file_size=getattr(obj, "file_size", 0) or 0,
    )
    await message.answer(
        "🎬 <b>Video received</b>\nChoose a tool:",
        reply_markup=video_tools_menu(),
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _make_tracker(call_or_msg: Message, job_id: str, filename: str, total_bytes: int) -> ProgressTracker:
    prog_msg = await call_or_msg.answer(
        f"⬇️ <b>Downloading :</b> <code>{filename[:55]}</code>\n\n[□□□□□□□□□□] 0.00%",
        reply_markup=progress_keyboard(job_id),
    )
    tracker = ProgressTracker(prog_msg, job_id, filename, total_bytes)
    tracker.start()
    return tracker


async def _prepare_from_state(
    state: FSMContext,
    bot,
    tracker: ProgressTracker,
    job,
) -> tuple[Path, Path, object]:
    data = await state.get_data()
    file_id = data.get("src_file_id")
    file_name = data.get("src_file_name", "input.mp4")
    file_size = data.get("src_file_size", 0)
    if not file_id:
        raise ValueError("No source file in state — resend the video.")

    tmp = Path(tempfile.mkdtemp(prefix="vc_"))
    await state.update_data(tmp=str(tmp))

    src = await download_by_file_id(
        bot=bot,
        file_id=file_id,
        dest_dir=tmp,
        file_name=file_name,
        tracker=tracker,
        cancel_event=job.cancel_event,
        expected_size=file_size,
    )
    info = await ffprobe(src)
    return tmp, src, info


async def _finish_error(tracker: ProgressTracker, err: Exception) -> None:
    await tracker.stop()
    try:
        await tracker.message.edit_text(f"❌ <b>Failed:</b> {err.__class__.__name__}: {str(err)[:200]}")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Progress callbacks
# ---------------------------------------------------------------------------

@router.callback_query(F.data.startswith("prog:show:"))
async def cb_prog_show(call: CallbackQuery):
    job_id = call.data.split(":")[2]
    job = job_manager.get(job_id)
    if not job or not getattr(job, "tracker", None):
        await call.answer("No active progress for this job.", show_alert=True)
        return
    tracker: ProgressTracker = job.tracker
    await tracker.force_edit()
    await call.answer(tracker.render_alert(), show_alert=True)


@router.callback_query(F.data.startswith("prog:cancel:"))
async def cb_prog_cancel(call: CallbackQuery):
    job_id = call.data.split(":")[2]
    ok = job_manager.cancel(job_id)
    await call.answer("❌ Cancelling..." if ok else "Job already finished.", show_alert=False)


# ---------------------------------------------------------------------------
# 18. Media Information
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:info")
async def cb_info(call: CallbackQuery, state: FSMContext, bot):
    await call.answer()
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, call.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            call.message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        await tracker.stop()
        try:
            await tracker.message.delete()
        except Exception:
            pass

        fps_line = f"🎬 FPS: {info.fps:.2f}" if info.fps else "🎬 FPS: —"
        text = (
            "📊 <b>Media Information</b>\n\n"
            f"📁 File: <code>{src.name}</code>\n"
            f"💾 Size: {human_size(info.size)}\n"
            f"⏱ Duration: {human_duration(info.duration)}\n"
            f"📦 Format: {info.format_name}\n"
            f"🎞 Video: {info.video_codec or '—'} {info.width}x{info.height}\n"
            f"🎵 Audio: {info.audio_codec or '—'}\n"
            f"{fps_line}"
        )
        await call.message.answer(text)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("info failed")
        if tracker:
            await _finish_error(tracker, e)
        else:
            await call.message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Simple operations
# ---------------------------------------------------------------------------

SIMPLE_OPS = {
    "vid:remove_audio_subs": ("remove_audio_subs", "Remove Audio & Subtitles"),
    "vid:mute":              ("mute", "Mute Audio"),
    "vid:gif":               ("to_gif", "Video to GIF"),
    "vid:screenshot":        ("screenshot", "Screenshot Generator"),
    "vid:sample":            ("sample", "Video Sample"),
    "vid:optimize":          ("optimizer", "Video Optimizer"),
}

EXT_MAP = {
    "vid:remove_audio_subs": ".mp4",
    "vid:mute":              ".mp4",
    "vid:gif":               ".gif",
    "vid:screenshot":        ".jpg",
    "vid:sample":            ".mp4",
    "vid:optimize":          ".mp4",
}


@router.callback_query(F.data.in_(SIMPLE_OPS.keys()))
async def cb_simple(call: CallbackQuery, state: FSMContext, bot):
    await call.answer()
    func_name, label = SIMPLE_OPS[call.data]
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, call.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            call.message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)

        out = tmp / f"{src.stem}_{func_name}{EXT_MAP[call.data]}"
        tracker.set_phase("Processing", subtitle=label)
        await tracker.force_edit()

        func = getattr(vp, func_name)
        await func(src, out, info, progress=None, tracker=tracker, cancel_event=job.cancel_event)

        await upload_result(call.message, call.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("video op failed: %s", label)
        if tracker:
            await _finish_error(tracker, e)
        else:
            await call.message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Extract audio / Video to audio
# ---------------------------------------------------------------------------

@router.callback_query(F.data.in_({"vid:extract_audio", "vid:to_audio"}))
async def cb_extract_audio(call: CallbackQuery):
    await call.message.edit_text("🎵 Choose audio format:", reply_markup=format_menu("audio"))
    await call.answer()


@router.callback_query(F.data.startswith("fmt:audio:"))
async def cb_audio_format(call: CallbackQuery, state: FSMContext, bot):
    await call.answer()
    codec = call.data.split(":")[2]
    label = f"Extract Audio ({codec.upper()})"
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, call.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            call.message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)

        out = tmp / f"{src.stem}.{codec}"
        tracker.set_phase("Processing", subtitle=label)
        await tracker.force_edit()

        await vp.extract_audio(src, out, info, tracker=tracker, cancel_event=job.cancel_event, codec=codec)
        await upload_result(call.message, call.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("extract failed")
        if tracker:
            await _finish_error(tracker, e)
        else:
            await call.message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Video converter
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:convert")
async def cb_convert(call: CallbackQuery):
    await call.message.edit_text("🎞 Choose container format:", reply_markup=format_menu("video"))
    await call.answer()


@router.callback_query(F.data.startswith("fmt:video:"))
async def cb_video_format(call: CallbackQuery, state: FSMContext, bot):
    await call.answer()
    ext = call.data.split(":")[2]
    label = f"Convert → {ext.upper()}"
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, call.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            call.message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)

        out = tmp / f"{src.stem}.{ext}"
        tracker.set_phase("Processing", subtitle=label)
        await tracker.force_edit()

        await vp.convert(src, out, info, tracker=tracker, cancel_event=job.cancel_event)
        await upload_result(call.message, call.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("convert failed")
        if tracker:
            await _finish_error(tracker, e)
        else:
            await call.message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Caption editor
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:caption")
async def cb_caption(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("💬 Send the caption text you want attached:")
    await state.set_state("video_awaiting_caption")
    await call.answer()


@router.message(StateFilter("video_awaiting_caption"))
async def on_caption_text(message: Message, state: FSMContext, bot):
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        await upload_result(message, message.from_user.id, src, caption_override=message.text or "", tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Renamer
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:rename")
async def cb_rename(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("✏️ Send the new filename (with extension, e.g. <code>myvideo.mp4</code>):")
    await state.set_state("video_awaiting_newname")
    await call.answer()


@router.message(StateFilter("video_awaiting_newname"))
async def on_newname(message: Message, state: FSMContext, bot):
    new_name = (message.text or "").strip()
    if not new_name or "/" in new_name or "\\" in new_name:
        await message.answer("❌ Invalid filename.")
        return
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        out = tmp / new_name
        await vp.renamer(src, out, info, tracker=tracker, cancel_event=job.cancel_event)
        await upload_result(message, message.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Trimmer
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:trim")
async def cb_trim(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text(
        "✂️ Send trim range as <code>START-END</code> in seconds.\nExample: <code>10-45</code>"
    )
    await state.set_state("video_awaiting_trim")
    await call.answer()


@router.message(StateFilter("video_awaiting_trim"))
async def on_trim(message: Message, state: FSMContext, bot):
    text = (message.text or "").strip()
    try:
        a, b = text.split("-")
        start, end = float(a), float(b)
        assert end > start
    except Exception:
        await message.answer("❌ Format: <code>START-END</code> (e.g. <code>10-45</code>).")
        return

    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        out = tmp / f"{src.stem}_trim{src.suffix}"
        tracker.set_phase("Processing", subtitle="Video Trimmer")
        await tracker.force_edit()
        await vp.trimmer(src, out, info, tracker=tracker, cancel_event=job.cancel_event, start=start, end=end)
        await upload_result(message, message.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("trim failed")
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Splitter
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:split")
async def cb_split(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🔪 How many parts? (2–10)")
    await state.set_state("video_awaiting_parts")
    await call.answer()


@router.message(StateFilter("video_awaiting_parts"))
async def on_parts(message: Message, state: FSMContext, bot):
    try:
        n = int((message.text or "").strip())
        assert 2 <= n <= 10
    except Exception:
        await message.answer("❌ Send a number between 2 and 10.")
        return

    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        parts_dir = tmp / "parts"
        parts_dir.mkdir()
        tracker.set_phase("Processing", subtitle=f"Video Splitter ({n} parts)")
        await tracker.force_edit()
        outs = await vp.splitter(src, parts_dir, info, tracker=tracker, cancel_event=job.cancel_event, parts=n)
        await tracker.stop()
        try:
            await tracker.message.delete()
        except Exception:
            pass
        for o in outs:
            await upload_result(message, message.from_user.id, o)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("split failed")
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Manual screenshot
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:manual_ss")
async def cb_manual_ss(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("📸 Send the timestamp in seconds (e.g. <code>12.5</code>):")
    await state.set_state("video_awaiting_ss_time")
    await call.answer()


@router.message(StateFilter("video_awaiting_ss_time"))
async def on_ss_time(message: Message, state: FSMContext, bot):
    try:
        ts = float((message.text or "").strip())
    except ValueError:
        await message.answer("❌ Send a number (seconds).")
        return

    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        out = tmp / f"{src.stem}_{int(ts)}s.jpg"
        await vp.manual_screenshot(src, out, info, tracker=tracker, cancel_event=job.cancel_event, ts=ts)
        await upload_result(message, message.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Video + Audio Merger
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:v_audio")
async def cb_v_audio(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🎵 Send the audio file now:")
    await state.set_state("video_awaiting_audio")
    await call.answer()


@router.message(StateFilter("video_awaiting_audio"), F.audio | F.document)
async def on_audio_for_merge(message: Message, state: FSMContext, bot):
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        audio = await download_tg_file(bot, message, tmp, name_hint="audio_in")
        out = tmp / f"{src.stem}_merged{src.suffix}"
        await vp.video_audio_merge(src, audio, out, tracker=tracker, cancel_event=job.cancel_event)
        await upload_result(message, message.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Video + Subtitle Merger
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:v_sub")
async def cb_v_sub(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("📝 Send the subtitle file (.srt / .vtt / .ass / .sbv):")
    await state.set_state("video_awaiting_sub")
    await call.answer()


@router.message(StateFilter("video_awaiting_sub"), F.document)
async def on_sub_for_merge(message: Message, state: FSMContext, bot):
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        sub = await download_tg_file(bot, message, tmp, name_hint="subs.srt")
        out = tmp / f"{src.stem}_subbed{src.suffix}"
        await vp.video_subtitle_merge(src, sub, out, tracker=tracker, cancel_event=job.cancel_event)
        await upload_result(message, message.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Archive Creator
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:archive")
async def cb_archive(call: CallbackQuery):
    await call.message.edit_text("📦 Choose archive format:", reply_markup=format_menu("archive"))
    await call.answer()


@router.callback_query(F.data.startswith("fmt:archive:"))
async def cb_archive_format(call: CallbackQuery, state: FSMContext, bot):
    await call.answer()
    kind = call.data.split(":")[2]
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, call.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            call.message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)
        tracker.set_phase("Processing", subtitle=f"Creating {kind.upper()} archive")
        await tracker.force_edit()

        if kind == "zip":
            out = tmp / f"{src.stem}.zip"
            await vp.archive([src], out, tracker=tracker, cancel_event=job.cancel_event)
        elif kind == "7z":
            out = tmp / f"{src.stem}.7z"
            res = subprocess.run(["7z", "a", str(out), str(src)], capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-200:] or "7z failed")
        elif kind in ("tar.gz", "targz"):
            import tarfile
            out = tmp / f"{src.stem}.tar.gz"
            with tarfile.open(out, "w:gz") as tf:
                tf.add(src, arcname=src.name)
        else:
            raise ValueError(f"unsupported archive kind: {kind}")

        await upload_result(call.message, call.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("archive failed")
        if tracker:
            await _finish_error(tracker, e)
        else:
            await call.message.answer(f"❌ Archive failed: {e.__class__.__name__}: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()


# ---------------------------------------------------------------------------
# Video Merger (2 videos)
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:merge")
async def cb_merge(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("📎 Send the second video to append to the first:")
    await state.set_state("video_awaiting_second")
    await call.answer()


@router.message(StateFilter("video_awaiting_second"), F.video | F.document)
async def on_second_video(message: Message, state: FSMContext, bot):
    job_id = uuid.uuid4().hex[:10]
    job = job_manager.create(job_id, message.from_user.id)
    tmp = None
    tracker = None
    try:
        data = await state.get_data()
        tracker = await _make_tracker(
            message, job_id,
            data.get("src_file_name", "video.mp4"),
            data.get("src_file_size", 0),
        )
        job.tracker = tracker
        tmp, src, info = await _prepare_from_state(state, bot, tracker, job)

        second_obj = message.video or message.document
        second_name = getattr(second_obj, "file_name", None) or "second.mp4"
        tracker.set_phase("Downloading (video 2)", total_bytes=getattr(second_obj, "file_size", 0) or 0)
        await tracker.force_edit()

        second = await download_by_file_id(
            bot, second_obj.file_id, tmp, second_name,
            tracker=tracker, cancel_event=job.cancel_event,
            expected_size=getattr(second_obj, "file_size", 0) or 0,
        )

        out = tmp / f"{src.stem}_merged{src.suffix}"
        tracker.set_phase("Processing", subtitle="Merging videos")
        await tracker.force_edit()
        await vp.merger([src, second], out, tracker=tracker, cancel_event=job.cancel_event)
        await upload_result(message, message.from_user.id, out, tracker=tracker)
    except JobCancelled:
        if tracker:
            await _finish_error(tracker, Exception("Cancelled by user"))
    except Exception as e:
        log.exception("video merge failed")
        if tracker:
            await _finish_error(tracker, e)
        else:
            await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        job_manager.remove(job_id)
        await state.clear()
