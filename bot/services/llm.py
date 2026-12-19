"""LLM client (OpenAI-compatible /v1/chat/completions).

The model only writes English content (sentences, dialog topics, scenes, lines) from English prompts.
It never translates: user-language input is turned into English and every output is translated
by bot/services/translator.py.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import unicodedata
import aiohttp

from bot.config import get_settings
from bot.services import translator
from bot.services.llm_profiles import LLMProfile, profiles_for_task, uses_cloud_for_content
from bot.services.textutil import clean_english, collapse_spaces, is_clean_lang, normalize_ipa
from bot.i18n import normalize_lang
from bot.topics import TOPIC_PROMPTS

logger = logging.getLogger(__name__)

# (en, ru, zh, vi): curated topics used when generation or translation is unusable
_DIALOG_TOPIC_POOL: tuple[tuple[str, str, str, str], ...] = (
    ("cafe order", "заказ в кафе", "咖啡馆点餐", "gọi món ở quán"),
    ("funny mix-up", "смешная путаница", "有趣的误会", "hiểu lầm hài hước"),
    ("office drama", "драма в офисе", "办公室风波", "chuyện văn phòng"),
    ("lost luggage", "потерянный багаж", "行李丢失", "mất hành lý"),
    ("small mystery", "маленькая тайна", "小小谜团", "bí ẩn nhỏ"),
    ("job interview", "собеседование", "求职面试", "phỏng vấn xin việc"),
    ("first date", "первое свидание", "第一次约会", "buổi hẹn đầu"),
    ("broken phone", "сломанный телефон", "手机坏了", "điện thoại hỏng"),
    ("noisy neighbors", "шумные соседи", "吵闹的邻居", "hàng xóm ồn ào"),
    ("birthday surprise", "сюрприз на день рождения", "生日惊喜", "bất ngờ sinh nhật"),
    ("cooking disaster", "кулинарная катастрофа", "厨房灾难", "thảm họa nấu ăn"),
    ("missed train", "опоздание на поезд", "错过火车", "lỡ chuyến tàu"),
    ("doctor visit", "визит к врачу", "看医生", "đi khám bệnh"),
    ("hotel check-in", "заселение в отель", "酒店入住", "nhận phòng khách sạn"),
    ("rainy weekend", "дождливые выходные", "下雨的周末", "cuối tuần mưa"),
    ("shopping mistake", "ошибка в магазине", "购物失误", "mua nhầm đồ"),
    ("exam stress", "стресс перед экзаменом", "考试压力", "căng thẳng thi cử"),
    ("pet trouble", "проблемы с питомцем", "宠物麻烦", "rắc rối thú cưng"),
    ("space trip", "полёт в космос", "太空旅行", "chuyến bay vũ trụ"),
    ("secret recipe", "секретный рецепт", "秘密配方", "công thức bí mật"),
    ("haunted house", "дом с привидениями", "鬼屋探险", "ngôi nhà ma ám"),
    ("team project", "командный проект", "团队项目", "dự án nhóm"),
    ("street market", "уличный рынок", "街头市场", "chợ đường phố"),
    ("wrong address", "неверный адрес", "地址错了", "nhầm địa chỉ"),
)
_TOPIC_POOL_COLUMN = {"en": 0, "ru": 1, "zh": 2, "vi": 3}
_TOPIC_SEEDS = (
    "daily life", "travel", "work", "food", "fantasy", "science", "school",
    "city life", "nature", "technology", "sports", "family", "money", "art",
)

# English sentence when the model is unavailable
_FALLBACK_SENTENCES = {
    "daily": 'In everyday life, people often use the word "{word}".',
    "work": 'At work, knowing the word "{word}" can be really useful.',
    "tech": 'In technology news, you can often see the word "{word}".',
    "travel": 'While traveling, you may hear the word "{word}" quite often.',
    "news": 'Recent news stories often mention "{word}".',
    "study": 'When studying English, learners practice the word "{word}".',
}


async def _chat(
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    temperature: float,
    repeat_penalty: float | None = None,
    frequency_penalty: float | None = None,
    presence_penalty: float | None = None,
    stop: list[str] | None = None,
    task: str = "content",
) -> str | None:
    """task: content — lines, sentences; service — service requests (see profiles_for_task)."""
    if not get_settings().llm_enabled:
        return None

    for profile in profiles_for_task(task):
        payload: dict = {
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if stop:
            # OpenAI and Gemini accept at most 4-5 stop strings
            payload["stop"] = stop if profile.kind == "llamacpp" else stop[:4]
        if profile.kind == "llamacpp" and repeat_penalty is not None:
            payload["repeat_penalty"] = repeat_penalty
        # Gemini returns 400 on frequency/presence_penalty
        if profile.kind != "gemini":
            if frequency_penalty is not None:
                payload["frequency_penalty"] = frequency_penalty
            if presence_penalty is not None:
                payload["presence_penalty"] = presence_penalty
        if profile.model:
            payload["model"] = profile.model
        payload.update(profile.extra)

        content = await _post_chat(profile, payload)
        if content:
            return content
    return None


_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_RETRY_DELAY_RE = re.compile(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"')
_MAX_RETRY_WAIT_SEC = 20.0


def _retry_wait(attempt: int, retry_after: str | None, body: str) -> float:
    for raw in (retry_after, (_RETRY_DELAY_RE.search(body) or [None, None])[1]):
        try:
            if raw:
                return min(float(raw), _MAX_RETRY_WAIT_SEC)
        except ValueError:
            pass
    return min(2.0**attempt, 8.0)


async def _post_chat(profile: LLMProfile, payload: dict) -> str | None:
    """Request to one profile with retries on 429 / 5xx / network drop (cloud — also on timeout)."""
    url = f"{profile.base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {profile.api_key}"} if profile.api_key else {}
    timeout = aiohttp.ClientTimeout(total=profile.timeout_sec)
    retries = max(0, get_settings().llm_retries)
    for attempt in range(retries + 1):
        wait: float | None = None
        try:
            async with aiohttp.ClientSession(timeout=timeout) as http:
                async with http.post(url, json=payload, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        content = data["choices"][0]["message"].get("content") or ""
                        return content.strip() or None
                    body = await resp.text()
                    logger.warning("LLM[%s] HTTP %s: %s", profile.name, resp.status, body[:200])
                    if resp.status not in _RETRY_STATUSES:
                        return None
                    wait = _retry_wait(attempt, resp.headers.get("Retry-After"), body)
        except asyncio.TimeoutError:
            logger.warning("LLM[%s] timeout after %ss", profile.name, profile.timeout_sec)
            if profile.kind == "llamacpp":
                return None
            wait = _retry_wait(attempt, None, "")
        except aiohttp.ClientError as exc:
            logger.warning("LLM[%s] unavailable: %s", profile.name, exc)
            wait = _retry_wait(attempt, None, "")
        except Exception as exc:  # noqa: BLE001
            logger.warning("LLM[%s] bad response: %s", profile.name, exc)
            return None
        if attempt < retries:
            logger.info("LLM[%s] retry %s/%s in %.1fs", profile.name, attempt + 1, retries, wait)
            await asyncio.sleep(wait)
    return None


def _extract_json(text: str) -> dict | None:
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


async def transcribe(term: str) -> str | None:
    """British IPA when dictionaryapi.dev has no entry. Words and short phrases only."""
    if len(term.split()) > 3:
        return None
    content = await _chat(
        [
            {
                "role": "system",
                "content": (
                    "You are an English pronunciation dictionary. Reply ONLY with the British IPA "
                    "transcription of the user's word or phrase, without slashes, brackets or comments."
                ),
            },
            {"role": "user", "content": term},
        ],
        max_tokens=40,
        temperature=0.0,
        task="service",
    )
    return normalize_ipa(content.splitlines()[0]) if content else None


async def _english_context(text: str | None, default: str = "unknown") -> str:
    """User-language meaning/topic → English for prompts (via the translator, never the LLM)."""
    text = collapse_spaces(text or "")
    if not text:
        return default
    english = clean_english(await translator.to_english(text), max_len=200)
    return english or default


def _parse_sentence(content: str) -> str | None:
    data = _extract_json(content)
    if data is not None:
        return clean_english(str(data.get("sentence") or ""))
    for line in content.splitlines():
        if line.lower().strip().startswith("sentence:"):
            return clean_english(line.split(":", 1)[1])
    return clean_english(content.splitlines()[0])


_SENTENCE_SYSTEM_LOCAL = (
    "You invent one short English sentence for language learners.\n"
    'Reply ONLY with JSON: {"sentence":"..."}\n'
    "Rules:\n"
    "- sentence: English only, 8-20 words, MUST contain the KEYWORD exactly as given\n"
    "- The sentence MUST be about the THEME\n"
    "- Never refuse, never apologize, never use meta phrases like \"Let's practice\" or \"in a new context\"\n"
    "- Invent freely; the sentence can be funny, everyday or dramatic, but must fit the theme"
)

_SENTENCE_SYSTEM_STRICT = (
    "You are a professional ESL content writer. You write example sentences for B1-level English learners.\n"
    'Reply ONLY with JSON: {"sentence":"..."} — no markdown, no comments.\n'
    "Hard rules:\n"
    "- Exactly ONE sentence, 10-18 words, English only, ends with . ! or ?\n"
    "- It MUST contain the KEYWORD (a natural grammatical form is allowed, e.g. plural or past tense).\n"
    "- Use the KEYWORD strictly in the given MEANING, never in another sense.\n"
    "- The context must make the meaning clear: a learner should be able to guess the word from the sentence.\n"
    "- The sentence MUST be about the THEME and describe a concrete, realistic situation (who, where, what).\n"
    "- Everyday CEFR A2-B1 vocabulary around the keyword, correct grammar, natural modern English.\n"
    "- No meta phrases (\"This sentence\", \"Let's practice\", \"the word\"), no quotes around the keyword, no lists.\n"
    "- No absurd, surreal or nonsensical content; light humor is fine only if the situation stays believable."
)


async def _sentence_from_llm(word: str, meaning: str, topic_text: str, temperature: float) -> str | None:
    """Prompt: KEYWORD = study word, THEME = context/topic → invented English sentence."""
    strict = uses_cloud_for_content()
    content = await _chat(
        [
            {
                "role": "system",
                "content": _SENTENCE_SYSTEM_STRICT if strict else _SENTENCE_SYSTEM_LOCAL,
            },
            {
                "role": "user",
                "content": (
                    f"KEYWORD: {word}\n"
                    f"MEANING: {meaning or 'unknown'}\n"
                    f"THEME: {topic_text}\n"
                    "Invent one English sentence about this THEME that uses the KEYWORD."
                ),
            },
        ],
        max_tokens=220,
        temperature=temperature,
    )
    if not content:
        return None
    sentence = _parse_sentence(content)
    if not sentence:
        logger.warning("LLM sentence empty/unparsed for word=%r topic=%r: %s", word, topic_text, content[:180])
    return sentence


async def _best_sentence(word: str, meaning_text: str, topic_text: str, temperatures: tuple[float, ...]) -> str | None:
    """First sentence that contains the keyword; if none do — the first one received."""
    first: str | None = None
    for temperature in temperatures:
        sentence = await _sentence_from_llm(word, meaning_text, topic_text, temperature=temperature)
        if sentence is None:
            continue
        if _contains_keyword(sentence, word):
            return sentence
        logger.info("sentence without keyword %r rejected: %r", word, sentence)
        first = first or sentence
    return first


def _sentence_temperatures(base: float) -> tuple[float, ...]:
    # give the cloud model more attempts: it should bring the sentence up to requirements itself
    return (base, base + 0.1, base + 0.2) if uses_cloud_for_content() else (base, base + 0.2)


async def generate_sentence(word: str, meaning: str, topic: str, *, custom: bool) -> str:
    """English sentence for the word. Tries the model several times, else a themed template."""
    if custom:
        topic_text = await _english_context(topic, default="everyday life")
    else:
        topic_text = TOPIC_PROMPTS.get(topic, topic)
    meaning_text = await _english_context(meaning)
    sentence = await _best_sentence(word, meaning_text, topic_text, _sentence_temperatures(0.75))
    if sentence is not None:
        return sentence
    if custom:
        return f'When talking about "{topic_text}", people often mention {word}.'
    return _FALLBACK_SENTENCES.get(topic, _FALLBACK_SENTENCES["study"]).format(word=word)


async def example_sentence(word: str, meaning: str) -> str | None:
    """English example for a card. None if the model is unavailable."""
    meaning_text = await _english_context(meaning)
    return await _best_sentence(word, meaning_text, "everyday life, simple and short", _sentence_temperatures(0.6))


_CATEGORY_SLUGS = (
    "general",
    "ml_ai",
    "cybersec",
    "devops",
    "backend",
    "frontend",
    "data",
    "cloud",
    "mobile",
    "other",
)


async def classify_word_category(term: str, meaning: str) -> str:
    """Return a category slug from the fixed list (defaults to other)."""
    meaning_text = await _english_context(meaning)
    content = await _chat(
        [
            {
                "role": "system",
                "content": (
                    "Classify the English vocabulary term into exactly one category. "
                    "Reply with JSON only: {\"slug\":\"...\"}. "
                    f"Allowed slugs: {', '.join(_CATEGORY_SLUGS)}."
                ),
            },
            {
                "role": "user",
                "content": f"TERM: {term}\nMEANING: {meaning_text}",
            },
        ],
        max_tokens=40,
        temperature=0.0,
        task="service",
    )
    data = _extract_json(content or "") or {}
    slug = str(data.get("slug") or "").strip().lower()
    if slug in _CATEGORY_SLUGS:
        return slug
    # loose match in raw content
    raw = (content or "").lower()
    for candidate in _CATEGORY_SLUGS:
        if candidate in raw:
            return candidate
    return "other"


async def topic_reading_text(terms: list[str]) -> str | None:
    """Generate a cohesive English text of exactly 5 sentences using the given keywords."""
    if not terms:
        return None
    sample = terms[:40]
    content = await _chat(
        [
            {
                "role": "system",
                "content": (
                    "Write a short cohesive English paragraph of EXACTLY 5 sentences for language learners. "
                    "Naturally include as many of the given keywords as possible (inflected forms OK). "
                    "Keep vocabulary simple. Reply with JSON only: {\"text\":\"...\"}."
                ),
            },
            {
                "role": "user",
                "content": "KEYWORDS: " + ", ".join(sample),
            },
        ],
        max_tokens=320,
        temperature=0.7,
    )
    data = _extract_json(content or "") or {}
    text = collapse_spaces(str(data.get("text") or content or ""))
    if not text:
        return None
    # ensure we don't return the raw JSON braces
    if text.startswith("{") and "text" in text:
        data = _extract_json(text) or {}
        text = collapse_spaces(str(data.get("text") or ""))
    return text or None


_TOPIC_PREFIX_RE = re.compile(r"^\[?\d+\]?\.?\s*")
_SPEAKER_PREFIX_RE = re.compile(r"^\s*(?:[-*]\s*)?(?P<speaker>[A-Za-zА-Яа-яЁё0-9 _.'-]{1,40})\s*[:—-]\s*")
_CYR_TO_LAT = str.maketrans(
    {
        "а": "a",
        "б": "b",
        "в": "v",
        "г": "g",
        "д": "d",
        "е": "e",
        "ё": "e",
        "ж": "zh",
        "з": "z",
        "и": "i",
        "й": "y",
        "к": "k",
        "л": "l",
        "м": "m",
        "н": "n",
        "о": "o",
        "п": "p",
        "р": "r",
        "с": "s",
        "т": "t",
        "у": "u",
        "ф": "f",
        "х": "h",
        "ц": "ts",
        "ч": "ch",
        "ш": "sh",
        "щ": "sh",
        "ъ": "",
        "ы": "y",
        "ь": "",
        "э": "e",
        "ю": "yu",
        "я": "ya",
    }
)


def safe_latin_name(name: str | None) -> str:
    """Latin-only speaker name for small local LLMs."""
    raw = collapse_spaces(name or "")
    if not raw:
        return "Alex"
    transliterated = raw.lower().translate(_CYR_TO_LAT)
    ascii_text = unicodedata.normalize("NFKD", transliterated).encode("ascii", "ignore").decode("ascii")
    words = re.findall(r"[A-Za-z]+", ascii_text)
    if not words:
        return "Alex"
    return words[0][:18].capitalize() or "Alex"


def parse_dialog_topics(content: str, limit: int = 6) -> list[str]:
    if not re.match(r"^\s*\[?\d+\]?\.?", content):
        content = "1. " + content
    topics: list[str] = []
    for line in content.splitlines():
        topic = _TOPIC_PREFIX_RE.sub("", line).strip(" -–—\t\"'«»")
        if topic:
            topics.append(topic[:100])
        if len(topics) == limit:
            break
    return topics


def _clean_topic_list(topics: list[str], lang: str, limit: int = 6) -> list[str]:
    seen: set[str] = set()
    clean: list[str] = []
    for topic in topics:
        topic = collapse_spaces(topic).strip(" -–—\t\"'«»")
        key = topic.lower()
        if topic and key not in seen and is_clean_lang(topic, lang) and _is_short_topic(topic, lang):
            clean.append(topic[:100])
            seen.add(key)
        if len(clean) == limit:
            break
    return clean


def _is_short_topic(topic: str, lang: str) -> bool:
    topic = collapse_spaces(topic)
    if lang == "zh":
        return 2 <= len(re.findall(r"[\u3400-\u9fff]", topic)) <= 12
    max_words = 6 if lang == "vi" else 4 if lang == "ru" else 3
    return 1 <= len(re.findall(r"[^\W\d_]+", topic, flags=re.UNICODE)) <= max_words


async def generate_dialog_topics(word: str, meaning: str, *, avoid: list[str] | tuple[str, ...] = ()) -> list[str]:
    """Up to 10 unique English topic candidates, never repeating `avoid`."""
    meaning_text = await _english_context(meaning)
    banned = {topic.lower() for topic in avoid}
    found: list[str] = []
    for attempt in range(3):
        seeds = ", ".join(random.sample(_TOPIC_SEEDS, 3))
        avoid_text = ", ".join([*avoid, *found][:16])
        content = await _chat(
            [
                {
                    "role": "system",
                    "content": (
                        "Create ten short, varied dialogue topics for English learners.\n"
                        "Reply as a numbered list only.\n"
                        "No examples, no explanations, no extra text.\n"
                        "English only, 2-3 words each. Short labels, not sentences."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"WORD: {word}\nMEANING: {meaning_text}\nINSPIRATION: {seeds}"
                        + (f"\nDO NOT USE: {avoid_text}" if avoid_text else "")
                    ),
                },
            ],
            max_tokens=220,
            temperature=min(1.05, 0.85 + 0.1 * attempt),
            repeat_penalty=1.12,
            task="service",
        )
        for topic in _clean_topic_list(parse_dialog_topics(content or "", limit=10), "en", 10):
            if topic.lower() not in banned:
                banned.add(topic.lower())
                found.append(topic)
        if len(found) >= 8:
            break
    return found[:10]


async def localize_dialog_topics(
    candidates: list[str], lang: str, *, avoid: list[str] | tuple[str, ...] = (), limit: int = 6
) -> tuple[list[str], list[str]]:
    """Pairs of (english prompt topic, display label); labels come from the translator,
    unusable ones are dropped and refilled from the curated pool."""
    lang = normalize_lang(lang)
    pairs: list[tuple[str, str]] = []
    if lang not in translator.TARGET_LANGS:
        pairs = [(topic, topic) for topic in candidates]
    else:
        labels = await translator.translate_many(candidates, lang, max_leftovers=0)
        seen_labels: set[str] = set()
        for topic, label in zip(candidates, labels):
            label = collapse_spaces(label or "").strip(" .!\"'«»")
            if label and is_clean_lang(label, lang) and _is_short_topic(label, lang) and label.lower() not in seen_labels:
                seen_labels.add(label.lower())
                pairs.append((topic, label[:100]))

    used = {topic.lower() for topic, _ in pairs} | {topic.lower() for topic in avoid}
    column = _TOPIC_POOL_COLUMN.get(lang, 0)
    pool = [row for row in _DIALOG_TOPIC_POOL if row[0] not in used]
    random.shuffle(pool)
    if len(pool) < limit - len(pairs):
        pool += [row for row in _DIALOG_TOPIC_POOL if row not in pool]
    for row in pool:
        if len(pairs) >= limit:
            break
        if row[0] not in {topic for topic, _ in pairs}:
            pairs.append((row[0], row[column]))
    pairs = pairs[:limit]
    return [topic for topic, _ in pairs], [label for _, label in pairs]


def parse_character_indices(content: str, total: int) -> list[int]:
    indexes: list[int] = []
    for raw in re.findall(r"\d+", content):
        idx = int(raw) - 1
        if 0 <= idx < total and idx not in indexes:
            indexes.append(idx)
        if len(indexes) == 3:
            break
    return indexes


async def pick_character_index(word: str, topic: str, characters: list[dict[str, str]]) -> int:
    numbered = "\n".join(
        f"{i + 1}. {c['name']} — {', '.join(c['traits'].split(', ')[:2])}" for i, c in enumerate(characters)
    )
    content = await _chat(
        [
            {
                "role": "system",
                "content": (
                    "Pick exactly three character numbers that would make a lively English mini-dialogue. "
                    "Reply only with numbers separated by commas."
                ),
            },
            {"role": "user", "content": f"WORD: {word}\nTOPIC: {topic}\nCHARACTERS:\n{numbered}"},
        ],
        max_tokens=24,
        temperature=0.4,
        repeat_penalty=1.08,
        task="service",
    )
    indexes = parse_character_indices(content or "", len(characters))
    return random.choice(indexes) if indexes else random.randrange(len(characters))


def clean_dialog_line(text: str | None, *speaker_names: str) -> str | None:
    if not text:
        return None
    line = collapse_spaces(text.splitlines()[0]).strip(" \"'“”‘’«»")
    if not line:
        return None
    for _ in range(2):
        match = _SPEAKER_PREFIX_RE.match(line)
        if not match:
            break
        speaker = match.group("speaker").strip().lower()
        known = {name.lower() for name in speaker_names if name}
        if speaker in known or speaker in {"user", "assistant", "character"}:
            line = line[match.end() :].strip(" \"'“”‘’«»")
        else:
            break
    return clean_english(line, max_len=220)


# Dialogs (scene plan, drama beats, line checks) live in bot/services/dialog_writer.py


def _contains_keyword(line: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word.lower())}", line.lower()) is not None
