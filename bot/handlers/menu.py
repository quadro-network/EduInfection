from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.filters import HasAccess
from bot.handlers.cards import render_course, stop_game
from bot.handlers.common import parse_callback, render_list, show
from bot.keyboards.common import (
    cancel_keyboard,
    main_menu,
)
from bot.i18n import LANGS, gender_label, lang_of, menu_action, menu_labels, t
from bot.models import AccessKey, User
from bot.services.access import get_user_key
from bot.services.llm_profiles import model_label_for_user_type
from bot.services.textutil import h
from bot.services.voice import GENDER_LABELS, gender_of, set_voice_gender
from bot.services.words import LIST_KINDS, user_stats
from bot.states import AddWord

# registered before routers with FSM states: menu buttons always interrupt input
router = Router(name="menu")
router.message.filter(HasAccess())
router.callback_query.filter(HasAccess())

_LIST_ACTIONS = {"catalog": "a", "my": "m", "fav": "f"}


@router.message(F.text.in_(menu_labels("cards")))
async def open_cards(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    await stop_game(message.bot, message.chat.id, state, session, db_user)
    text, markup = await render_course(
        session,
        db_user.id,
        "general",
        0,
        lang_of(db_user),
        is_admin=db_user.user_type == "admin",
    )
    await message.answer(text, reply_markup=markup)


@router.message(F.text.in_(menu_labels("catalog") | menu_labels("my") | menu_labels("fav")))
async def open_list(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    await stop_game(message.bot, message.chat.id, state, session, db_user)
    action = menu_action(message.text)
    text, markup = await render_list(session, db_user.id, _LIST_ACTIONS[action], 0, lang_of(db_user))
    await message.answer(text, reply_markup=markup)


@router.message(F.text.in_(menu_labels("add")))
async def add_word_start(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    await stop_game(message.bot, message.chat.id, state, session, db_user)
    await state.set_state(AddWord.term)
    lang = lang_of(db_user)
    await message.answer(t(lang, "add.prompt"), reply_markup=cancel_keyboard(lang))


def _cabinet_keyboard(user: User) -> InlineKeyboardMarkup:
    lang = lang_of(user)
    rows = [[InlineKeyboardButton(text=t(lang, "cabinet.settings_btn"), callback_data="cab:settings")]]
    if user.user_type == "admin":
        rows.append([InlineKeyboardButton(text=t(lang, "cabinet.admin_btn"), callback_data="cab:admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


_VOICE_ICON = "🔊"
_LANG_ICON = "🌐"
_MODEL_ICON = "🤖"


def _settings_text(user: User) -> str:
    lang = lang_of(user)
    gender = gender_of(user)
    model = model_label_for_user_type(user.user_type) or "—"
    return (
        f"{t(lang, 'settings.title')}\n\n"
        f"{_VOICE_ICON} {t(lang, 'settings.voice')}: <b>{gender_label(lang, gender)}</b>\n"
        f"{_LANG_ICON} {t(lang, 'settings.language')}: <b>{LANGS[lang]}</b>\n"
        f"{_MODEL_ICON} {t(lang, 'settings.model')}: <b>{h(model)}</b>\n\n"
        f"{t(lang, 'settings.choose')}"
    )


def _section_header(text: str) -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=f"━━ {text} ━━", callback_data="noop")]


def _settings_keyboard(user: User) -> InlineKeyboardMarkup:
    lang = lang_of(user)
    current = gender_of(user)
    rows = [_section_header(f"{_VOICE_ICON} {t(lang, 'settings.voice')}")]
    rows.append(
        [
            InlineKeyboardButton(
                text=f"{'✅ ' if key == current else ''}{gender_label(lang, key)}",
                callback_data=f"cab:voice:{key}",
            )
            for key in GENDER_LABELS
        ]
    )
    rows.append(_section_header(f"{_LANG_ICON} {t(lang, 'settings.language')}"))
    lang_buttons = [
        InlineKeyboardButton(text=f"{'✅ ' if code == lang else ''}{label}", callback_data=f"cab:lang:{code}")
        for code, label in LANGS.items()
    ]
    rows.extend(lang_buttons[i : i + 2] for i in range(0, len(lang_buttons), 2))
    rows.append([InlineKeyboardButton(text=t(lang, "settings.back"), callback_data="cab:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _cabinet_text(message_user, session: AsyncSession, db_user: User) -> str:
    lang = lang_of(db_user)
    total, own, favorites = await user_stats(session, db_user.id, lang)
    key = await get_user_key(session, db_user.id)
    if key is not None:
        code = key.key_code
        masked = f"{code[:4]}…{code[-3:]}" if len(code) > 8 else "•" * len(code)
        access_line = f"{t(lang, 'cabinet.access_key')}: <code>{h(masked)}</code>"
    else:
        access_line = t(lang, "cabinet.access_admin")
    gender = gender_of(db_user)
    return (
        f"{t(lang, 'cabinet.title')}\n\n"
        f"{t(lang, 'cabinet.name')}: {h(message_user.full_name)}\n"
        f"{t(lang, 'cabinet.telegram_id')}: <code>{message_user.id}</code>\n"
        f"{access_line}\n"
        f"{t(lang, 'cabinet.voice')}: <b>{gender_label(lang, gender)}</b>\n"
        f"{t(lang, 'cabinet.language')}: <b>{LANGS[lang]}</b>\n"
        f"{t(lang, 'cabinet.since')}: {db_user.created_at:%d.%m.%Y}\n\n"
        f"{t(lang, 'cabinet.total')}: <b>{total}</b>\n"
        f"{t(lang, 'cabinet.own')}: <b>{own}</b>\n"
        f"{t(lang, 'cabinet.favorites')}: <b>{favorites}</b>"
    )


@router.message(F.text.in_(menu_labels("cabinet")))
async def cabinet(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    await stop_game(message.bot, message.chat.id, state, session, db_user)
    await message.answer(
        await _cabinet_text(message.from_user, session, db_user),
        reply_markup=_cabinet_keyboard(db_user),
    )


@router.callback_query(F.data == "cab:home")
async def cabinet_home(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    await callback.answer()
    await show(callback, await _cabinet_text(callback.from_user, session, db_user), _cabinet_keyboard(db_user))


@router.callback_query(F.data == "cab:settings")
async def cabinet_settings(callback: CallbackQuery, db_user: User) -> None:
    await callback.answer()
    await show(callback, _settings_text(db_user), _settings_keyboard(db_user))


@router.callback_query(F.data.startswith("cab:voice:"))
async def cabinet_voice(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    gender = callback.data.rsplit(":", 1)[-1]
    if gender not in GENDER_LABELS:
        await callback.answer()
        return
    await set_voice_gender(session, db_user, gender)
    await callback.answer(f"{t(lang_of(db_user), 'settings.voice')}: {gender_label(lang_of(db_user), gender)}")
    await show(callback, _settings_text(db_user), _settings_keyboard(db_user))


@router.callback_query(F.data.startswith("cab:lang:"))
async def cabinet_lang(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    lang = callback.data.rsplit(":", 1)[-1]
    if lang not in LANGS:
        await callback.answer()
        return
    db_user.ui_lang = lang
    await session.commit()
    await callback.answer(t(lang, "settings.menu_updated", language=LANGS[lang]))
    await show(callback, _settings_text(db_user), _settings_keyboard(db_user))
    await callback.bot.send_message(
        callback.from_user.id,
        t(lang, "settings.menu_updated", language=LANGS[lang]),
        reply_markup=main_menu(lang),
    )


def _mask_key(code: str) -> str:
    return f"{code[:4]}…{code[-3:]}" if len(code) > 8 else "•" * len(code)


def _user_label(user: User) -> str:
    handle = f"@{user.username}" if user.username else "без username"
    tg = str(user.telegram_id) if user.telegram_id is not None else "no tg"
    return f"#{user.id} · {tg} · {handle} · {user.user_type}"


async def _admin_panel(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    users = (
        await session.execute(select(User).order_by(desc(User.id)).limit(6))
    ).scalars().all()
    keys = (
        await session.execute(select(AccessKey).order_by(desc(AccessKey.id)).limit(8))
    ).scalars().all()

    lines = ["🛡 <b>Админ-панель</b>", "", "<b>Последние пользователи</b>"]
    rows: list[list[InlineKeyboardButton]] = []
    if users:
        for user in users:
            lines.append(h(_user_label(user)))
            rows.append(
                [
                    InlineKeyboardButton(
                        text=f"🗑 Удалить #{user.id}",
                        callback_data=f"adm:du:{user.id}",
                    )
                ]
            )
    else:
        lines.append("Пользователей пока нет.")

    lines.extend(["", "<b>Последние ключи</b>"])
    if keys:
        for key in keys:
            if key.redeemed_by_user_id is None:
                owner = "свободен"
            else:
                owner_user = await session.get(User, key.redeemed_by_user_id)
                if owner_user:
                    handle = f"@{owner_user.username}" if owner_user.username else "без username"
                    owner = f"#{owner_user.id} {handle}"
                else:
                    owner = f"orphan #{key.redeemed_by_user_id}"
            status = "активен" if key.is_active else "отключён"
            lines.append(f"#{key.id} · <code>{h(key.key_code)}</code> · {status} · {h(owner)}")
            rows.append(
                [
                    InlineKeyboardButton(text=f"🔓 Освободить #{key.id}", callback_data=f"adm:fk:{key.id}"),
                    InlineKeyboardButton(text=f"⛔️ Отключить #{key.id}", callback_data=f"adm:dk:{key.id}"),
                ]
            )
    else:
        lines.append("Ключей пока нет.")

    rows.append([InlineKeyboardButton(text="🏷 IT-категории слов", callback_data="adm:cats")])
    rows.append([InlineKeyboardButton(text="🔄 Обновить", callback_data="cab:admin")])
    rows.append([InlineKeyboardButton(text="◀️ В кабинет", callback_data="cab:home")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def _admin_categories(session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    from bot.services import cards as cards_svc

    cats = await cards_svc.list_it_categories(session)
    lines = ["🏷 <b>Категории каталога</b>", "", "Откройте категорию в карточках или смените слово вручную через SQL / бэкфилл."]
    rows: list[list[InlineKeyboardButton]] = []
    for cat in cats:
        count = await cards_svc.category_word_count(session, cat.id)
        lines.append(f"• <b>{h(cat.name_ru)}</b> ({cat.slug}) — {count} слов · scope={cat.scope}")
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"🃏 {cat.name_ru} ({count})",
                    callback_data=f"adm:opencat:{cat.id}",
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="◀️ Назад", callback_data="cab:admin")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def _require_admin(callback: CallbackQuery, db_user: User) -> bool:
    if db_user.user_type == "admin":
        return True
    await callback.answer(t(lang_of(db_user), "common.unavailable"), show_alert=True)
    return False


@router.callback_query(F.data == "cab:admin")
async def cabinet_admin(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    if not await _require_admin(callback, db_user):
        return
    await callback.answer()
    await show(callback, *(await _admin_panel(session)))


@router.callback_query(F.data == "adm:cats")
async def admin_cats(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    if not await _require_admin(callback, db_user):
        return
    await callback.answer()
    await show(callback, *(await _admin_categories(session)))


@router.callback_query(F.data.startswith("adm:"))
async def admin_action(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    if not await _require_admin(callback, db_user):
        return
    parts = callback.data.split(":")
    if len(parts) == 3 and parts[1] == "opencat" and parts[2].isdigit():
        from bot.handlers.cards import render_course
        from bot.services import cards as cards_svc

        src = cards_svc.encode_source(cards_svc.SOURCE_CATEGORY, int(parts[2]))
        await callback.answer()
        await show(
            callback,
            *(
                await render_course(
                    session,
                    db_user.id,
                    src,
                    0,
                    lang_of(db_user),
                    is_admin=True,
                )
            ),
        )
        return
    if len(parts) != 3 or not parts[2].isdigit():
        await callback.answer()
        return
    action, item_id = parts[1], int(parts[2])

    if action in {"du", "fk", "dk"}:
        labels = {
            "du": f"Удалить пользователя #{item_id}?",
            "fk": f"Освободить ключ #{item_id} для повторного использования?",
            "dk": f"Отключить ключ #{item_id}?",
        }
        buttons = [
            [
                InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"adm:c{action}:{item_id}"),
                InlineKeyboardButton(text="Отмена", callback_data="cab:admin"),
            ]
        ]
        await callback.answer()
        await show(callback, f"⚠️ {labels[action]}", InlineKeyboardMarkup(inline_keyboard=buttons))
        return

    if action == "cfk":
        key = await session.get(AccessKey, item_id)
        if key is not None:
            key.redeemed_by_user_id = None
            key.redeemed_at = None
            await session.commit()
        await callback.answer("Ключ освобождён")
        await show(callback, *(await _admin_panel(session)))
        return

    if action == "cdk":
        key = await session.get(AccessKey, item_id)
        if key is not None:
            key.is_active = False
            await session.commit()
        await callback.answer("Ключ отключён")
        await show(callback, *(await _admin_panel(session)))
        return

    if action == "cdu":
        user = await session.get(User, item_id)
        if user is not None and user.id == db_user.id:
            await callback.answer("Нельзя удалить текущего администратора", show_alert=True)
            await show(callback, *(await _admin_panel(session)))
            return
        if user is not None:
            await session.execute(
                update(AccessKey)
                .where(AccessKey.redeemed_by_user_id == user.id)
                .values(redeemed_by_user_id=None, redeemed_at=None)
            )
            await session.delete(user)
            await session.commit()
        await callback.answer("Пользователь удалён")
        await show(callback, *(await _admin_panel(session)))
        return

    await callback.answer()


@router.callback_query(F.data.startswith("L:"))
async def list_page_cb(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    chunks = parse_callback(callback.data, 2)
    if chunks is None or chunks[0] not in LIST_KINDS or not chunks[1].isdigit():
        await callback.answer()
        return
    text, markup = await render_list(session, db_user.id, chunks[0], int(chunks[1]), lang_of(db_user))
    await callback.answer()
    await show(callback, text, markup)


@router.callback_query(F.data == "noop")
async def noop(callback: CallbackQuery) -> None:
    await callback.answer()


@router.callback_query(F.data == "cancel")
async def cancel(callback: CallbackQuery, state: FSMContext, db_user: User) -> None:
    await state.clear()
    lang = lang_of(db_user)
    await callback.answer(t(lang, "common.cancelled_alert"))
    await show(callback, t(lang, "common.cancelled"))
