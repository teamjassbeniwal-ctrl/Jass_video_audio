from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    BOT_TOKEN: str
    TELEGRAM_API_ID: str = "25331263"
    TELEGRAM_API_HASH: str = "cab85305bf85125a2ac053210bcd1030"
    TELEGRAM_API_ROOT: str = "http://127.0.0.1:8081"   # e.g. http://127.0.0.1:8081
    MONGODB_URL: str
    MONGODB_DB: str = "media_converter"
    OWNER_ID: int
    ADMIN_IDS: str = ""          # comma-separated
    REDIS_URL: str = ""
    PORT: int = 8000
    WEBHOOK_URL: str = ""        # empty -> polling mode
    WEBHOOK_SECRET: str = "changeme"

    BOT_NAME: str = "Media Converter Bot"
    SUPPORT_USERNAME: str = "@your_support"

    # Free plan defaults (overridable in DB by admin)
    FREE_DAILY_UPLOAD_MB: int = 5120
    FREE_MAX_FILE_MB: int = 2048
    FREE_BULK_URL: int = 2
    MAX_LOCAL_DOWNLOAD_MB: int = 1900   # safety cap under the 2 GB Local Bot API limit

    def admin_list(self) -> set[int]:
        ids = {self.OWNER_ID}
        for x in self.ADMIN_IDS.split(","):
            x = x.strip()
            if x.isdigit():
                ids.add(int(x))
        return ids


settings = Settings()
