"""Courses and lessons for Cards mode."""

from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.models import CardProgress, UserWord, WordStatus
from bot.services.textutil import utcnow
from bot.services.words import CATALOG_MODELS, catalog_lang, catalog_model, display_translation

LESSON_SIZE = 10
LESSONS_PER_TEST = 4
TEST_SIZE = 10
TEST_STAGE = 7

COURSES = {
    "main": "Курс 1 · Общий словарь",
    "my": "Курс 2 · Мои слова",
}
STAGES = {
    1: "Изучение",
    2: "Запоминание",
    3: "Повторение",
    4: "Аудирование",
    5: "Написание",
    6: "Закрепление",
}
STAGE_ICONS = {1: "🔵", 2: "🔵", 3: "🔵", 4: "🟢", 5: "🟢", 6: "🔴"}
HINTS = {2: 1, 4: 3, 5: 3, 6: 3}


def _visible_word_for(user_id: int, word_model):
    return or_(word_model.added_by_user_id.is_(None), word_model.added_by_user_id == user_id)


async def course_word_ids(session: AsyncSession, user_id: int, course: str, lang: str = "en") -> list[int]:
    word_model = catalog_model(lang)
    if course == "my":
        query = (
            select(UserWord.word_id)
            .join(word_model, UserWord.word_id == word_model.id)
            .where(
                UserWord.user_id == user_id,
                _visible_word_for(user_id, word_model),
            )
            .order_by(UserWord.id)
        )
    else:
        query = select(word_model.id).where(word_model.added_by_user_id.is_(None)).order_by(word_model.id)
    return list((await session.execute(query)).scalars().all())


def lesson_count(total_words: int) -> int:
    return -(-total_words // LESSON_SIZE)


def lesson_slice(word_ids: list[int], lesson: int) -> list[int]:
    return word_ids[(lesson - 1) * LESSON_SIZE : lesson * LESSON_SIZE] if lesson >= 1 else []


def test_slice(word_ids: list[int], test: int) -> list[int]:
    size = LESSON_SIZE * LESSONS_PER_TEST
    return word_ids[(test - 1) * size : test * size] if test >= 1 else []


async def load_card_words(session: AsyncSession, user_id: int, word_ids: list[int], lang: str = "en") -> list[dict]:
    """Words in word_ids order; the user's personal translation takes priority."""
    if not word_ids:
        return []
    word_model = catalog_model(lang)
    rows = (
        await session.execute(
            select(word_model, UserWord)
            .outerjoin(UserWord, and_(UserWord.word_id == word_model.id, UserWord.user_id == user_id))
            .where(
                word_model.id.in_(word_ids),
                _visible_word_for(user_id, word_model),
            )
        )
    ).all()
    by_id = {
        word.id: {
            "id": word.id,
            "term": word.word,
            "tr": display_translation(word, link),
            "ipa": word.transcription,
            "ex": word.example,
            "ex_tr": word.example_translation,
        }
        for word, link in rows
    }
    return [by_id[i] for i in word_ids if i in by_id]


async def random_translations(session: AsyncSession, exclude_ids: list[int], limit: int, lang: str = "en") -> list[str]:
    word_model = catalog_model(lang)
    rows = await session.execute(
        select(word_model.translation)
        .where(word_model.added_by_user_id.is_(None), word_model.id.not_in(exclude_ids or [0]))
        .order_by(func.rand())
        .limit(limit)
    )
    return list(rows.scalars().all())


async def progress_map(session: AsyncSession, user_id: int, course: str) -> dict[tuple[int, int], CardProgress]:
    rows = await session.execute(
        select(CardProgress).where(CardProgress.user_id == user_id, CardProgress.course == course)
    )
    return {(p.lesson, p.stage): p for p in rows.scalars().all()}


async def save_result(
    session: AsyncSession,
    user_id: int,
    course: str,
    lesson: int,
    stage: int,
    score: int,
    total: int,
    *,
    completed: bool = True,
) -> None:
    """Saves stage progress. completed=False — partial (left mid-stage)."""
    row = (
        await session.execute(
            select(CardProgress).where(
                CardProgress.user_id == user_id,
                CardProgress.course == course,
                CardProgress.lesson == lesson,
                CardProgress.stage == stage,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = CardProgress(
            user_id=user_id, course=course, lesson=lesson, stage=stage, score=0, total=total, completed=False
        )
        session.add(row)
    row.total = total
    row.updated_at = utcnow()
    if completed:
        row.score = max(row.score or 0, score)
        row.completed = True
    elif not row.completed:
        # do not overwrite an already completed stage with a partial result
        row.score = max(row.score or 0, score)
    await session.commit()


async def lesson_completed(session: AsyncSession, user_id: int, course: str, lesson: int) -> bool:
    count = (
        await session.execute(
            select(func.count()).select_from(CardProgress).where(
                CardProgress.user_id == user_id,
                CardProgress.course == course,
                CardProgress.lesson == lesson,
                CardProgress.stage.between(1, 6),
                CardProgress.completed.is_(True),
            )
        )
    ).scalar_one()
    return count >= 6


async def set_word_status(session: AsyncSession, user_id: int, word_ids: list[int], status: str, lang: str = "en") -> None:
    if not word_ids:
        return
    word_model = catalog_model(lang)
    visible_ids = set(
        (
            await session.execute(
                select(word_model.id).where(
                    word_model.id.in_(word_ids),
                    _visible_word_for(user_id, word_model),
                )
            )
        ).scalars()
    )
    word_ids = [word_id for word_id in word_ids if word_id in visible_ids]
    if not word_ids:
        return
    existing = {
        s.word_id: s
        for s in (
            await session.execute(
                select(WordStatus).where(WordStatus.user_id == user_id, WordStatus.word_id.in_(word_ids))
            )
        ).scalars()
    }
    for word_id in word_ids:
        row = existing.get(word_id)
        if row is None:
            session.add(WordStatus(user_id=user_id, word_id=word_id, status=status, updated_at=utcnow()))
        elif not (row.status == "known" and status == "learned"):
            row.status = status
            row.updated_at = utcnow()
    await session.commit()


async def learned_count(session: AsyncSession, user_id: int, lang: str = "en") -> int:
    word_model = catalog_model(lang)
    return int(
        (
            await session.execute(
                select(func.count())
                .select_from(WordStatus)
                .join(word_model, WordStatus.word_id == word_model.id)
                .where(
                    WordStatus.user_id == user_id,
                    _visible_word_for(user_id, word_model),
                )
            )
        ).scalar_one()
    )


async def save_example(
    session: AsyncSession, word_id: int, sentence: str, translation: str | None, lang: str = "en"
) -> None:
    """The English example is shared by all catalogs; the translation goes to the `lang` catalog only."""
    target = catalog_lang(lang)
    for code, model in CATALOG_MODELS.items():
        word = await session.get(model, word_id)
        if word is None:
            continue
        if not word.example:
            word.example, word.example_translation = sentence, None
        if code == target and word.example == sentence:
            word.example_translation = translation
    await session.commit()
