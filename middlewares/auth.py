from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update

from config import settings
from database.mongodb import db
from database.users import upsert_user


class AuthMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is None:
            return await handler(event, data)

        if await db().banned_users.find_one({"user_id": tg_user.id}):
            data["banned"] = True
            return await handler(event, data)

        data["user_doc"] = await upsert_user(tg_user)
        data["is_admin"] = tg_user.id in settings.admin_list()
        return await handler(event, data)
