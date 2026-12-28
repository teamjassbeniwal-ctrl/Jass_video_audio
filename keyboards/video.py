from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def video_tools_menu() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🖼 Thumb/Cover Extractor", callback_data="vid:thumb_ext")],
        [InlineKeyboardButton(text="✏️ Caption And Buttons Editor", callback_data="vid:caption")],
        [InlineKeyboardButton(text="🎥 Metadata Editor", callback_data="vid:metadata"),
         InlineKeyboardButton(text="🎥 Stream Mapper", callback_data="vid:stream_map")],
        [InlineKeyboardButton(text="🎵 Stream Remover", callback_data="vid:stream_rm"),
         InlineKeyboardButton(text="🎵 Stream Extractor", callback_data="vid:stream_ex")],
        [InlineKeyboardButton(text="✂️ Video Trimmer", callback_data="vid:trim"),
         InlineKeyboardButton(text="➕ Video Merger", callback_data="vid:merge")],
        [InlineKeyboardButton(text="🔇 Remove Audio", callback_data="vid:remove_audio_subs"),
         InlineKeyboardButton(text="Merge 🎥 And 🎵", callback_data="vid:v_audio")],
        [InlineKeyboardButton(text="🎵 Audio Converter", callback_data="vid:extract_audio"),
         InlineKeyboardButton(text="🎥 Videos Splitter", callback_data="vid:split")],
        [InlineKeyboardButton(text="🖼 Screenshots", callback_data="vid:screenshot"),
         InlineKeyboardButton(text="🖼 Manual Shots", callback_data="vid:manual_ss")],
        [InlineKeyboardButton(text="🎥 Generate Sample", callback_data="vid:sample"),
         InlineKeyboardButton(text="🎵 Video To Audio", callback_data="vid:to_audio")],
        [InlineKeyboardButton(text="🎥 Video Optimizer", callback_data="vid:optimize"),
         InlineKeyboardButton(text="🎥 Subtitle Merger", callback_data="vid:v_sub")],
        [InlineKeyboardButton(text="🎥 Video Converter", callback_data="vid:convert"),
         InlineKeyboardButton(text="✏️ Video Renamer", callback_data="vid:rename")],
        [InlineKeyboardButton(text="Media Information", callback_data="vid:info"),
         InlineKeyboardButton(text="📁 Create Archive", callback_data="vid:archive")],
        [InlineKeyboardButton(text="Cancel ❌", callback_data="vid:cancel")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def thumb_extractor_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Video Cover (Pick Thumbnail in Video)", callback_data="vid:cover_pick")],
        [InlineKeyboardButton(text="Thumbnail (Extract Original Thumbnail)", callback_data="vid:thumb_orig")],
        [InlineKeyboardButton(text="⬅️ Back", callback_data="vid:back_tools")],
    ])


def caption_editor_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Forward Tag Remover", callback_data="cap:fwd_remove")],
        [InlineKeyboardButton(text="Add Caption", callback_data="cap:add"),
         InlineKeyboardButton(text="Remove Caption", callback_data="cap:remove")],
        [InlineKeyboardButton(text="Add New Caption (Replace)", callback_data="cap:replace")],
        [InlineKeyboardButton(text="Remove Buttons", callback_data="cap:btn_remove"),
         InlineKeyboardButton(text="Add Button", callback_data="cap:btn_add")],
        [InlineKeyboardButton(text="⬅️ Back", callback_data="vid:back_tools")],
    ])


def format_menu(kind: str) -> InlineKeyboardMarkup:
    if kind == "audio":
        fmts = ["mp3", "wav", "aac", "ac3", "flac", "wma", "m4a", "opus", "ogg"]
    elif kind == "video":
        fmts = ["mp4", "mkv", "ts", "avi", "m4v"]
    elif kind == "archive":
        fmts = ["zip", "7z", "tar.gz"]
    else:
        fmts = ["mp4"]

    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(fmts), 2):
        pair = fmts[i:i + 2]
        rows.append([
            InlineKeyboardButton(text=f.upper(), callback_data=f"fmt:{kind}:{f}")
            for f in pair
        ])
    rows.append([InlineKeyboardButton(text="❌ Cancel", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def stream_buttons(streams: list[dict], prefix: str) -> InlineKeyboardMarkup:
    rows = []
    for s in streams:
        label = f"{s['index']} - {s['type']} - {s.get('lang', 'None')} - {s.get('codec', '')}"
        rows.append([InlineKeyboardButton(text=label, callback_data=f"{prefix}:{s['index']}")])
    rows.append([
        InlineKeyboardButton(text="🎧 All Audio Tracks", callback_data=f"{prefix}:audio"),
        InlineKeyboardButton(text="📝 All Subtitles", callback_data=f"{prefix}:subs"),
    ])
    rows.append([
        InlineKeyboardButton(text="⚙️ Custom Streams", callback_data=f"{prefix}:custom"),
        InlineKeyboardButton(text="🎬 All Streams", callback_data=f"{prefix}:all"),
    ])
    rows.append([
        InlineKeyboardButton(text="❌ Cancel Process", callback_data="cancel"),
        InlineKeyboardButton(text="📤 Upload Video", callback_data="vid:stream_upload"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)
