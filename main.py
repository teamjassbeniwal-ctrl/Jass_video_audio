import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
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


async def health_server():
    """Minimal HTTP server for Koyeb health checks."""
    async def health(request):
        return web.Response(text="ok")

    app = web.Application()
    app.router.add_get("/health", health)
    app.router.add_get("/", health)  # fallback

    port = int(os.getenv("PORT", 8000))
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log.info("Health server listening on 0.0.0.0:%s", port)
    # Keep running forever
    await asyncio.Event().wait()


async def run_polling():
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


async def main():
    await mongodb.connect()
    try:
        # Start health server and polling concurrently
        await asyncio.gather(
            health_server(),
            run_polling(),
        )
    finally:
        await mongodb.close()


if __name__ == "__main__":
    asyncio.run(main())
