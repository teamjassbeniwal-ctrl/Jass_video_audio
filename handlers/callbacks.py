from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from config import settings
from database.settings import get_settings
from keyboards.main import main_menu, back_button
from keyboards.settings import settings_menu

router = Router(name="callbacks")

MENU_TEXT = {
    "video":    "🎬 <b>Video Tools</b>\nSend me a video and I'll show all 19 tools.",
    "audio":    "🎵 <b>Audio Tools</b>\nSend me an audio file and I'll show all 17 tools.",
    "doc":      "📄 <b>Document Tools</b>\nSend me a document, archive, subtitle or JSON file.",
    "bulk":     "📦 <b>Bulk Processing</b>\nUse /bulk to start, or /bulk_url for links.",
    "url":      "🔗 <b>URL Tools</b>\nPaste a direct URL, Google Drive link, or shortened link.",
    "thumb":    "🖼 <b>Custom Thumbnail</b>\nSend me an image (photo or document) to set it as your thumbnail.",
    "premium":  "💎 <b>Premium</b>\nUse /upgrade to see plans, /myplan to see your status.",
    "help":     "Use /help for full instructions.",
    "myplan":   "Use /myplan to see your plan and today's usage.",
    "admin":    "🛠 <b>Admin Panel</b>\nUse /cmds to list all admin commands.",
}


@router.callback_query(F.data == "menu:root")
async def cb_root(call: CallbackQuery, state: FSMContext, is_admin: bool = False):
    await state.clear()
    await call.message.edit_text("🏠 <b>Main Menu</b>", reply_markup=main_menu(is_admin))
    await call.answer()


@router.callback_query(F.data.startswith("menu:"))
async def cb_menu(call: CallbackQuery, state: FSMContext, is_admin: bool = False):
    key = call.data.split(":", 1)[1]
    text = MENU_TEXT.get(key, "Unknown menu")
    await call.message.edit_text(text, reply_markup=back_button())
    await call.answer()


@router.callback_query(F.data == "menu:settings")
async def cb_settings(call: CallbackQuery, state: FSMContext):
    cur = await get_settings(call.from_user.id)
    await call.message.edit_text("⚙️ <b>Settings</b>", reply_markup=settings_menu(cur))
    await call.answer()


# ---- settings callbacks ----

@router.callback_query(F.data.startswith("set:toggle:"))
async def cb_set_toggle(call: CallbackQuery):
    from database.settings import set_setting
    key = call.data.split(":")[2]
    cur = await get_settings(call.from_user.id)
    await set_setting(call.from_user.id, key, not cur[key])
    cur = await get_settings(call.from_user.id)
    await call.message.edit_reply_markup(reply_markup=settings_menu(cur))
    await call.answer("Updated")


@router.callback_query(F.data.startswith("set:cycle:"))
async def cb_set_cycle(call: CallbackQuery):
    from database.settings import set_setting
    from keyboards.settings import CYCLE_VALUES
    key = call.data.split(":")[2]
    values = CYCLE_VALUES.get(key, [])
    if not values:
        await call.answer("Not configurable", show_alert=True)
        return
    cur = await get_settings(call.from_user.id)
    try:
        idx = values.index(cur[key])
    except ValueError:
        idx = -1
    await set_setting(call.from_user.id, key, values[(idx + 1) % len(values)])
    cur = await get_settings(call.from_user.id)
    await call.message.edit_reply_markup(reply_markup=settings_menu(cur))
    await call.answer("Updated")


@router.callback_query(F.data.startswith("set:edit:"))
async def cb_set_edit(call: CallbackQuery, state: FSMContext):
    key = call.data.split(":")[2]
    await state.set_state("awaiting_setting_value")
    await state.update_data(setting_key=key)
    await call.message.edit_text(
        f"✏️ Send the new value for <b>{key}</b>.\nOr /cancel to abort.",
    )
    await call.answer()


@router.callback_query(F.data == "set:thumb")
async def cb_set_thumb(call: CallbackQuery):
    await call.message.edit_text(
        "🖼 Send an image (as photo or file) to set your custom thumbnail.\n"
        "The thumbnail will be applied to supported video conversions.",
        reply_markup=back_button("menu:settings"),
    )
    await call.answer()


@router.callback_query(F.data == "cancel")
async def cb_cancel(call: CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("❌ Cancelled.", reply_markup=back_button())
    await call.answer()
