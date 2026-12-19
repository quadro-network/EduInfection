from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.filters import HasAccess
from bot.handlers.common import parse_ctx, render_list, safe_edit, show, word_card_text
from bot.i18n import lang_of, t
from bot.keyboards.common import cancel_keyboard, delete_confirm_keyboard, word_card_keyboard
from bot.models import User
from bot.services import llm, lookup
from bot.services.audio import send_cached_voice
from bot.services.voice import edge_voice
from bot.services.textutil import CYRILLIC, LATIN, collapse_spaces, h
from bot.services.words import (
    WordView,
    add_to_list,
    create_own_word,
    default_category_id,
    find_word_by_term,
    get_category_by_slug,
    get_link,
    get_word_view,
    remove_from_list,
    set_personal_translation,
    set_transcription,
    toggle_favorite,
)
from bot.states import AddWord, EditTranslation


async def _resolve_category_id(session: AsyncSession, term: str, translation: str) -> int:
    slug = await llm.classify_word_category(term, translation)
    cat = await get_category_by_slug(session, slug)
    if cat is not None:
        return cat.id
    return await default_category_id(session)

router = Router(name="words")
router.message.filter(HasAccess())
router.callback_query.filter(HasAccess())


async def _render_card(callback: CallbackQuery, session: AsyncSession, user: User, kind: str, page: int, word_id: int) -> None:
    lang = lang_of(user)
    view = await get_word_view(session, user.id, word_id, lang)
    if view is None:
        await show(callback, t(lang, "common.word_missing"))
        return
    if kind == "x":
        kind, page = ("m" if view.in_list else "a"), 0
    await show(callback, word_card_text(view, lang=lang), word_card_keyboard(view, kind, page, lang))


# --- word card --------------------------------------------------------------


@router.callback_query(F.data.startswith("W:"))
async def word_card(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    ctx = parse_ctx(callback.data)
    if ctx is None:
        await callback.answer()
        return
    await callback.answer()
    await _render_card(callback, session, db_user, *ctx)


@router.callback_query(F.data.startswith("A:"))
async def word_add_to_list(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    ctx = parse_ctx(callback.data)
    lang = lang_of(db_user)
    if ctx is None or await get_word_view(session, db_user.id, ctx[2], lang) is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await add_to_list(session, db_user.id, ctx[2], lang=lang)
    await callback.answer(t(lang, "word.added"))
    await _render_card(callback, session, db_user, *ctx)


@router.callback_query(F.data.startswith("F:"))
async def word_favorite(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    ctx = parse_ctx(callback.data)
    lang = lang_of(db_user)
    if ctx is None or await get_word_view(session, db_user.id, ctx[2], lang) is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    favorite = await toggle_favorite(session, db_user.id, ctx[2], lang)
    await callback.answer(t(lang, "word.favorite_added" if favorite else "word.favorite_removed"))
    await _render_card(callback, session, db_user, *ctx)


@router.callback_query(F.data.startswith("D:"))
async def word_delete_ask(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    ctx = parse_ctx(callback.data)
    lang = lang_of(db_user)
    view = await get_word_view(session, db_user.id, ctx[2], lang) if ctx else None
    if ctx is None or view is None or not view.in_list:
        await callback.answer(t(lang, "word.no_list"), show_alert=True)
        return
    await callback.answer()
    await show(
        callback,
        t(lang, "word.delete_confirm", word=h(view.term)),
        delete_confirm_keyboard(ctx[0], ctx[1], ctx[2], lang),
    )


@router.callback_query(F.data.startswith("X:"))
async def word_delete_confirm(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    ctx = parse_ctx(callback.data)
    if ctx is None:
        await callback.answer()
        return
    kind, page, word_id = ctx
    lang = lang_of(db_user)
    removed = await remove_from_list(session, db_user.id, word_id, lang)
    await callback.answer(t(lang, "word.deleted" if removed else "word.already_deleted"))
    text, markup = await render_list(session, db_user.id, "m" if kind == "x" else kind, page, lang)
    await show(callback, text, markup)


@router.callback_query(F.data.startswith("S:"))
async def word_speak(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    word_id = callback.data.split(":", 1)[1]
    lang = lang_of(db_user)
    view = await get_word_view(session, db_user.id, int(word_id), lang) if word_id.isdigit() else None
    if view is None:
        await callback.answer(t(lang, "common.word_not_found"), show_alert=True)
        return
    await callback.answer(t(lang, "word.speaking"))
    voice = edge_voice(db_user)
    if await send_cached_voice(callback.bot, callback.from_user.id, view.term, f"🔊 {h(view.term)}", voice=voice) is None:
        await callback.bot.send_message(callback.from_user.id, t(lang, "word.voice_failed"))


# --- edit translation -------------------------------------------------------


@router.callback_query(F.data.startswith("E:"))
async def edit_translation_start(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    word_id = callback.data.split(":", 1)[1]
    lang = lang_of(db_user)
    view = await get_word_view(session, db_user.id, int(word_id), lang) if word_id.isdigit() else None
    if view is None or not view.in_list:
        await callback.answer(t(lang, "word.no_list"), show_alert=True)
        return
    await state.set_state(EditTranslation.waiting)
    await state.update_data(word_id=view.id)
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        t(lang, "word.edit_prompt", word=h(view.term), translation=h(view.translation)),
        reply_markup=cancel_keyboard(lang),
    )


@router.message(EditTranslation.waiting, F.text)
async def edit_translation_save(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    translation = collapse_spaces(message.text or "")
    lang = lang_of(db_user)
    if not 1 <= len(translation) <= 255:
        await message.answer(t(lang, "word.translation_len"), reply_markup=cancel_keyboard(lang))
        return
    word_id = (await state.get_data()).get("word_id")
    await state.clear()
    if word_id is None or await get_link(session, db_user.id, word_id) is None:
        await message.answer(t(lang, "word.no_list"))
        return
    await set_personal_translation(session, db_user.id, word_id, translation, lang)
    view = await get_word_view(session, db_user.id, word_id, lang)
    await message.answer(
        word_card_text(view, t(lang, "word.translation_updated"), lang),
        reply_markup=word_card_keyboard(view, "m", 0, lang),
    )


# --- add word ---------------------------------------------------------------

BATCH_MAX = 30


async def _send_word_voice(message: Message, term: str, user: User) -> None:
    await send_cached_voice(message.bot, message.chat.id, term, f"🔊 {h(term)}", voice=edge_voice(user))


def _split_terms(raw: str) -> list[str]:
    parts = [collapse_spaces(part) for part in (raw or "").split(";")]
    seen: set[str] = set()
    terms: list[str] = []
    for part in parts:
        if not part:
            continue
        key = part.casefold()
        if key in seen:
            continue
        seen.add(key)
        terms.append(part)
    return terms


async def _add_one_term(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    term: str,
    *,
    allow_manual: bool,
) -> tuple[str, WordView | None]:
    """Returns (status, view_or_none). status: added|already|created|manual|invalid."""
    lang = lang_of(user)
    if not 1 <= len(term) <= 100:
        return "invalid", None
    if not LATIN.search(term) or CYRILLIC.search(term):
        return "invalid", None

    existing = await find_word_by_term(session, user.id, term, lang)
    if existing is not None:
        link = await get_link(session, user.id, existing.id)
        if link is None:
            await add_to_list(session, user.id, existing.id, source="own", lang=lang)
            status = "added"
        else:
            status = "already"
        if not existing.transcription:
            ipa = await lookup.fetch_transcription(term)
            if ipa:
                await set_transcription(session, existing.id, ipa, lang)
        view = await get_word_view(session, user.id, existing.id, lang)
        return status, view

    result = await lookup.lookup_word(term, lang)
    if result.translation is None:
        if allow_manual:
            await state.set_state(AddWord.manual_translation)
            await state.update_data(term=term, transcription=result.transcription, glosses=result.glosses)
            return "manual", None
        return "manual", None

    category_id = await _resolve_category_id(session, term, result.translation)
    word = await create_own_word(
        session,
        user_id=user.id,
        term=term,
        translation=result.translation,
        transcription=result.transcription,
        lang=lang,
        glosses=result.glosses,
        category_id=category_id,
    )
    view = await get_word_view(session, user.id, word.id, lang)
    return "created", view


async def _add_term(message: Message, state: FSMContext, session: AsyncSession, user: User, raw: str) -> None:
    lang = lang_of(user)
    terms = _split_terms(raw)
    if not terms:
        await message.answer(t(lang, "word.term_len"))
        return

    if len(terms) == 1:
        term = terms[0]
        if not 1 <= len(term) <= 100:
            await message.answer(t(lang, "word.term_len"))
            return
        if not LATIN.search(term) or CYRILLIC.search(term):
            await message.answer(t(lang, "word.send_english"))
            return
        existing = await find_word_by_term(session, user.id, term, lang)
        progress = None if existing is not None else await message.answer(t(lang, "word.translating", word=h(term)))
        status, view = await _add_one_term(message, state, session, user, term, allow_manual=True)
        if status == "invalid":
            await message.answer(t(lang, "word.send_english"))
            return
        if status == "manual":
            text = t(lang, "word.manual_translation", word=h(term))
            if progress is not None:
                await safe_edit(progress, text, cancel_keyboard(lang))
            else:
                await message.answer(text, reply_markup=cancel_keyboard(lang))
            return
        if view is None:
            await message.answer(t(lang, "common.word_missing"))
            return
        prefix = t(lang, "word.already_prefix" if status == "already" else "word.added_prefix")
        card = word_card_text(view, prefix, lang)
        markup = word_card_keyboard(view, "m", 0, lang)
        if progress is not None:
            await safe_edit(progress, card, markup)
        else:
            await message.answer(card, reply_markup=markup)
        await _send_word_voice(message, view.term, user)
        return

    if len(terms) > BATCH_MAX:
        await message.answer(t(lang, "word.batch_limit", max=BATCH_MAX))
        return

    progress = await message.answer(t(lang, "word.batch_progress", current=0, total=len(terms)))
    added: list[str] = []
    already: list[str] = []
    failed: list[str] = []
    last_view = None

    for index, term in enumerate(terms, start=1):
        status, view = await _add_one_term(message, state, session, user, term, allow_manual=False)
        if status in {"added", "created"}:
            added.append(term)
            last_view = view or last_view
        elif status == "already":
            already.append(term)
            last_view = view or last_view
        else:
            failed.append(term)
        if index == 1 or index == len(terms) or index % 5 == 0:
            await safe_edit(progress, t(lang, "word.batch_progress", current=index, total=len(terms)))

    lines = [t(lang, "word.batch_done", added=len(added), already=len(already), failed=len(failed))]
    if added:
        lines.append(t(lang, "word.batch_added_list", words=", ".join(added[:15]) + ("…" if len(added) > 15 else "")))
    if already:
        lines.append(
            t(lang, "word.batch_already_list", words=", ".join(already[:15]) + ("…" if len(already) > 15 else ""))
        )
    if failed:
        lines.append(
            t(lang, "word.batch_failed_list", words=", ".join(failed[:15]) + ("…" if len(failed) > 15 else ""))
        )
    await safe_edit(progress, "\n".join(lines))
    if last_view is not None:
        await message.answer(
            word_card_text(last_view, t(lang, "word.added_prefix"), lang),
            reply_markup=word_card_keyboard(last_view, "m", 0, lang),
        )


@router.message(AddWord.term, F.text)
async def add_word_term(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    await state.clear()
    await _add_term(message, state, session, db_user, message.text or "")


@router.message(AddWord.manual_translation, F.text)
async def add_word_manual(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    translation = collapse_spaces(message.text or "")
    lang = lang_of(db_user)
    if not 1 <= len(translation) <= 255:
        await message.answer(t(lang, "word.translation_len"), reply_markup=cancel_keyboard(lang))
        return
    data = await state.get_data()
    await state.clear()
    term = data.get("term")
    if not term:
        await message.answer(t(lang, "word.restart"))
        return
    category_id = await _resolve_category_id(session, term, translation)
    word = await create_own_word(
        session,
        user_id=db_user.id,
        term=term,
        translation=translation,
        transcription=data.get("transcription"),
        lang=lang,
        glosses=data.get("glosses"),
        category_id=category_id,
    )
    view = await get_word_view(session, db_user.id, word.id, lang)
    await message.answer(
        word_card_text(view, t(lang, "word.added_prefix"), lang),
        reply_markup=word_card_keyboard(view, "m", 0, lang),
    )
    await _send_word_voice(message, view.term, db_user)


@router.message(StateFilter(None), F.text)
async def free_text(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    text = message.text or ""
    if text.startswith("/"):
        await message.answer(t(lang_of(db_user), "word.unknown_command"))
        return
    await _add_term(message, state, session, db_user, text)


@router.message()
async def unsupported(message: Message, db_user: User) -> None:
    await message.answer(t(lang_of(db_user), "word.unsupported"))
