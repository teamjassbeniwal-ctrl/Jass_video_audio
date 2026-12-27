from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from database.settings import set_setting, get_settings
from keyboards.main import back_button

router = Router(name="thumbnail")

PENDING_KEY = "awaiting_thumbnail"


@router.message(F.photo | (F.document & F.document.mime_type.startswith("image/")))
async def on_image(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    if not data.get("awaiting_thumbnail"):
        # Only intercept images when user is in thumbnail flow
        return

    if message.photo:
        file_id = message.photo[-1].file_id
    else:
        file_id = message.document.file_id

    await set_setting(message.from_user.id, "thumbnail_file_id", file_id)
    await state.update_data(awaiting_thumbnail=False)
    await message.answer(
        "✅ Custom thumbnail saved.\n"
        "It will be used on supported video conversions.\n"
        "Change it from /settings → Thumbnail.",
    )


def build_thumbnail_router():
    return router
