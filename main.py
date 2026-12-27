import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiohttp import web

from config import settings
from database import mongodb
from handlers import build_router
from middlewares.auth import AuthMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("main")


async def health_server() -> None:
    async def health(_request):
        try:
            await mongodb.db().command("ping")
            mongo = "ok"
        except Exception as e:
            mongo = f"err:{e.__class__.__name__}"
        return web.json_response({"status": "ok", "mongo": mongo})

    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)

    port = int(os.getenv("PORT", settings.PORT))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("Health server listening on 0.0.0.0:%s", port)
    await asyncio.Event().wait()


def build_bot() -> Bot:
    """Use Local Bot API Server when TELEGRAM_API_ROOT is set, otherwise cloud."""
    if settings.TELEGRAM_API_ROOT:
        log.info("Using LOCAL Bot API: %s", settings.TELEGRAM_API_ROOT)
        server = TelegramAPIServer.from_base(settings.TELEGRAM_API_ROOT)
        return Bot(
            token=settings.BOT_TOKEN,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
            server=server,
        )
    log.info("Using CLOUD Telegram Bot API (20 MB download limit)")
    return Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


async def run_polling() -> None:
    bot = build_bot()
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
        await asyncio.gather(health_server(), run_polling())
    finally:
        await mongodb.close()


if __name__ == "__main__":
    asyncio.run(main())
