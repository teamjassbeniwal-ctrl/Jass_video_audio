from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

from database.settings import DEFAULTS


def settings_menu(current: dict) -> InlineKeyboardMarkup:
    def fmt_bool(v): return "✅ ON" if v else "❌ OFF"

    kb = [
        [InlineKeyboardButton(
            text=f"✏️ Rename Output: {fmt_bool(current['rename_output'])}",
            callback_data="set:toggle:rename_output")],
        [InlineKeyboardButton(
            text=f"📝 Custom Filename: {current['custom_filename'] or '—'}",
            callback_data="set:edit:custom_filename")],
        [InlineKeyboardButton(
            text=f"📤 Upload Mode: {current['upload_mode']}",
            callback_data="set:cycle:upload_mode")],
        [InlineKeyboardButton(
            text=f"🎚 Audio Quality: {current['audio_quality']}",
            callback_data="set:cycle:audio_quality")],
        [InlineKeyboardButton(
            text=f"🎞 Video Quality: {current['video_quality']}",
            callback_data="set:cycle:video_quality")],
        [InlineKeyboardButton(
            text=f"⏩ Audio Speed: {current['audio_speed']}%",
            callback_data="set:cycle:audio_speed")],
        [InlineKeyboardButton(
            text=f"🗜 Audio Compress: {fmt_bool(current['audio_compress'])}",
            callback_data="set:toggle:audio_compress")],
        [InlineKeyboardButton(
            text=f"🖼 Thumbnail: {'set' if current['thumbnail_file_id'] else '—'}",
            callback_data="set:thumb")],
        [InlineKeyboardButton(
            text=f"💬 Caption: {current['caption'][:20] or '—'}",
            callback_data="set:edit:caption")],
        [InlineKeyboardButton(
            text=f"📦 Default Format: {current['default_format']}",
            callback_data="set:cycle:default_format")],
        [InlineKeyboardButton(
            text=f"🌐 Language: {current['language']}",
            callback_data="set:cycle:language")],
        [InlineKeyboardButton(text="⬅️ Back", callback_data="menu:root")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


CYCLE_VALUES = {
    "upload_mode": ["document", "media"],
    "audio_quality": ["128k", "192k", "256k", "320k"],
    "video_quality": ["480p", "720p", "1080p", "original"],
    "audio_speed": [50, 75, 100, 125, 150, 200],
    "default_format": ["mp4", "mkv", "mp3", "wav"],
    "language": ["en", "hi", "ur"],
}
