"""User TTS voice (edge-tts)."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.models import User

VOICE_FEMALE = "en-US-JennyNeural"
VOICE_MALE = "en-US-GuyNeural"

GENDER_LABELS = {"female": "👩 Женский", "male": "👨 Мужской"}


def gender_of(user: User | None) -> str:
    gender = (getattr(user, "voice_gender", None) or "female").lower()
    return gender if gender in GENDER_LABELS else "female"


def edge_voice(user: User | None = None, gender: str | None = None) -> str:
    choice = (gender or gender_of(user)).lower()
    if choice == "male":
        return VOICE_MALE
    if choice == "female":
        return VOICE_FEMALE
    return get_settings().tts_voice or VOICE_FEMALE


async def set_voice_gender(session: AsyncSession, user: User, gender: str) -> str:
    gender = gender.lower()
    if gender not in GENDER_LABELS:
        raise ValueError("unknown gender")
    user.voice_gender = gender
    await session.commit()
    return gender
