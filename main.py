import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import settings
from database import mongodb
from handlers import build_router
from middlewares.auth import AuthMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("main")


async def run_polling() -> None:
    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(AuthMiddleware())
    dp.include_router(build_router())

    try:
        await bot.delete_webhook(drop_pending_updates=True)
        log.info("Starting polling…")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


async def main() -> None:
    await mongodb.connect()
    try:
        await run_polling()
    finally:
        await mongodb.close()


if __name__ == "__main__":
    asyncio.run(main())
