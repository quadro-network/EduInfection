from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from bot.filters import HasAccess
from bot.i18n import lang_of, t
from bot.keyboards.common import main_menu
from bot.models import User
from bot.services.access import get_user, key_limiter, redeem_key
from bot.services.textutil import h

router = Router(name="start")

# everything from a user without access
guest_router = Router(name="guest")
guest_router.message.filter(HasAccess(False))
guest_router.callback_query.filter(HasAccess(False))

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, has_access: bool, db_user: User | None) -> None:
    await state.clear()
    lang = lang_of(db_user)
    if has_access:
        hint = t(lang, "auth.welcome_hint")
        await message.answer(
            t(lang, "auth.start_known", name=h(message.from_user.first_name), hint=hint),
            reply_markup=main_menu(lang),
        )
        return
    await message.answer(t(lang, "auth.text"), reply_markup=ReplyKeyboardRemove())


@guest_router.message(F.text)
async def guest_key_attempt(message: Message, state: FSMContext, session: AsyncSession) -> None:
    lang = "en"
    if (message.text or "").startswith("/"):
        await message.answer(t(lang, "auth.text"))
        return
    telegram_id = message.from_user.id
    wait = key_limiter.retry_after(telegram_id)
    if wait:
        await message.answer(t(lang, "auth.too_many", minutes=wait // 60 + 1))
        return

    ok, code = await redeem_key(
        session,
        telegram_id=telegram_id,
        username=message.from_user.username,
        key_code=message.text or "",
    )
    if not ok:
        key_limiter.hit(telegram_id)
        await message.answer(f"❌ {t(lang, f'auth.failure.{code}')}\n\n{t(lang, 'auth.text')}")
        return

    key_limiter.reset(telegram_id)
    await state.clear()
    try:
        await message.delete()
    except Exception:  # noqa: BLE001
        pass
    db_user = await get_user(session, telegram_id, message.from_user.username)
    lang = lang_of(db_user)
    await message.answer(
        f"✅ {t(lang, f'auth.success.{code}')}\n\n{t(lang, 'auth.welcome_hint')}",
        reply_markup=main_menu(lang),
    )


@guest_router.message()
async def guest_other(message: Message) -> None:
    await message.answer(t("en", "auth.text"))


@guest_router.callback_query()
async def guest_callback(callback: CallbackQuery) -> None:
    await callback.answer(t("en", "auth.callback_first"), show_alert=True)
