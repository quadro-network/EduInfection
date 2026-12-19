from __future__ import annotations

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.filters import HasAccess
from bot.handlers.common import parse_callback, safe_edit, show
from bot.i18n import lang_of, t, topic_label
from bot.keyboards.common import cancel_keyboard, sentence_keyboard, topics_keyboard
from bot.models import User
from bot.services import llm, translator
from bot.services.audio import send_fresh_voice
from bot.services.voice import edge_voice
from bot.services.textutil import collapse_spaces, h
from bot.services.words import WordView, get_sentence, get_word_view, save_sentence
from bot.states import CustomTopic
from bot.topics import TOPIC_PROMPTS

router = Router(name="sentences")
router.message.filter(HasAccess())
router.callback_query.filter(HasAccess())


def _int_arg(data: str | None) -> int | None:
    chunks = parse_callback(data, 1)
    return int(chunks[0]) if chunks and chunks[0].isdigit() else None


async def _generate(session: AsyncSession, user: User, word: WordView, topic: str) -> tuple[str, InlineKeyboardMarkup, str]:
    lang = lang_of(user)
    custom = topic not in TOPIC_PROMPTS
    sentence = await llm.generate_sentence(word.term, word.translation, topic, custom=custom)
    translation = await translator.translate(sentence, lang) if lang != "en" else None
    row = await save_sentence(
        session,
        user_id=user.id,
        word_id=word.id,
        topic=topic,
        sentence=sentence,
        translation=translation,
    )
    label = f"✍️ {h(topic)}" if custom else topic_label(lang, topic)
    text = f"{t(lang, 'sentence.title', label=label)}\n\n🇬🇧 <i>{h(sentence)}</i>"
    if lang != "en":
        text += f"\n{h(translation)}" if translation else f"\n{t(lang, 'sentence.translation_missing')}"
    text += f"\n\n<b>{h(word.term)}</b> — {h(word.translation)}"
    return text, sentence_keyboard(row.id, word.id, lang), sentence


async def _voice(bot: Bot, chat_id: int, sentence: str, user: User) -> None:
    await send_fresh_voice(bot, chat_id, sentence, t(lang_of(user), "sentence.voice_title"), voice=edge_voice(user))


@router.callback_query(F.data.startswith("T:"))
async def choose_topic(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    word_id = _int_arg(callback.data)
    lang = lang_of(db_user)
    view = await get_word_view(session, db_user.id, word_id, lang) if word_id else None
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await state.clear()
    await callback.answer()
    await show(
        callback,
        t(lang, "sentence.choose", word=h(view.term)),
        topics_keyboard(view.id, lang),
    )


@router.callback_query(F.data.startswith("G:"))
async def generate_preset(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    chunks = parse_callback(callback.data, 2)
    lang = lang_of(db_user)
    if chunks is None or not chunks[0].isdigit() or chunks[1] not in TOPIC_PROMPTS:
        await callback.answer()
        return
    view = await get_word_view(session, db_user.id, int(chunks[0]), lang)
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await callback.answer(t(lang, "dialog.generating_alert"))
    await show(callback, t(lang, "sentence.generating", word=h(view.term)))
    text, markup, sentence = await _generate(session, db_user, view, chunks[1])
    await show(callback, text, markup)
    await _voice(callback.bot, callback.from_user.id, sentence, db_user)


@router.callback_query(F.data.startswith("R:"))
async def regenerate(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    sentence_id = _int_arg(callback.data)
    lang = lang_of(db_user)
    row = await get_sentence(session, db_user.id, sentence_id) if sentence_id else None
    if row is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    view = await get_word_view(session, db_user.id, row.word_id, lang)
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await callback.answer(t(lang, "dialog.generating_alert"))
    await show(callback, t(lang, "sentence.regenerating", word=h(view.term)))
    text, markup, sentence = await _generate(session, db_user, view, row.topic)
    await show(callback, text, markup)
    await _voice(callback.bot, callback.from_user.id, sentence, db_user)


@router.callback_query(F.data.startswith("C:"))
async def custom_topic_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    word_id = _int_arg(callback.data)
    lang = lang_of(db_user)
    view = await get_word_view(session, db_user.id, word_id, lang) if word_id else None
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await state.set_state(CustomTopic.waiting)
    await state.update_data(word_id=view.id)
    await callback.answer()
    await show(
        callback,
        t(lang, "sentence.custom_prompt", word=h(view.term)),
        cancel_keyboard(lang),
    )


@router.message(CustomTopic.waiting, F.text)
async def custom_topic_generate(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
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
    progress = await message.answer(t(lang, "sentence.custom_generating", topic=h(topic)))
    text, markup, sentence = await _generate(session, db_user, view, topic)
    await safe_edit(progress, text, markup)
    await _voice(message.bot, message.chat.id, sentence, db_user)
