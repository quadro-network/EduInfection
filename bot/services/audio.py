"""Send TTS: words from on-disk cache, sentences synthesized fresh every time."""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile, Message

from bot.config import get_settings
from bot.services import tts
from bot.services.textutil import collapse_spaces
from bot.services.voice import edge_voice

logger = logging.getLogger(__name__)

# cache filename -> Telegram file_id so we do not re-upload the mp3
_file_ids: dict[str, str] = {}


def _cache_path(text: str, voice: str) -> Path:
    directory = Path(get_settings().audio_cache_dir)
    directory.mkdir(parents=True, exist_ok=True)
    key = f"{voice}|{collapse_spaces(text).lower()}"
    return directory / f"{hashlib.sha1(key.encode('utf-8')).hexdigest()}.mp3"


async def cached_audio(text: str, voice: str | None = None) -> Path:
    chosen = voice or edge_voice()
    path = _cache_path(text, chosen)
    if path.exists() and path.stat().st_size > 0:
        return path
    tmp = await tts.synthesize(text, directory=path.parent, voice=chosen)
    os.replace(tmp, path)
    return path


async def send_cached_voice(
    bot: Bot,
    chat_id: int,
    text: str,
    caption: str | None = None,
    *,
    voice: str | None = None,
) -> Message | None:
    try:
        await bot.send_chat_action(chat_id, ChatAction.RECORD_VOICE)
        path = await cached_audio(text, voice=voice)
        file_id = _file_ids.get(path.name)
        if file_id:
            try:
                return await bot.send_voice(chat_id, file_id, caption=caption)
            except TelegramBadRequest:
                _file_ids.pop(path.name, None)
        message = await bot.send_voice(chat_id, FSInputFile(path), caption=caption)
        if message.voice:
            _file_ids[path.name] = message.voice.file_id
        return message
    except Exception:
        logger.exception("Voice (cached) failed")
        return None


async def send_fresh_voice(
    bot: Bot,
    chat_id: int,
    text: str,
    caption: str | None = None,
    *,
    voice: str | None = None,
) -> Message | None:
    path = None
    try:
        await bot.send_chat_action(chat_id, ChatAction.RECORD_VOICE)
        path = await tts.synthesize(text, voice=voice or edge_voice())
        return await bot.send_voice(chat_id, FSInputFile(path), caption=caption)
    except Exception:
        logger.exception("Voice (fresh) failed")
        return None
    finally:
        if path is not None:
            path.unlink(missing_ok=True)
