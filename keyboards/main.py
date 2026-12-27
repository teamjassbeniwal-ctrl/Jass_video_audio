from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def main_menu(is_admin: bool = False) -> InlineKeyboardMarkup:
    kb = [
        [InlineKeyboardButton(text="🎬 Video Tools", callback_data="menu:video"),
         InlineKeyboardButton(text="🎵 Audio Tools", callback_data="menu:audio")],
        [InlineKeyboardButton(text="📄 Document Tools", callback_data="menu:doc"),
         InlineKeyboardButton(text="📦 Bulk Processing", callback_data="menu:bulk")],
        [InlineKeyboardButton(text="🔗 URL Tools", callback_data="menu:url"),
         InlineKeyboardButton(text="🖼 Thumbnail", callback_data="menu:thumb")],
        [InlineKeyboardButton(text="⚙️ Settings", callback_data="menu:settings"),
         InlineKeyboardButton(text="💎 Premium", callback_data="menu:premium")],
        [InlineKeyboardButton(text="ℹ️ Help", callback_data="menu:help"),
         InlineKeyboardButton(text="📊 My Plan", callback_data="menu:myplan")],
    ]
    if is_admin:
        kb.append([InlineKeyboardButton(text="🛠 Admin Panel", callback_data="menu:admin")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def back_button(target: str = "menu:root") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Back", callback_data=target)]
    ])


def cancel_button() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Cancel", callback_data="cancel")]
    ])
