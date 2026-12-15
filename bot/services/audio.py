"""Shared on-disk TTS assets + Telegram file_id cache.

Layout:
  assets/audio/en/{voice_id}/word/{sha1}.mp3
  assets/audio/en/{voice_id}/sentence/{sha1}.mp3
  assets/audio/en/{voice_id}/combo/{word_sha1}_{sentence_sha1}.mp3

Combo = word + silent MP3 frames + sentence (pure Python, no ffmpeg).
Runtime synthesizes only if a clip is missing.
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile, Message
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert as mysql_insert

from bot.config import get_settings
from bot.db import SessionLocal
from bot.models import AudioFileCache
from bot.services import mp3, tts
from bot.services.textutil import collapse_spaces
from bot.services.voice import edge_voice, edge_voice_for_id, voice_id

logger = logging.getLogger(__name__)

KIND_WORD = "word"
KIND_SENTENCE = "sentence"
KIND_COMBO = "combo"

# storage_key -> Telegram file_id (warmed from DB on miss)
_file_ids: dict[str, str] = {}


def text_hash(text: str) -> str:
    return hashlib.sha1(collapse_spaces(text).lower().encode("utf-8")).hexdigest()


def assets_root() -> Path:
    root = Path(get_settings().assets_audio_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def _resolve_voice(voice: str | None) -> tuple[str, str]:
    """Return (voice_id folder, edge-tts Neural name)."""
    if voice in ("sonia", "ryan"):
        return voice, edge_voice_for_id(voice)
    if voice:
        vid = voice_id(voice=voice)
        neural = voice if str(voice).endswith("Neural") else edge_voice_for_id(vid)
        return vid, neural
    neural = edge_voice()
    return voice_id(voice=neural), neural


def clip_path(kind: str, text: str, voice: str | None = None, *, lang: str = "en") -> Path:
    vid, _ = _resolve_voice(voice)
    directory = assets_root() / lang / vid / kind
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"{text_hash(text)}.mp3"


def combo_path(word: str, sentence: str, voice: str | None = None, *, lang: str = "en") -> Path:
    vid, _ = _resolve_voice(voice)
    directory = assets_root() / lang / vid / KIND_COMBO
    directory.mkdir(parents=True, exist_ok=True)
    name = f"{text_hash(word)}_{text_hash(sentence)}.mp3"
    return directory / name


def storage_key(path: Path) -> str:
    """Key relative to assets root (stable across restarts)."""
    root = assets_root().resolve()
    resolved = path.resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return resolved.as_posix()


async def ensure_clip(text: str, kind: str = KIND_WORD, voice: str | None = None) -> Path:
    """Return path to word/sentence mp3; synthesize into assets if missing."""
    if kind not in (KIND_WORD, KIND_SENTENCE):
        raise ValueError(f"unsupported kind: {kind}")
    vid, neural = _resolve_voice(voice)
    path = clip_path(kind, text, vid)
    if path.exists() and path.stat().st_size > 0:
        return path
    tmp = await tts.synthesize(text, directory=path.parent, voice=neural)
    os.replace(tmp, path)
    return path


async def ensure_combo(
    word: str, sentence: str, voice: str | None = None, *, rebuild: bool = False
) -> Path:
    """Word + pause + sentence as one mp3 under assets/.../combo/."""
    vid, neural = _resolve_voice(voice)
    out = combo_path(word, sentence, vid)
    if not rebuild and out.exists() and out.stat().st_size > 0:
        return out

    word_path = await ensure_clip(word, KIND_WORD, vid)
    sentence_path = await ensure_clip(sentence, KIND_SENTENCE, vid)
    tmp = out.with_name(out.name + ".tmp")
    try:
        glued = mp3.concat_with_pause(
            word_path.read_bytes(), sentence_path.read_bytes(), get_settings().tts_pause_ms
        )
        tmp.write_bytes(glued)
        os.replace(tmp, out)
        return out
    except mp3.Mp3Error as exc:
        tmp.unlink(missing_ok=True)
        logger.warning("MP3 glue failed for %s (%s); synthesizing combo as single utterance", out.name, exc)

    joined = f"{collapse_spaces(word)}. {collapse_spaces(sentence)}"
    synthesized = await tts.synthesize(joined, directory=out.parent, voice=neural)
    os.replace(synthesized, out)
    return out


async def cached_audio(text: str, voice: str | None = None) -> Path:
    """Back-compat: cached word clip."""
    return await ensure_clip(text, KIND_WORD, voice)


async def _load_file_id(key: str) -> str | None:
    if key in _file_ids:
        return _file_ids[key]
    try:
        async with SessionLocal() as session:
            row = (
                await session.execute(select(AudioFileCache).where(AudioFileCache.storage_key == key))
            ).scalar_one_or_none()
            if row and row.telegram_file_id:
                _file_ids[key] = row.telegram_file_id
                return row.telegram_file_id
    except Exception:
        logger.exception("audio_file_cache read failed for %s", key)
    return None


async def _save_file_id(key: str, file_id: str) -> None:
    _file_ids[key] = file_id
    try:
        async with SessionLocal() as session:
            stmt = mysql_insert(AudioFileCache).values(storage_key=key, telegram_file_id=file_id)
            stmt = stmt.on_duplicate_key_update(telegram_file_id=stmt.inserted.telegram_file_id)
            await session.execute(stmt)
            await session.commit()
    except Exception:
        logger.exception("audio_file_cache write failed for %s", key)


async def send_voice_file(
    bot: Bot,
    chat_id: int,
    path: Path,
    caption: str | None = None,
) -> Message | None:
    try:
        await bot.send_chat_action(chat_id, ChatAction.RECORD_VOICE)
        key = storage_key(path)
        file_id = await _load_file_id(key)
        if file_id:
            try:
                return await bot.send_voice(chat_id, file_id, caption=caption)
            except TelegramBadRequest:
                _file_ids.pop(key, None)
        message = await bot.send_voice(chat_id, FSInputFile(path), caption=caption)
        if message.voice:
            await _save_file_id(key, message.voice.file_id)
        return message
    except Exception:
        logger.exception("Voice send failed for %s", path)
        return None


async def send_cached_voice(
    bot: Bot,
    chat_id: int,
    text: str,
    caption: str | None = None,
    *,
    voice: str | None = None,
) -> Message | None:
    try:
        path = await ensure_clip(text, KIND_WORD, voice)
        return await send_voice_file(bot, chat_id, path, caption)
    except Exception:
        logger.exception("Voice (word) failed")
        return None


async def send_card_voice(
    bot: Bot,
    chat_id: int,
    term: str,
    example: str | None = None,
    caption: str | None = None,
    *,
    voice: str | None = None,
) -> Message | None:
    """Study sound: glued word+pause+sentence when example exists; else word only."""
    try:
        if example and collapse_spaces(example):
            path = await ensure_combo(term, example, voice)
        else:
            path = await ensure_clip(term, KIND_WORD, voice)
        return await send_voice_file(bot, chat_id, path, caption)
    except Exception:
        logger.exception("Voice (card) failed")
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
