from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message

from keyboards.main import main_menu

router = Router(name="start")

WELCOME = """👋 Hello {first_name}!

I am an Advanced Media Converter Bot for video, audio, subtitles and file processing.

Send me any file, video, audio or supported link to see available tools.

⚡ Features:
• Video, Audio & Subtitle Processing
• Video and Audio Converters
• Video Trimmer, Merger & Compressor
• Archive Creator & Extractor
• File Renamer & Metadata Editor
• Direct Link & Google Drive Support
• Bulk File Processing
• Custom Thumbnail Support
• Premium Membership
• Multiple Upload Modes"""


@router.message(CommandStart())
async def cmd_start(message: Message, is_admin: bool = False) -> None:
    name = message.from_user.first_name if message.from_user else "there"
    await message.answer(
        WELCOME.format(first_name=name),
        reply_markup=main_menu(is_admin),
    )
