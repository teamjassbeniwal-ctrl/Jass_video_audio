import time
from aiogram.types import Message


class Progress:
    """Edits a Telegram message at most every `interval` seconds."""

    def __init__(self, message: Message, label: str, interval: float = 3.0):
        self.message = message
        self.label = label
        self.interval = interval
        self._last = 0.0
        self._start = time.monotonic()

    async def update(self, text: str, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last < self.interval:
            return
        self._last = now
        elapsed = int(now - self._start)
        try:
            await self.message.edit_text(
                f"⏳ <b>{self.label}</b>\n{text}\n<i>elapsed {elapsed}s</i>"
            )
        except Exception:
            pass  # message may have been deleted or unchanged

    async def done(self, text: str) -> None:
        try:
            await self.message.edit_text(text)
        except Exception:
            pass
