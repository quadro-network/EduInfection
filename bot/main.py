from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

# run as python -m bot.main from the telegram_bot folder
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from bot.config import get_settings
from bot.db import engine
from bot.handlers import setup_routers
from bot.middlewares.auth import ContextMiddleware
from bot.services.llm_profiles import describe_routing


async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = get_settings()
    session = AiohttpSession(proxy=settings.telegram_proxy) if settings.telegram_proxy else AiohttpSession()
    bot = Bot(
        token=settings.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.update.middleware(ContextMiddleware())
    dp.include_router(setup_routers())

    logging.info(
        "EduInfection bot starting (db=%s@%s:%s/%s, llm=%s)",
        settings.mysql_user,
        settings.mysql_host,
        settings.mysql_port,
        settings.mysql_database,
        describe_routing() if settings.llm_enabled else "off",
    )
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
