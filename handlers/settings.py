from aiogram import Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message

from database.settings import get_settings, set_setting
from keyboards.settings import settings_menu
from keyboards.main import cancel_button

router = Router(name="settings_cmd")


class SettingEdit(StatesGroup):
    value = State()


@router.message(Command("settings"))
async def cmd_settings(message: Message) -> None:
    cur = await get_settings(message.from_user.id)
    await message.answer("⚙️ <b>Settings</b>", reply_markup=settings_menu(cur))


@router.message(StateFilter("awaiting_setting_value"))
async def on_setting_value(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    key = data.get("setting_key")
    if not key:
        await state.clear()
        return

    text = (message.text or "").strip()
    if key in ("custom_filename", "caption"):
        await set_setting(message.from_user.id, key, text)
        await message.answer(f"✅ <b>{key}</b> saved.")
    elif key == "audio_speed":
        try:
            v = int(text)
            if not 50 <= v <= 200:
                raise ValueError
            await set_setting(message.from_user.id, key, v)
            await message.answer("✅ Audio speed saved.")
        except ValueError:
            await message.answer("❌ Must be an integer 50–200.", reply_markup=cancel_button())
            return
    else:
        await set_setting(message.from_user.id, key, text)
        await message.answer(f"✅ <b>{key}</b> saved.")

    await state.clear()
    cur = await get_settings(message.from_user.id)
    await message.answer("⚙️ <b>Settings</b>", reply_markup=settings_menu(cur))


@router.message(Command("language"))
async def cmd_language(message: Message) -> None:
    cur = await get_settings(message.from_user.id)
    await message.answer(
        f"🌐 Current language: <b>{cur['language']}</b>\n"
        f"Change it from /settings → Language.",
    )


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❌ Cancelled current operation.")
