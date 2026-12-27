from aiogram import Router

from handlers import start, help as help_mod, settings as settings_mod
from handlers import callbacks, thumbnail, video


def build_router() -> Router:
    root = Router(name="root")
    root.include_router(start.router)
    root.include_router(help_mod.router)
    root.include_router(settings_mod.router)
    root.include_router(thumbnail.router)
    root.include_router(video.router)
    root.include_router(callbacks.router)
    return root
