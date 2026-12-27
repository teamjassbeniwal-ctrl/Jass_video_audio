from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def video_tools_menu() -> InlineKeyboardMarkup:
    tools = [
        ("1. Remove Audio & Subs", "vid:remove_audio_subs"),
        ("2. Extract Audio & Subs", "vid:extract_audio"),
        ("3. Caption & Buttons", "vid:caption"),
        ("4. Video Trimmer", "vid:trim"),
        ("5. Video Merger", "vid:merge"),
        ("6. Mute Audio", "vid:mute"),
        ("7. Video + Audio", "vid:v_audio"),
        ("8. Video + Subtitle", "vid:v_sub"),
        ("9. Video to GIF", "vid:gif"),
        ("10. Video Splitter", "vid:split"),
        ("11. Screenshot", "vid:screenshot"),
        ("12. Manual Screenshot", "vid:manual_ss"),
        ("13. Video Sample", "vid:sample"),
        ("14. Video → Audio", "vid:to_audio"),
        ("15. Video Optimizer", "vid:optimize"),
        ("16. Video Converter", "vid:convert"),
        ("17. Video Renamer", "vid:rename"),
        ("18. Media Information", "vid:info"),
        ("19. Archive Creator", "vid:archive"),
    ]

    rows: list[list[InlineKeyboardButton]] = []
    for i in range(0, len(tools), 2):
        pair = tools[i:i + 2]
        rows.append([
            InlineKeyboardButton(text=label, callback_data=cb)
            for label, cb in pair
        ])

    rows.append([InlineKeyboardButton(text="⬅️ Main Menu", callback_data="menu:root")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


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


def quality_menu() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="480p", callback_data="qual:480"),
         InlineKeyboardButton(text="720p", callback_data="qual:720")],
        [InlineKeyboardButton(text="1080p", callback_data="qual:1080"),
         InlineKeyboardButton(text="Original", callback_data="qual:orig")],
        [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)
