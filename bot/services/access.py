from __future__ import annotations

import logging
import time
from collections import defaultdict, deque

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.models import AccessKey, User
from bot.services.textutil import utcnow

logger = logging.getLogger(__name__)


async def get_user(
    session: AsyncSession,
    telegram_id: int,
    username: str | None = None,
) -> User | None:
    """Lookup by telegram_id only. Username is updated if provided."""
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    if user is not None and username and user.username != username:
        user.username = username
        await session.commit()
    return user


async def get_user_key(session: AsyncSession, user_id: int) -> AccessKey | None:
    result = await session.execute(
        select(AccessKey)
        .where(AccessKey.redeemed_by_user_id == user_id, AccessKey.is_active.is_(True))
        .limit(1)
    )
    return result.scalar_one_or_none()


async def has_access(session: AsyncSession, user: User | None) -> bool:
    """Access: admin or an active key bound to this users.id.

    On every request: telegram_id → users → access_keys.redeemed_by_user_id.
    Disable: UPDATE access_keys SET is_active = 0 WHERE key_code = '...';
    """
    if user is None:
        return False
    if user.user_type == "admin":
        return True
    return await get_user_key(session, user.id) is not None


async def redeem_key(
    session: AsyncSession,
    *,
    telegram_id: int,
    username: str | None,
    key_code: str,
) -> tuple[bool, str]:
    """User enters only a key → users row is created/updated and the key is bound."""
    code = key_code.strip()
    if not code or len(code) > 64 or "\n" in code:
        return False, "invalid_key"

    result = await session.execute(
        select(AccessKey).where(AccessKey.key_code == code).with_for_update()
    )
    access_key = result.scalar_one_or_none()
    if access_key is None or not access_key.is_active:
        await session.rollback()
        return False, "key_not_found"

    user = await get_user(session, telegram_id, username)

    # Key already bound: allow only the same Telegram user.
    # If the users row was deleted manually and the FK did not SET NULL,
    # treat the binding as orphaned and let the key be reused.
    if access_key.redeemed_by_user_id is not None:
        bound_user = await session.get(User, access_key.redeemed_by_user_id)
        if bound_user is None:
            logger.warning(
                "clearing orphaned key binding key=%s missing users.id=%s",
                code,
                access_key.redeemed_by_user_id,
            )
            access_key.redeemed_by_user_id = None
            access_key.redeemed_at = None
            await session.flush()
        elif user is None or access_key.redeemed_by_user_id != user.id:
            await session.rollback()
            return False, "key_bound"
        else:
            user.username = username or user.username
            if user.user_type == "user":
                user.user_type = "verified"
            await session.commit()
            return True, "already_authorized"

    if user is None:
        user = User(telegram_id=telegram_id, username=username, user_type="verified")
        session.add(user)
        await session.flush()
        logger.info(
            "created users.id=%s telegram_id=%s username=%s via key=%s",
            user.id,
            telegram_id,
            username,
            code,
        )
    else:
        user.username = username or user.username
        if user.user_type == "user":
            user.user_type = "verified"

    access_key.redeemed_by_user_id = user.id
    access_key.redeemed_at = utcnow()
    await session.commit()
    logger.info(
        "redeemed key=%s for users.id=%s telegram_id=%s",
        code,
        user.id,
        telegram_id,
    )
    return True, "authorized"


class KeyAttemptLimiter:
    """Brute-force protection for keys (in-process memory)."""

    def __init__(self) -> None:
        self._attempts: dict[int, deque[float]] = defaultdict(deque)

    def _prune(self, telegram_id: int) -> deque[float]:
        window = get_settings().key_attempts_window_sec
        attempts = self._attempts[telegram_id]
        now = time.monotonic()
        while attempts and now - attempts[0] > window:
            attempts.popleft()
        return attempts

    def retry_after(self, telegram_id: int) -> int:
        attempts = self._prune(telegram_id)
        if len(attempts) < get_settings().key_attempts_limit:
            return 0
        return int(get_settings().key_attempts_window_sec - (time.monotonic() - attempts[0])) + 1

    def hit(self, telegram_id: int) -> None:
        self._prune(telegram_id).append(time.monotonic())

    def reset(self, telegram_id: int) -> None:
        self._attempts.pop(telegram_id, None)


key_limiter = KeyAttemptLimiter()
