from datetime import datetime, timezone

from database.mongodb import db


async def upsert_user(tg_user) -> dict:
    now = datetime.now(timezone.utc)
    doc = {
        "$setOnInsert": {"user_id": tg_user.id, "created_at": now},
        "$set": {
            "username": tg_user.username,
            "first_name": tg_user.first_name or "",
            "last_name": tg_user.last_name or "",
            "language_code": tg_user.language_code or "en",
            "last_seen": now,
        },
    }
    await db().users.update_one({"user_id": tg_user.id}, doc, upsert=True)
    return await db().users.find_one({"user_id": tg_user.id})


async def get_user(user_id: int) -> dict | None:
    return await db().users.find_one({"user_id": user_id})


async def count_users() -> int:
    return await db().users.count_documents({})
