from datetime import datetime, timezone

from database.mongodb import db

DEFAULTS = {
    "rename_output": False,
    "custom_filename": "",
    "upload_mode": "document",   # document | media
    "audio_quality": "192k",
    "video_quality": "720p",
    "audio_speed": 100,
    "audio_compress": False,
    "thumbnail_file_id": "",
    "caption": "",
    "default_format": "mp4",
    "language": "en",
}


async def get_settings(user_id: int) -> dict:
    doc = await db().user_settings.find_one({"user_id": user_id})
    out = dict(DEFAULTS)
    if doc:
        out.update({k: v for k, v in doc.items() if k not in ("_id", "user_id")})
    return out


async def set_setting(user_id: int, key: str, value) -> None:
    if key not in DEFAULTS:
        raise ValueError(f"unknown setting: {key}")
    await db().user_settings.update_one(
        {"user_id": user_id},
        {"$set": {key: value, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )
