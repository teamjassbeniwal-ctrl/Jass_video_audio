import logging
from motor.motor_asyncio import AsyncIOMotorClient

from config import settings

log = logging.getLogger(__name__)

_client: AsyncIOMotorClient | None = None
_db = None


async def connect() -> None:
    global _client, _db
    _client = AsyncIOMotorClient(
        settings.MONGODB_URL,
        serverSelectionTimeoutMS=5000,
        tz_aware=True,
    )
    _db = _client[settings.MONGODB_DB]
    await _client.admin.command("ping")
    await _ensure_indexes()
    log.info("MongoDB connected: %s", settings.MONGODB_DB)


async def close() -> None:
    global _client
    if _client:
        _client.close()
        _client = None


def db():
    if _db is None:
        raise RuntimeError("MongoDB not connected")
    return _db


async def _ensure_indexes() -> None:
    d = db()
    await d.users.create_index("user_id", unique=True)
    await d.users.create_index("username")
    await d.subscriptions.create_index("user_id", unique=True)
    await d.subscriptions.create_index("expires_at")
    await d.payments.create_index("txn_id", unique=True, sparse=True)
    await d.payments.create_index([("user_id", 1), ("created_at", -1)])
    await d.user_settings.create_index("user_id", unique=True)
    await d.upload_usage.create_index("user_id", unique=True)
    await d.processing_jobs.create_index([("status", 1), ("priority", -1)])
    await d.banned_users.create_index("user_id", unique=True)
    await d.admin_logs.create_index([("created_at", -1)])
    await d.file_history.create_index([("user_id", 1), ("created_at", -1)])
    await d.statistics.create_index("key", unique=True)
