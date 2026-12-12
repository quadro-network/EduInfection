from aiogram import Router

from bot.handlers import auth, cards, dialog, menu, sentences, words


def setup_routers() -> Router:
    root = Router()
    root.include_routers(
        auth.router,
        auth.guest_router,
        menu.router,
        cards.router,
        sentences.router,
        dialog.router,
        words.router,  # last: treats free text as a new word
    )
    return root
