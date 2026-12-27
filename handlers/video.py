import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from keyboards.video import video_tools_menu, format_menu
from services import video_processor as vp
from services.downloader import download_tg_file
from services.media_info import ffprobe, human_size, human_duration
from services.uploader import upload_result
from utils.progress import Progress

log = logging.getLogger(__name__)
router = Router(name="video")


# ---------------------------------------------------------------------------
# Entry point: user sends a video (as video OR as document with video mime)
# ---------------------------------------------------------------------------

@router.message(F.video | (F.document & F.document.mime_type.startswith("video/")))
async def on_video(message: Message, state: FSMContext) -> None:
    await state.clear()
    obj = message.video or message.document
    await state.update_data(
        kind="video",
        src_file_id=obj.file_id,
        src_file_name=getattr(obj, "file_name", None) or f"{obj.file_id[:8]}.mp4",
    )
    await message.answer(
        "🎬 <b>Video received</b>\nChoose a tool:",
        reply_markup=video_tools_menu(),
    )


# ---------------------------------------------------------------------------
# Helper: download the stored source file and probe it
# ---------------------------------------------------------------------------

async def _prepare_from_state(state: FSMContext, bot) -> tuple[Path, Path, object]:
    data = await state.get_data()
    file_id = data.get("src_file_id")
    file_name = data.get("src_file_name", "input.mp4")
    if not file_id:
        raise ValueError("No source file in state — resend the video.")

    tmp = Path(tempfile.mkdtemp(prefix="vc_"))
    await state.update_data(tmp=str(tmp))

    dest = tmp / Path(file_name).name
    await bot.download(file_id, destination=dest)
    info = await ffprobe(dest)
    return tmp, dest, info


# ---------------------------------------------------------------------------
# 18. Media Information
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:info")
async def cb_info(call: CallbackQuery, state: FSMContext, bot):
    await call.answer()
    await call.message.edit_text("🔍 Analyzing…")
    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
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
        await call.message.edit_text(text)
    except Exception as e:
        log.exception("info failed")
        await call.message.edit_text(f"❌ Analysis failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# Simple one-shot operations (no extra user input needed)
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
    await call.message.edit_text(f"⬇️ Downloading… ({label})")

    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        out = tmp / f"{src.stem}_{func_name}{EXT_MAP[call.data]}"
        prog_msg = await call.message.answer(f"⏳ <b>{label}</b>")
        prog = Progress(prog_msg, label)

        func = getattr(vp, func_name)
        await func(src, out, info, progress=prog.update)
        await prog.done(f"✅ <b>{label}</b> finished")
        await upload_result(call.message, call.from_user.id, out)
    except Exception as e:
        log.exception("video op failed: %s", label)
        try:
            await call.message.answer(f"❌ Failed: {e.__class__.__name__}: {str(e)[:200]}")
        except Exception:
            pass
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 2. / 14. Extract audio (format picker)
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
    await call.message.edit_text(f"⬇️ Processing… ({label})")

    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        out = tmp / f"{src.stem}.{codec}"
        prog_msg = await call.message.answer(f"⏳ <b>{label}</b>")
        prog = Progress(prog_msg, label)
        await vp.extract_audio(src, out, info, progress=prog.update, codec=codec)
        await prog.done(f"✅ <b>{label}</b> finished")
        await upload_result(call.message, call.from_user.id, out)
    except Exception as e:
        log.exception("extract failed")
        await call.message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 16. Video converter (format picker)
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
    await call.message.edit_text(f"⬇️ Processing… ({label})")

    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        out = tmp / f"{src.stem}.{ext}"
        prog_msg = await call.message.answer(f"⏳ <b>{label}</b>")
        prog = Progress(prog_msg, label)
        await vp.convert(src, out, info, progress=prog.update)
        await prog.done(f"✅ <b>{label}</b> finished")
        await upload_result(call.message, call.from_user.id, out)
    except Exception as e:
        log.exception("convert failed")
        await call.message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 3. Caption & buttons editor
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:caption")
async def cb_caption(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("💬 Send the caption text you want attached:")
    await state.set_state("video_awaiting_caption")
    await call.answer()


@router.message(StateFilter("video_awaiting_caption"))
async def on_caption_text(message: Message, state: FSMContext, bot):
    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        await upload_result(message, message.from_user.id, src, caption_override=message.text or "")
    except Exception as e:
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 17. Renamer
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
    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        out = tmp / new_name
        await vp.renamer(src, out, info)
        await upload_result(message, message.from_user.id, out)
    except Exception as e:
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 4. Video Trimmer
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

    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        out = tmp / f"{src.stem}_trim{src.suffix}"
        prog_msg = await message.answer("⏳ Trimming…")
        prog = Progress(prog_msg, "Video Trimmer")
        await vp.trimmer(src, out, info, progress=prog.update, start=start, end=end)
        await prog.done("✅ Trim finished")
        await upload_result(message, message.from_user.id, out)
    except Exception as e:
        log.exception("trim failed")
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 10. Video Splitter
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

    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        parts_dir = tmp / "parts"
        parts_dir.mkdir()
        prog_msg = await message.answer("⏳ Splitting…")
        prog = Progress(prog_msg, "Video Splitter")
        outs = await vp.splitter(src, parts_dir, info, progress=prog.update, parts=n)
        await prog.done(f"✅ Split into {len(outs)} parts")
        for o in outs:
            await upload_result(message, message.from_user.id, o)
    except Exception as e:
        log.exception("split failed")
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 12. Manual Screenshot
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

    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        out = tmp / f"{src.stem}_{int(ts)}s.jpg"
        await vp.manual_screenshot(src, out, info, ts=ts)
        await upload_result(message, message.from_user.id, out)
    except Exception as e:
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 7. Video + Audio Merger
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:v_audio")
async def cb_v_audio(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("🎵 Send the audio file now:")
    await state.set_state("video_awaiting_audio")
    await call.answer()


@router.message(StateFilter("video_awaiting_audio"), F.audio | F.document)
async def on_audio_for_merge(message: Message, state: FSMContext, bot):
    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        audio = await download_tg_file(bot, message, tmp, name_hint="audio_in")
        out = tmp / f"{src.stem}_merged{src.suffix}"
        prog_msg = await message.answer("⏳ Merging…")
        prog = Progress(prog_msg, "Video + Audio Merge")
        await vp.video_audio_merge(src, audio, out, progress=prog.update)
        await prog.done("✅ Merge finished")
        await upload_result(message, message.from_user.id, out)
    except Exception as e:
        log.exception("v+a merge failed")
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 8. Video + Subtitle Merger
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:v_sub")
async def cb_v_sub(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("📝 Send the subtitle file (.srt / .vtt / .ass / .sbv):")
    await state.set_state("video_awaiting_sub")
    await call.answer()


@router.message(StateFilter("video_awaiting_sub"), F.document)
async def on_sub_for_merge(message: Message, state: FSMContext, bot):
    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        sub = await download_tg_file(bot, message, tmp, name_hint="subs.srt")
        out = tmp / f"{src.stem}_subbed{src.suffix}"
        prog_msg = await message.answer("⏳ Merging subtitles…")
        prog = Progress(prog_msg, "Subtitle Merge")
        await vp.video_subtitle_merge(src, sub, out, progress=prog.update)
        await prog.done("✅ Subtitles merged")
        await upload_result(message, message.from_user.id, out)
    except Exception as e:
        log.exception("sub merge failed")
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 19. Archive Creator — ZIP / 7Z / TAR.GZ (RAR removed: needs proprietary binary)
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:archive")
async def cb_archive(call: CallbackQuery):
    await call.message.edit_text("📦 Choose archive format:", reply_markup=format_menu("archive"))
    await call.answer()


@router.callback_query(F.data.startswith("fmt:archive:"))
async def cb_archive_format(call: CallbackQuery, state: FSMContext, bot):
    await call.answer()
    kind = call.data.split(":")[2]
    await call.message.edit_text(f"⬇️ Creating {kind.upper()} archive…")

    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)

        if kind == "zip":
            out = tmp / f"{src.stem}.zip"
            await vp.archive([src], out)
        elif kind == "7z":
            out = tmp / f"{src.stem}.7z"
            res = subprocess.run(["7z", "a", str(out), str(src)],
                                 capture_output=True, text=True)
            if res.returncode != 0:
                raise RuntimeError(res.stderr[-200:] or "7z failed")
        elif kind in ("tar.gz", "targz"):
            import tarfile
            out = tmp / f"{src.stem}.tar.gz"
            with tarfile.open(out, "w:gz") as tf:
                tf.add(src, arcname=src.name)
        else:
            raise ValueError(f"unsupported archive kind: {kind}")

        await upload_result(call.message, call.from_user.id, out)
    except Exception as e:
        log.exception("archive failed")
        await call.message.answer(f"❌ Archive failed: {e.__class__.__name__}: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()


# ---------------------------------------------------------------------------
# 5. Video Merger (append current video + next video — bulk version in Part 6)
# ---------------------------------------------------------------------------

@router.callback_query(F.data == "vid:merge")
async def cb_merge(call: CallbackQuery, state: FSMContext):
    await call.message.edit_text("📎 Send the second video to append to the first:")
    await state.set_state("video_awaiting_second")
    await call.answer()


@router.message(StateFilter("video_awaiting_second"), F.video | F.document)
async def on_second_video(message: Message, state: FSMContext, bot):
    tmp = None
    try:
        tmp, src, info = await _prepare_from_state(state, bot)
        second_obj = message.video or message.document
        second_name = getattr(second_obj, "file_name", None) or "second.mp4"
        second = tmp / Path(second_name).name
        await bot.download(second_obj.file_id, destination=second)

        out = tmp / f"{src.stem}_merged{src.suffix}"
        prog_msg = await message.answer("⏳ Merging videos…")
        prog = Progress(prog_msg, "Video Merger")
        await vp.merger([src, second], out, progress=prog.update)
        await prog.done("✅ Merge finished")
        await upload_result(message, message.from_user.id, out)
    except Exception as e:
        log.exception("video merge failed")
        await message.answer(f"❌ Failed: {str(e)[:200]}")
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        await state.clear()
