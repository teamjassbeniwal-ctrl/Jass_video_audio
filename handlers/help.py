from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from keyboards.main import back_button

router = Router(name="help")

HELP_TEXT = """<b>📖 Help — Media Converter Bot</b>

<b>Core commands</b>
/start — Welcome
/help — This message
/settings — Configure defaults
/language — Change language
/upgrade — See premium plans
/myplan — Current plan + usage
/bulk — Bulk file processing
/bulk_url — Bulk URL downloads
/about — About this bot
/cancel — Cancel current operation

<b>How to convert</b>
1. Send a video, audio, or document.
2. Choose the tool you want.
3. Wait for the progress message.
4. Download the output.

<b>Supported formats</b>
Video: MP4, MKV, TS, AVI, M4V, GIF
Audio: MP3, WAV, AAC, AC3, FLAC, WMA, M4A, OPUS, OGG
Documents: ZIP, RAR, 7Z, SRT, VTT, ASS, SBV, JSON

<b>Premium</b>
/upgrade — compare plans
/myplan — check your plan & expiry
"""


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(HELP_TEXT, reply_markup=back_button())


@router.message(Command("about"))
async def cmd_about(message: Message) -> None:
    from config import settings
    await message.answer(
        f"<b>{settings.BOT_NAME}</b>\n\n"
        f"Production Telegram media converter.\n"
        f"Support: {settings.SUPPORT_USERNAME}\n"
        f"Powered by Aiogram 3 + FFmpeg + MongoDB.",
        reply_markup=back_button(),
    )
