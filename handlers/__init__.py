from aiogram import Router

from handlers import start


def build_router() -> Router:
    root = Router(name="root")
    root.include_router(start.router)
    return root
