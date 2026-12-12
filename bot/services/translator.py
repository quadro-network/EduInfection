"""Machine translation: DeepL (official SDK) first, MyMemory as a fallback.

Roles are strict: the LLM only writes English content. Every gloss, sentence, dialog line
and topic label shown to the user is translated here, and English prompt context
(custom topics, glosses) is produced here from the user's language.
Each result is validated — target-language script, no mixed scripts, no English left inside —
so a wrong-language answer never reaches the user or the database.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from functools import lru_cache

import aiohttp
import deepl

from bot.config import get_settings
from bot.services.textutil import (
    CJK,
    CYRILLIC,
    VIETNAMESE_LATIN,
    collapse_spaces,
    script_ok,
    translation_defects,
)

logger = logging.getLogger(__name__)

TARGET_LANGS = ("ru", "zh", "vi")

_DEEPL_CODES = {"ru": "RU", "zh": "ZH-HANS", "vi": "VI", "en": "EN-US"}
_MYMEMORY_CODES = {"ru": "ru", "zh": "zh-CN", "vi": "vi", "en": "en"}
_MYMEMORY_MAX_BYTES = 480
_HTTP_TIMEOUT = aiohttp.ClientTimeout(total=8)
_CACHE_SIZE = 4096
_TERM_STRIP = " \"'«»“”.;:!"

_cache: OrderedDict[tuple[str, str], str] = OrderedDict()
_deepl_rejected: set[str] = set()


@lru_cache
def _deepl_client() -> deepl.DeepLClient | None:
    settings = get_settings()
    key = settings.deepl_api_key.strip()
    if not key:
        return None
    return deepl.DeepLClient(
        key,
        server_url=settings.deepl_server_url.strip() or None,
        timeout_s=settings.deepl_timeout_sec,
        max_retries=2,
        send_platform_info=False,
    )


def enabled() -> bool:
    return _deepl_client() is not None or get_settings().mymemory_fallback


def _cache_get(lang: str, text: str) -> str | None:
    key = (lang, text)
    value = _cache.get(key)
    if value is not None:
        _cache.move_to_end(key)
    return value


def _cache_put(lang: str, text: str, value: str) -> None:
    _cache[(lang, text)] = value
    _cache.move_to_end((lang, text))
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)


def _source_lang_of(text: str) -> str | None:
    if CYRILLIC.search(text):
        return "ru"
    if CJK.search(text):
        return "zh"
    if VIETNAMESE_LATIN.search(text):
        return "vi"
    return None


async def _deepl(texts: list[str], target: str, *, source: str | None, context: str | None) -> list[str | None]:
    empty: list[str | None] = [None] * len(texts)
    client = _deepl_client()
    code = _DEEPL_CODES[target]
    if client is None or code in _deepl_rejected or not texts:
        return empty

    def call() -> list[deepl.TextResult]:
        result = client.translate_text(
            texts,
            source_lang=source,
            target_lang=code,
            context=context or None,
            formality="prefer_less",
            preserve_formatting=True,
        )
        return result if isinstance(result, list) else [result]

    timeout = get_settings().deepl_timeout_sec * 3 + 5
    try:
        results = await asyncio.wait_for(asyncio.to_thread(call), timeout=timeout)
    except deepl.QuotaExceededException:
        logger.warning("DeepL quota exceeded; using fallback")
        return empty
    except deepl.AuthorizationException:
        logger.error("DeepL rejected the API key; check DEEPL_API_KEY")
        return empty
    except deepl.DeepLException as exc:
        if "target_lang" in str(exc).lower():
            _deepl_rejected.add(code)
            logger.warning("DeepL does not accept target %s; using fallback", code)
        else:
            logger.warning("DeepL error: %s", exc)
        return empty
    except asyncio.TimeoutError:
        logger.warning("DeepL timeout after %ss", timeout)
        return empty
    return [collapse_spaces(item.text) or None for item in results]


async def _mymemory(text: str, target: str, source: str = "en") -> str | None:
    if not get_settings().mymemory_fallback or len(text.encode("utf-8")) > _MYMEMORY_MAX_BYTES:
        return None
    try:
        async with aiohttp.ClientSession(timeout=_HTTP_TIMEOUT) as http:
            async with http.get(
                "https://api.mymemory.translated.net/get",
                params={"q": text, "langpair": f"{_MYMEMORY_CODES[source]}|{_MYMEMORY_CODES[target]}"},
            ) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json(content_type=None)
    except Exception as exc:  # noqa: BLE001
        logger.info("MyMemory unavailable: %s", exc)
        return None
    if str(data.get("responseStatus")) not in {"200", "None"}:
        return None
    result = collapse_spaces(str((data.get("responseData") or {}).get("translatedText") or ""))
    if not result or "MYMEMORY WARNING" in result.upper():
        return None
    return result


def _pick(source: str, candidates: list[str | None], lang: str, max_leftovers: int) -> str | None:
    best: str | None = None
    best_defects: int | None = None
    for candidate in candidates:
        defects = translation_defects(source, candidate, lang)
        if defects is None:
            continue
        if defects == 0:
            return candidate
        if defects <= max_leftovers and (best_defects is None or defects < best_defects):
            best, best_defects = candidate, defects
    if best is not None:
        logger.info("translation keeps English words: %r -> %r", source, best)
    return best


async def translate_many(
    texts: list[str], lang: str, *, context: str | None = None, max_leftovers: int = 1
) -> list[str | None]:
    """English → `lang` for a batch (one DeepL request). `context` is English text that guides
    the translation (e.g. the whole dialog) but is not translated itself."""
    results: list[str | None] = [None] * len(texts)
    if lang not in TARGET_LANGS:
        return results
    sources = [collapse_spaces(text or "") for text in texts]
    pending: list[int] = []
    for index, source in enumerate(sources):
        if not source:
            continue
        cached = _cache_get(lang, source)
        if cached is not None:
            results[index] = cached
        else:
            pending.append(index)
    if not pending:
        return results

    drafts = await _deepl([sources[i] for i in pending], lang, source="EN", context=context)
    retry: list[int] = []
    for index, draft in zip(pending, drafts):
        picked = _pick(sources[index], [draft], lang, max_leftovers=0)
        if picked is not None:
            results[index] = picked
        else:
            retry.append(index)

    if retry:
        fallbacks = await asyncio.gather(*(_mymemory(sources[i], lang) for i in retry))
        draft_of = dict(zip(pending, drafts))
        for index, fallback in zip(retry, fallbacks):
            results[index] = _pick(sources[index], [draft_of.get(index), fallback], lang, max_leftovers)

    for index in pending:
        if results[index] is not None:
            _cache_put(lang, sources[index], results[index])
        else:
            logger.warning("no valid %s translation for %r", lang, sources[index][:120])
    return results


async def translate(text: str, lang: str, *, context: str | None = None) -> str | None:
    return (await translate_many([text], lang, context=context))[0]


async def translate_term(term: str, lang: str) -> str | None:
    """Dictionary gloss of an English word or phrase in `lang`; None if no clean translation."""
    result = (await translate_many([term], lang, max_leftovers=0))[0]
    if result is None:
        return None
    gloss = collapse_spaces(result).strip(_TERM_STRIP)
    if term[:1].islower() and gloss[:1].isupper() and not gloss[1:2].isupper():
        gloss = gloss[0].lower() + gloss[1:]
    return gloss if gloss and len(gloss) <= 255 else None


async def translate_terms(term: str, langs: tuple[str, ...] = TARGET_LANGS) -> dict[str, str | None]:
    glosses = await asyncio.gather(*(translate_term(term, lang) for lang in langs))
    return dict(zip(langs, glosses))


async def to_english(text: str | None) -> str | None:
    """User text in any language → English, for LLM prompts."""
    text = collapse_spaces(text or "")
    if not text:
        return None
    if text.isascii():
        return text
    cached = _cache_get("en", text)
    if cached is not None:
        return cached

    def usable(candidate: str | None) -> bool:
        return bool(candidate) and script_ok(candidate, "en") and candidate.casefold() != text.casefold()

    result = (await _deepl([text], "en", source=None, context=None))[0]
    if not usable(result):
        source = _source_lang_of(text)
        result = await _mymemory(text, "en", source) if source else None
    if not usable(result):
        logger.warning("no English translation for %r", text[:120])
        return None
    _cache_put("en", text, result)
    return result
