from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from bot.db import SessionLocal
from bot.services.access import get_user, has_access
from bot.services.llm_profiles import set_current_tier


class ContextMiddleware(BaseMiddleware):
    """Opens a DB session and puts into data: session, db_user, has_access.
    Does not block anything — access is enforced by router filters."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        async with SessionLocal() as session:
            # access: telegram_id → users → active key (redeemed_by_user_id)
            if tg_user is not None:
                db_user = await get_user(session, tg_user.id, tg_user.username)
            else:
                db_user = None
            set_current_tier(db_user.user_type if db_user else None)
            data["session"] = session
            data["db_user"] = db_user
            data["has_access"] = await has_access(session, db_user)
            return await handler(event, data)
