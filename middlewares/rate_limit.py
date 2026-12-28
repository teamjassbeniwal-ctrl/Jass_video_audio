import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

# Per-user: minimum seconds between any two actions from the same user
USER_COOLDOWN = 1.2

class RateLimitMiddleware(BaseMiddleware):
    def __init__(self):
        self._last: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if not user:
            return await handler(event, data)

        now = time.monotonic()
        last = self._last.get(user.id, 0.0)
        if now - last < USER_COOLDOWN:
            return  # silently drop — do NOT reply, that would spam Telegram too
        self._last[user.id] = now
        return await handler(event, data)
