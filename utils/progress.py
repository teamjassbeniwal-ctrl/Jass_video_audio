import asyncio
import logging
import time
from typing import Optional

from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, Message

log = logging.getLogger(__name__)


def human_bytes(n: float) -> str:
    if n < 1024:
        return f"{n:.1f} B"
    for unit in ("KB", "MB", "GB", "TB"):
        n /= 1024.0
        if n < 1024.0:
            if unit == "KB":
                return f"{n:.1f} {unit}"
            return f"{n:.2f} {unit}" if n < 100 else f"{n:.1f} {unit}"
    return f"{n:.2f} TB"


def human_time(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "Calculating..."
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds}s"
    m, s = divmod(seconds, 60)
    if m < 60:
        return f"{m}m {s}s" if s else f"{m}m"
    h, m = divmod(m, 60)
    return f"{h}h {m}m"


def make_bar(percent: float, length: int = 10) -> str:
    percent = max(0.0, min(100.0, percent))
    filled = int(round(percent / 100.0 * length))
    return "■" * filled + "□" * (length - filled)


def progress_keyboard(job_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Progress ⚡", callback_data=f"prog:show:{job_id}"),
                InlineKeyboardButton(text="Cancel ❌", callback_data=f"prog:cancel:{job_id}"),
            ]
        ]
    )


class ProgressTracker:
    def __init__(self, message: Message, job_id: str, filename: str, total_bytes: int = 0):
        self.message = message
        self.job_id = job_id
        self.filename = filename
        self.total_bytes = max(0, total_bytes)

        self.phase = "Downloading"        # Downloading | Processing | Uploading | Done
        self.current_bytes = 0
        self.percent = 0.0
        self.speed_bps = 0.0
        self.eta_seconds: Optional[float] = None
        self.finalizing = False
        self.subtitle = ""

        self._start_ts = time.monotonic()
        self._phase_start_ts = self._start_ts
        self._last_bytes = 0
        self._last_ts = self._start_ts
        self._last_edit_ts = 0.0
        self._edit_interval = 2.5
        self._stopped = False
        self._task: Optional[asyncio.Task] = None
        self.proc = None
        self.cancel_event = None

    def set_phase(self, phase: str, subtitle: str = "", total_bytes: Optional[int] = None) -> None:
        self.phase = phase
        self.subtitle = subtitle
        if total_bytes is not None:
            self.total_bytes = total_bytes
        self._phase_start_ts = time.monotonic()
        self._last_ts = self._phase_start_ts
        self._last_bytes = self.current_bytes
        self.finalizing = False

    def update_bytes(self, current: int) -> None:
        now = time.monotonic()
        dt = now - self._last_ts
        if dt >= 0.5:
            db = current - self._last_bytes
            if db > 0:
                inst_speed = db / dt
                self.speed_bps = inst_speed if self.speed_bps == 0 else (self.speed_bps * 0.4 + inst_speed * 0.6)
            self._last_bytes = current
            self._last_ts = now

        self.current_bytes = current
        if self.total_bytes > 0:
            self.percent = min(99.9, (current / self.total_bytes) * 100.0)
            if self.speed_bps > 1:
                self.eta_seconds = max(0.0, (self.total_bytes - current) / self.speed_bps)
            else:
                self.eta_seconds = None
        else:
            elapsed = max(0.1, now - self._phase_start_ts)
            self.eta_seconds = None
            self.percent = 0.0

    def update_processing(self, processed_sec: float, duration_sec: float, speed_factor: Optional[float] = None) -> None:
        self.phase = "Processing"
        if duration_sec > 0:
            self.percent = min(99.9, (processed_sec / duration_sec) * 100.0)
            remaining_media = max(0.0, duration_sec - processed_sec)
            if speed_factor and speed_factor > 0:
                self.speed_bps = 0.0
                self.eta_seconds = remaining_media / speed_factor
                self.subtitle = f"Speed : {speed_factor:.2f}x"
            else:
                self.eta_seconds = None
        self.current_bytes = int(processed_sec)
        self.total_bytes = int(duration_sec)

    def mark_upload_finalizing(self) -> None:
        self.finalizing = True
        self.percent = 99.9
        self.speed_bps = (self.total_bytes / max(1.0, time.monotonic() - self._phase_start_ts)) if self.total_bytes else 0
        self.eta_seconds = 0

    def render_message(self) -> str:
        bar = make_bar(self.percent)
        header = f"<b>{self.phase} :</b> <code>{self.filename[:55]}</code>"

        if self.phase == "Processing":
            done_str = human_time(self.current_bytes)
            total_str = human_time(self.total_bytes)
            speed_str = self.subtitle or "Processing..."
            eta_str = human_time(self.eta_seconds)
            return (
                f"{header}\n\n"
                f"[{bar}] {self.percent:.2f}%\n\n"
                f"➔ {done_str} Of {total_str}\n\n"
                f"➔ {speed_str}\n\n"
                f"➔ Time Left : {eta_str}"
            )

        done_b = human_bytes(self.current_bytes)
        total_b = human_bytes(self.total_bytes) if self.total_bytes else "..."
        if self.finalizing:
            speed_str = f"{human_bytes(self.speed_bps)}/s" if self.speed_bps else "Finalizing..."
            eta_str = "Almost done"
        else:
            speed_str = f"{human_bytes(self.speed_bps)}/s" if self.speed_bps > 1 else "Calculating..."
            eta_str = human_time(self.eta_seconds)

        return (
            f"{header}\n\n"
            f"[{bar}] {self.percent:.2f}%\n\n"
            f"➔ {done_b} Of {total_b}\n\n"
            f"➔ Speed : {speed_str}\n\n"
            f"➔ Time Left : {eta_str}"
        )

    def render_alert(self) -> str:
        bar = make_bar(self.percent)
        if self.phase == "Processing":
            return (
                f"{self.phase}....\n\n"
                f"[{bar}] {self.percent:.2f}%\n\n"
                f"➔ {human_time(self.current_bytes)} Of {human_time(self.total_bytes)}\n\n"
                f"➔ {self.subtitle or 'Processing'}\n\n"
                f"➔ Time Left : {human_time(self.eta_seconds)}"
            )
        done_b = human_bytes(self.current_bytes)
        total_b = human_bytes(self.total_bytes) if self.total_bytes else "..."
        speed_str = f"{human_bytes(self.speed_bps)}/s" if self.speed_bps > 1 else "Calculating..."
        return (
            f"{self.phase}....\n\n"
            f"[{bar}] {self.percent:.2f}%\n\n"
            f"➔ {done_b} Of {total_b}\n\n"
            f"➔ Speed : {speed_str}\n\n"
            f"➔ Time Left : {human_time(self.eta_seconds)}"
        )

    async def force_edit(self) -> None:
        text = self.render_message()
        kb = progress_keyboard(self.job_id)
        try:
            await self.message.edit_text(text, reply_markup=kb)
            self._last_edit_ts = time.monotonic()
        except Exception:
            pass

    async def _ticker(self) -> None:
        while not self._stopped:
            await asyncio.sleep(self._edit_interval)
            if self._stopped:
                break
            now = time.monotonic()
            if self.phase == "Downloading" and self.current_bytes == 0:
                # Local Bot API getFile is fetching from Telegram to disk
                elapsed = int(now - self._phase_start_ts)
                self.subtitle = f"Fetching from Telegram... ({elapsed}s)"
            if self.finalizing:
                self.percent = 99.9
                if self.total_bytes:
                    elapsed = max(0.5, now - self._phase_start_ts)
                    self.speed_bps = self.total_bytes / elapsed
            await self.force_edit()

    def start(self) -> None:
        if not self._task:
            self._task = asyncio.create_task(self._ticker())

    async def stop(self) -> None:
        self._stopped = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
