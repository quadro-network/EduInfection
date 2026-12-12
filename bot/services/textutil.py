from __future__ import annotations

import html
import re
from datetime import datetime, timezone

CYRILLIC = re.compile(r"[А-Яа-яЁё]")
LATIN = re.compile(r"[A-Za-z]")
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")
VIETNAMESE_LATIN = re.compile(
    r"[ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯàáâãèéêìíòóôõùúăđĩũơư"
    r"Ạ-ỹ]"
)


def h(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def collapse_spaces(text: str) -> str:
    return " ".join(text.split())


def normalize_ipa(raw: str | None) -> str | None:
    if not raw:
        return None
    text = raw.strip().strip("/[]").strip()
    if not text or len(text) > 60 or CYRILLIC.search(text) or CJK.search(text):
        return None
    return f"[{text}]"


def clean_translation(raw: str | None, lang: str = "ru") -> str | None:
    if not raw:
        return None
    text = collapse_spaces(raw).strip(" \"'«».;")
    if not text or len(text) > 255:
        return None
    if lang == "zh":
        return text if is_clean_lang(text, "zh") else None
    if lang == "vi":
        return text if is_clean_lang(text, "vi") else None
    if not is_clean_lang(text, "ru"):
        return None
    return text


def is_clean_lang(text: str | None, lang: str) -> bool:
    """Reject short LLM labels that visibly mix scripts for the requested display language."""
    text = collapse_spaces(text or "")
    if not text or not any(char.isalpha() for char in text):
        return False
    has_cyrillic = bool(CYRILLIC.search(text))
    has_ascii_latin = bool(LATIN.search(text))
    has_cjk = bool(CJK.search(text))
    has_vietnamese = bool(VIETNAMESE_LATIN.search(text))
    if lang == "zh":
        return has_cjk and not has_cyrillic and not has_ascii_latin and not has_vietnamese
    if lang == "vi":
        return has_vietnamese and not has_cyrillic and not has_cjk
    if lang == "en":
        return has_ascii_latin and not has_cyrillic and not has_cjk and not has_vietnamese
    return has_cyrillic and not has_ascii_latin and not has_cjk and not has_vietnamese


def clean_english(raw: str | None, max_len: int = 400) -> str | None:
    if not raw:
        return None
    text = collapse_spaces(raw).strip(" \"'«»")
    if not text or len(text) > max_len or not LATIN.search(text) or CJK.search(text):
        return None
    return text


_LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")


def script_ok(text: str | None, lang: str) -> bool:
    """The text is written in the script of `lang` and does not mix in another language's script.

    Latin is tolerated in ru/zh (acronyms, brands, names); `leftover_english` judges those words.
    """
    text = collapse_spaces(text or "")
    if not any(char.isalpha() for char in text):
        return False
    has_cyrillic = bool(CYRILLIC.search(text))
    has_cjk = bool(CJK.search(text))
    has_vietnamese = bool(VIETNAMESE_LATIN.search(text))
    if lang == "ru":
        return has_cyrillic and not has_cjk and not has_vietnamese
    if lang == "zh":
        return has_cjk and not has_cyrillic and not has_vietnamese
    if lang == "vi":
        return not has_cyrillic and not has_cjk
    if lang == "en":
        return bool(LATIN.search(text)) and not has_cyrillic and not has_cjk
    return False


def _kept_in_latin(word: str) -> bool:
    """Acronyms and mixed-case tokens (CO2, DDoS, ETF, iPhone) legitimately stay untranslated."""
    return len(word) <= 1 or any(char.isupper() for char in word[1:])


def leftover_english(source: str, text: str, lang: str) -> list[str]:
    """English words left untranslated in `text`.

    Names (capitalized words not at the start of the source) and acronyms are allowed.
    Vietnamese is written in Latin, so there only words of 4+ letters copied from the source count.
    """
    source_words = _LATIN_WORD_RE.findall(source)
    names = {w.lower() for i, w in enumerate(source_words) if i > 0 and w[0].isupper() and w != "I"}
    source_lower = {w.lower() for w in source_words}
    leftovers: list[str] = []
    for word in _LATIN_WORD_RE.findall(text):
        key = word.lower()
        if key in names or _kept_in_latin(word):
            continue
        if lang == "vi" and (len(word) < 4 or key not in source_lower):
            continue
        if word not in leftovers:
            leftovers.append(word)
    return leftovers


def translation_defects(source: str, text: str | None, lang: str) -> int | None:
    """None — unusable (wrong or mixed script, echo of the source, runaway length);
    otherwise the number of English words left inside (0 — clean)."""
    text = collapse_spaces(text or "")
    source = collapse_spaces(source)
    if not text or not script_ok(text, lang):
        return None
    if text.casefold() == source.casefold():
        return None
    if len(text) > 4 * len(source) + 40:
        return None
    return len(leftover_english(source, text, lang))


def translation_ok(source: str, text: str | None, lang: str) -> bool:
    return translation_defects(source, text, lang) == 0
