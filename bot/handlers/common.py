from __future__ import annotations

import re

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.i18n import t
from bot.keyboards.common import list_keyboard
from bot.services.textutil import h
from bot.services.words import LIST_KINDS, WordView, list_page

AUTH_TEXT = t("en", "auth.text")


def parse_callback(data: str | None, parts: int) -> list[str] | None:
    if not data:
        return None
    chunks = data.split(":")
    return chunks[1:] if len(chunks) == parts + 1 else None


def parse_ctx(data: str | None) -> tuple[str, int, int] | None:
    """`X:kind:page:word_id` -> (kind, page, word_id)."""
    chunks = parse_callback(data, 3)
    if chunks is None:
        return None
    kind, page, word_id = chunks
    if kind not in (*LIST_KINDS, "x") or not page.isdigit() or not word_id.isdigit():
        return None
    return kind, int(page), int(word_id)


def _highlight_term(sentence: str, term: str) -> str:
    escaped = h(sentence)
    return re.sub(re.escape(h(term)), lambda m: f"<b>{m.group(0)}</b>", escaped, flags=re.IGNORECASE)


def word_card_text(word: WordView, prefix: str = "", lang: str = "en") -> str:
    title = f"<b>{h(word.term)}</b>"
    if word.transcription:
        title += f"  <i>{h(word.transcription)}</i>"
    lines = [prefix, title] if prefix else [title]
    lines.append(f"{t(lang, 'word.translation_prefix')} {h(word.translation)}")
    if word.example:
        lines.append("")
        lines.append(f"🇬🇧 <i>{_highlight_term(word.example, word.term)}</i>")
        if word.example_translation:
            lines.append(f"{t(lang, 'word.translation_prefix')} {h(word.example_translation)}")
    lines.append("")
    if not word.in_list:
        lines.append(t(lang, "word.not_in_list"))
    elif word.is_own:
        lines.append(t(lang, "word.added_by_you"))
    else:
        lines.append(t(lang, "word.from_catalog"))
    if word.is_favorite:
        lines.append(t(lang, "word.in_fav"))
    return "\n".join(lines)


async def render_list(
    session: AsyncSession, user_id: int, kind: str, page: int, lang: str = "en"
) -> tuple[str, InlineKeyboardMarkup | None]:
    words, total, page = await list_page(session, user_id, kind, page, lang)
    header = t(lang, f"list.header.{kind}", total=total)
    if total == 0:
        return f"{header}\n\n{t(lang, f'list.empty.{kind}')}", None
    return header, list_keyboard(kind, page, total, words)


async def safe_edit(message: Message, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    try:
        await message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest as exc:
        if "message is not modified" in str(exc):
            return
        await message.answer(text, reply_markup=markup)


async def show(callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    """Redraw the message with buttons (or send a new one if the old one is unavailable)."""
    if isinstance(callback.message, Message):
        await safe_edit(callback.message, text, markup)
    else:
        await callback.bot.send_message(callback.from_user.id, text, reply_markup=markup)

