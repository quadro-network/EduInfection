"""Glosses and transcription for a new word: translator for meanings, dictionaryapi.dev for IPA."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from urllib.parse import quote

import aiohttp

from bot.config import get_settings
from bot.services import llm, translator
from bot.services.textutil import normalize_ipa
from bot.services.words import catalog_lang

logger = logging.getLogger(__name__)

_HTTP_TIMEOUT = aiohttp.ClientTimeout(total=8)


@dataclass(frozen=True)
class WordLookup:
    # gloss in the user's catalog language (None — the user has to type it)
    translation: str | None
    transcription: str | None
    # glosses for every catalog language (ru / zh / vi)
    glosses: dict[str, str | None] = field(default_factory=dict)


async def fetch_transcription(term: str) -> str | None:
    """IPA from dictionaryapi.dev (single words only)."""
    if not get_settings().online_lookup_enabled or " " in term.strip():
        return None
    url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{quote(term.strip().lower())}"
    try:
        async with aiohttp.ClientSession(timeout=_HTTP_TIMEOUT) as http:
            async with http.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json(content_type=None)
    except Exception as exc:  # noqa: BLE001
        logger.info("dictionaryapi unavailable: %s", exc)
        return None

    if not isinstance(data, list):
        return None
    for entry in data:
        ipa = normalize_ipa(entry.get("phonetic"))
        if ipa:
            return ipa
        for phonetic in entry.get("phonetics") or []:
            ipa = normalize_ipa(phonetic.get("text"))
            if ipa:
                return ipa
    return None


async def lookup_word(term: str, lang: str = "ru") -> WordLookup:
    ipa, glosses = await asyncio.gather(fetch_transcription(term), translator.translate_terms(term))
    if ipa is None:
        ipa = await llm.transcribe(term)
    return WordLookup(translation=glosses.get(catalog_lang(lang)), transcription=ipa, glosses=glosses)
