from __future__ import annotations

import asyncio
import json
import logging
import unicodedata
from contextlib import suppress

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.characters import CHARACTERS, character_label, character_voice
from bot.filters import HasAccess
from bot.handlers.common import parse_callback, safe_edit, show
from bot.i18n import lang_of, t
from bot.keyboards.common import cancel_keyboard, dialog_topics_keyboard
from bot.models import Dialog, DialogLine, User, WordTopic
from bot.services import dialog_writer, llm, translator
from bot.services.audio import send_fresh_voice
from bot.services.textutil import CYRILLIC, collapse_spaces, h, is_clean_lang, utcnow
from bot.services.voice import edge_voice, gender_of
from bot.services.words import WordView, get_word_view
from bot.states import DialogTopic

logger = logging.getLogger(__name__)
router = Router(name="dialog")
router.message.filter(HasAccess())
router.callback_query.filter(HasAccess())

RenderedLine = tuple[str, str, str, str | None]


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _int_arg(data: str | None) -> int | None:
    chunks = parse_callback(data, 1)
    return int(chunks[0]) if chunks and chunks[0].isdigit() else None


def _display_name(source_user) -> str:
    name = getattr(source_user, "first_name", None) or getattr(source_user, "full_name", None)
    return collapse_spaces(name or getattr(source_user, "username", None) or "Вы")[:40]


def _db_speaker_name(name: str) -> str:
    chars = [
        char
        for char in name
        if char not in {"\u200d", "\ufe0e", "\ufe0f"} and unicodedata.category(char) not in {"So", "Sk"}
    ]
    return (collapse_spaces("".join(chars)) or "Speaker")[:96]


def _final_keyboard(word_id: int, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_btn(t(lang, "dialog.other_topic"), f"DL:{word_id}")],
            [_btn(t(lang, "common.back_word"), f"W:x:0:{word_id}")],
        ]
    )


_LOADER_FRAMES = ("😎", "😍", "😄", "😵‍💫", "🥸", "🤩", "🤓", "😵")


async def _animate_loader(message: Message) -> None:
    index = 0
    while True:
        frame = _LOADER_FRAMES[index % len(_LOADER_FRAMES)]
        dots = "." * (1 + index % 3)
        await safe_edit(message, f"{frame} {dots}")
        index += 1
        await asyncio.sleep(0.7)


async def _start_emoji_loader(anchor: Message) -> tuple[Message | None, asyncio.Task | None]:
    """Separate emoji loader under the status message; deleted by `_stop_emoji_loader`."""
    try:
        loader = await anchor.answer(_LOADER_FRAMES[0])
    except Exception:
        logger.warning("Failed to send emoji loader", exc_info=True)
        return None, None
    return loader, asyncio.create_task(_animate_loader(loader))


async def _stop_emoji_loader(loader: Message | None, task: asyncio.Task | None) -> None:
    if task is not None:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    if loader is not None:
        with suppress(Exception):
            await loader.delete()


async def _topic_for_prompt(topic: str) -> str:
    """The LLM is prompted in English only; an untranslatable topic falls back to a neutral one."""
    if topic.isascii() and not CYRILLIC.search(topic):
        return topic
    return await translator.to_english(topic) or "everyday life"


async def _display_topic(topic: str, topic_for_prompt: str, lang: str) -> str:
    if is_clean_lang(topic, lang):
        return topic
    if lang != "en":
        translated = await translator.translate(topic_for_prompt, lang)
        if is_clean_lang(translated, lang):
            return translated
    return t(lang, "topic.custom")


def _decode_topics(raw: str) -> tuple[list[str], list[str]] | None:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    topics = data.get("topics") if isinstance(data, dict) else None
    labels = data.get("labels") if isinstance(data, dict) else None
    if not isinstance(topics, list) or not isinstance(labels, list):
        return None
    topics = [str(topic) for topic in topics[:6]]
    labels = [str(label) for label in labels[:6]]
    return (topics, labels) if len(topics) == 6 and len(labels) == 6 else None


async def _cached_topics(session: AsyncSession, user_id: int, word_id: int, lang: str) -> tuple[list[str], list[str]] | None:
    row = (
        await session.execute(
            select(WordTopic).where(WordTopic.user_id == user_id, WordTopic.word_id == word_id, WordTopic.lang == lang)
        )
    ).scalar_one_or_none()
    return _decode_topics(row.topics_json) if row is not None else None


async def _save_topics(
    session: AsyncSession, user_id: int, word_id: int, lang: str, topics: list[str], labels: list[str]
) -> None:
    row = (
        await session.execute(
            select(WordTopic).where(WordTopic.user_id == user_id, WordTopic.word_id == word_id, WordTopic.lang == lang)
        )
    ).scalar_one_or_none()
    payload = json.dumps({"topics": topics[:6], "labels": labels[:6]}, ensure_ascii=False)
    if row is None:
        session.add(WordTopic(user_id=user_id, word_id=word_id, lang=lang, topics_json=payload, updated_at=utcnow()))
    else:
        row.topics_json = payload
        row.updated_at = utcnow()
    await session.commit()


async def _show_topic_choices(
    callback: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    view: WordView,
    *,
    refresh: bool = False,
) -> None:
    lang = lang_of(user)
    await state.clear()
    await state.set_state(DialogTopic.waiting)
    cached = await _cached_topics(session, user.id, view.id, lang)
    previous = cached[0] if cached else []
    if refresh:
        cached = None
    if cached is None:
        await show(callback, t(lang, "dialog.prepare", word=h(view.term)))
        loader = task = None
        if isinstance(callback.message, Message):
            loader, task = await _start_emoji_loader(callback.message)
        try:
            candidates = await llm.generate_dialog_topics(view.term, view.translation, avoid=previous)
            topics, labels = await llm.localize_dialog_topics(candidates, lang, avoid=previous)
        finally:
            await _stop_emoji_loader(loader, task)
        await _save_topics(session, user.id, view.id, lang, topics, labels)
    else:
        topics, labels = cached
    await state.update_data(word_id=view.id, topics=topics, topic_labels=labels)
    await show(
        callback,
        t(lang, "dialog.choose", word=h(view.term)),
        dialog_topics_keyboard(view.id, labels, lang),
    )


async def _send_line_voice(
    message: Message,
    *,
    text: str,
    speaker: str,
    voice: str,
) -> None:
    await send_fresh_voice(message.bot, message.chat.id, text, f"<b>{h(speaker)}:</b> {h(text)}", voice=voice)


async def _with_translations(rendered: list[tuple[str, str, str]], lang: str) -> list[RenderedLine]:
    if lang == "en":
        return [(speaker, line, voice, None) for speaker, line, voice in rendered]

    lines = [line for _, line, _ in rendered]
    translations = await translator.translate_many(lines, lang, context="\n".join(lines))
    return [(speaker, line, voice, tr) for (speaker, line, voice), tr in zip(rendered, translations)]


def _format_dialog_line(speaker: str, line: str, translation: str | None, lang: str) -> str:
    text = f"<b>{h(speaker)}:</b> {h(line)}"
    if lang != "en" and translation:
        text += f"\n{t(lang, 'word.translation_prefix')} <tg-spoiler>{h(translation)}</tg-spoiler>"
    return text


async def _save_dialog(
    session: AsyncSession,
    db_user: User,
    view: WordView,
    topic_for_prompt: str,
    character_name: str,
    rendered: list[RenderedLine],
) -> None:
    try:
        dialog = Dialog(
            user_id=db_user.id,
            word_id=view.id,
            topic=topic_for_prompt[:128],
            character_name=character_name[:64],
        )
        session.add(dialog)
        await session.flush()
        session.add_all(
            [
                DialogLine(
                    dialog_id=dialog.id,
                    line_no=index + 1,
                    speaker=_db_speaker_name(speaker),
                    text=line,
                    translation=translation,
                    voice=voice,
                )
                for index, (speaker, line, voice, translation) in enumerate(rendered)
            ]
        )
        await session.commit()
    except Exception:
        with suppress(Exception):
            await session.rollback()
        logger.warning(
            "Failed to persist generated dialog for user_id=%s word_id=%s",
            db_user.id,
            view.id,
            exc_info=True,
        )


async def _generate_dialog(
    session: AsyncSession,
    db_user: User,
    source_user,
    progress: Message,
    view: WordView,
    topic: str,
    display_topic: str | None = None,
) -> None:
    lang = lang_of(db_user)
    display_name = _display_name(source_user)
    safe_user_name = llm.safe_latin_name(getattr(source_user, "first_name", None) or getattr(source_user, "username", None))
    topic_for_prompt = await _topic_for_prompt(topic)
    character = CHARACTERS[await llm.pick_character_index(view.term, topic_for_prompt, CHARACTERS)]
    character_name = character["name"]
    character_trait = character.get("traits") or character.get("trait") or ""
    character_display = character_label(character_name)
    user_voice = edge_voice(db_user)
    partner_voice = character_voice(character_name, user_voice=user_voice, user_gender=gender_of(db_user))

    await safe_edit(
        progress,
        t(lang, "dialog.generating", word=h(view.term), character=h(character_display)),
    )

    async def report(count: int) -> None:
        await progress.bot.send_chat_action(progress.chat.id, ChatAction.TYPING)
        await safe_edit(
            progress,
            t(
                lang,
                "dialog.generating_progress",
                word=h(view.term),
                character=h(character_display),
                count=count,
                total=dialog_writer.DIALOG_LINES,
            ),
        )

    loader, loader_task = await _start_emoji_loader(progress)
    try:
        lines = await dialog_writer.write_dialog(
            word=view.term,
            meaning=view.translation,
            topic=topic_for_prompt,
            user_name=safe_user_name,
            partner_name=character_name,
            partner_traits=character_trait,
            on_line=report,
        )
        rendered = [
            (display_name, line, user_voice) if index % 2 == 0 else (character_display, line, partner_voice)
            for index, line in enumerate(lines)
        ]
        rendered_with_translations = await _with_translations(rendered, lang)
        body = "\n\n".join(
            _format_dialog_line(speaker, line, translation, lang)
            for speaker, line, _voice, translation in rendered_with_translations
        )
        text = (
            f"{t(lang, 'dialog.title', word=h(view.term))}\n"
            f"{t(lang, 'dialog.topic')}: <i>{h(display_topic or topic)}</i>\n"
            f"{t(lang, 'dialog.partner')}: <b>{h(character_display)}</b>\n\n"
            f"{body}"
        )
    finally:
        await _stop_emoji_loader(loader, loader_task)

    await safe_edit(progress, text, _final_keyboard(view.id, lang))
    for speaker, line, voice, _translation in rendered_with_translations:
        await _send_line_voice(progress, text=line, speaker=speaker, voice=voice)
    await _save_dialog(session, db_user, view, topic_for_prompt, character_name, rendered_with_translations)


@router.callback_query(F.data.startswith("DL:"))
async def dialog_topics(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    word_id = _int_arg(callback.data)
    lang = lang_of(db_user)
    view = await get_word_view(session, db_user.id, word_id, lang) if word_id else None
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await callback.answer(t(lang, "dialog.prepare_alert"))
    await _show_topic_choices(callback, state, session, db_user, view)


@router.callback_query(F.data.startswith("DR:"))
async def dialog_refresh_topics(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    word_id = _int_arg(callback.data)
    lang = lang_of(db_user)
    view = await get_word_view(session, db_user.id, word_id, lang) if word_id else None
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await callback.answer(t(lang, "dialog.refreshing_topics"))
    await _show_topic_choices(callback, state, session, db_user, view, refresh=True)


@router.callback_query(F.data.startswith("DT:"))
async def dialog_generate_preset(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    arg = callback.data.split(":", 1)[1]
    data = await state.get_data()
    lang = lang_of(db_user)
    topics = data.get("topics") or []
    topic_labels = data.get("topic_labels") or topics
    word_id = data.get("word_id")
    if not arg.isdigit() or int(arg) >= len(topics):
        await callback.answer(t(lang, "dialog.expired"), show_alert=True)
        return
    view = await get_word_view(session, db_user.id, word_id, lang) if word_id else None
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    index = int(arg)
    topic = topics[index]
    display_topic = topic_labels[index] if index < len(topic_labels) else topic
    await state.clear()
    await callback.answer(t(lang, "dialog.generating_alert"))
    await show(callback, t(lang, "dialog.generating_topic", topic=h(display_topic)))
    if isinstance(callback.message, Message):
        await _generate_dialog(session, db_user, callback.from_user, callback.message, view, topic, display_topic)


@router.callback_query(F.data == "DC")
async def dialog_custom_hint(callback: CallbackQuery, db_user: User) -> None:
    lang = lang_of(db_user)
    await callback.answer()
    await show(callback, t(lang, "dialog.custom_prompt"), cancel_keyboard(lang))


@router.message(DialogTopic.waiting, F.text)
async def dialog_generate_custom(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    topic = collapse_spaces(message.text or "")
    lang = lang_of(db_user)
    if not 2 <= len(topic) <= 100:
        await message.answer(t(lang, "topic.len"), reply_markup=cancel_keyboard(lang))
        return
    word_id = (await state.get_data()).get("word_id")
    await state.clear()
    view = await get_word_view(session, db_user.id, word_id, lang) if word_id else None
    if view is None:
        await message.answer(t(lang, "common.word_not_found"))
        return
    progress = await message.answer(t(lang, "dialog.generating_topic", topic=h(topic)))
    topic_for_prompt = await _topic_for_prompt(topic)
    display_topic = await _display_topic(topic, topic_for_prompt, lang)
    await _generate_dialog(session, db_user, message.from_user, progress, view, topic_for_prompt, display_topic)
