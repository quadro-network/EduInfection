"""User TTS voice (edge-tts). Default: British Neural voices."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.models import User

# Short stable folder ids under assets/audio/en/{voice_id}/
VOICE_ID_FEMALE = "sonia"
VOICE_ID_MALE = "ryan"

VOICE_FEMALE = "en-GB-SoniaNeural"
VOICE_MALE = "en-GB-RyanNeural"

VOICE_BY_ID: dict[str, str] = {
    VOICE_ID_FEMALE: VOICE_FEMALE,
    VOICE_ID_MALE: VOICE_MALE,
}

ID_BY_VOICE: dict[str, str] = {v: k for k, v in VOICE_BY_ID.items()}

GENDER_LABELS = {"female": "👩 Женский", "male": "👨 Мужской"}
GENDER_TO_ID = {"female": VOICE_ID_FEMALE, "male": VOICE_ID_MALE}


def gender_of(user: User | None) -> str:
    gender = (getattr(user, "voice_gender", None) or "female").lower()
    return gender if gender in GENDER_LABELS else "female"


def voice_id(user: User | None = None, gender: str | None = None, voice: str | None = None) -> str:
    """Folder id for assets (sonia / ryan)."""
    if voice:
        if voice in VOICE_BY_ID:
            return voice
        mapped = ID_BY_VOICE.get(voice)
        if mapped:
            return mapped
        # unknown Neural name → sanitize for path
        return voice.replace(" ", "_")
    choice = (gender or gender_of(user)).lower()
    return GENDER_TO_ID.get(choice, VOICE_ID_FEMALE)


def edge_voice(user: User | None = None, gender: str | None = None) -> str:
    choice = (gender or gender_of(user)).lower()
    if choice == "male":
        return VOICE_MALE
    if choice == "female":
        return VOICE_FEMALE
    return get_settings().tts_voice or VOICE_FEMALE


def edge_voice_for_id(vid: str) -> str:
    return VOICE_BY_ID.get(vid, get_settings().tts_voice or VOICE_FEMALE)


async def set_voice_gender(session: AsyncSession, user: User, gender: str) -> str:
    gender = gender.lower()
    if gender not in GENDER_LABELS:
        raise ValueError("unknown gender")
    user.voice_gender = gender
    await session.commit()
    return gender
