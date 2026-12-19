"""Courses and lessons for Cards mode (general / my / folder / category)."""

from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.models import (
    CardProgress,
    FolderWord,
    TopicText,
    UserWord,
    Word,
    WordCategory,
    WordStatus,
)
from bot.services.textutil import utcnow
from bot.services.words import (
    CATALOG_MODELS,
    GENERAL_CATALOG_MODELS,
    catalog_lang,
    catalog_model,
    display_translation,
    general_catalog_model,
)

LESSON_SIZE = 10
LESSONS_PER_TEST = 4
TEST_SIZE = 10
TEST_STAGE = 7

SOURCE_GENERAL = "general"
SOURCE_MY = "my"
SOURCE_FOLDER = "folder"
SOURCE_CATEGORY = "category"

# User-facing tabs (folders appear under "my")
USER_SOURCES = (SOURCE_GENERAL, SOURCE_MY)

FILTERS = ("all", "new", "learned", "known")
SORTS = ("id", "alpha", "date", "progress")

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

# Legacy alias used by older callbacks / docs
COURSES = {
    SOURCE_GENERAL: "Общий",
    SOURCE_MY: "Мои слова",
    "main": "Общий",  # legacy → general
}


def encode_source(source_type: str, source_id: int = 0) -> str:
    if source_type == SOURCE_FOLDER:
        return f"f{int(source_id)}"
    if source_type == SOURCE_CATEGORY:
        return f"c{int(source_id)}"
    if source_type in ("main", SOURCE_GENERAL):
        return SOURCE_GENERAL
    if source_type == SOURCE_MY:
        return SOURCE_MY
    return SOURCE_GENERAL


def parse_source(key: str) -> tuple[str, int]:
    if not key:
        return SOURCE_GENERAL, 0
    if key in ("main", SOURCE_GENERAL):
        return SOURCE_GENERAL, 0
    if key == SOURCE_MY:
        return SOURCE_MY, 0
    if key.startswith("f") and key[1:].isdigit():
        return SOURCE_FOLDER, int(key[1:])
    if key.startswith("c") and key[1:].isdigit():
        return SOURCE_CATEGORY, int(key[1:])
    return SOURCE_GENERAL, 0


def catalog_kind_for(source_type: str) -> str:
    return "general" if source_type == SOURCE_GENERAL else "words"


def _visible_word_for(user_id: int, word_model):
    return or_(word_model.added_by_user_id.is_(None), word_model.added_by_user_id == user_id)


async def source_word_ids(
    session: AsyncSession,
    user_id: int,
    source_type: str,
    source_id: int = 0,
    lang: str = "en",
    *,
    status_filter: str = "all",
    sort: str = "id",
) -> list[int]:
    """Ordered word ids for a cards source, with optional status filter and sort."""
    source_type, source_id = parse_source(encode_source(source_type, source_id))
    status_filter = status_filter if status_filter in FILTERS else "all"
    sort = sort if sort in SORTS else "id"

    if source_type == SOURCE_GENERAL:
        word_model = general_catalog_model(lang)
        catalog = "general"
        # (id, term, created_proxy)
        base = select(word_model.id, word_model.word, word_model.id.label("ord")).order_by(word_model.id)
        rows = list((await session.execute(base)).all())
        ids = [r[0] for r in rows]
        meta = {r[0]: (r[1], r[2]) for r in rows}
    elif source_type == SOURCE_FOLDER:
        from bot.services.folders import get_folder

        if await get_folder(session, user_id, source_id) is None:
            return []
        word_model = catalog_model(lang)
        catalog = "words"
        q = (
            select(FolderWord.word_id, word_model.word, FolderWord.id)
            .join(word_model, FolderWord.word_id == word_model.id)
            .where(FolderWord.folder_id == source_id, _visible_word_for(user_id, word_model))
            .order_by(FolderWord.id)
        )
        rows = list((await session.execute(q)).all())
        ids = [r[0] for r in rows]
        meta = {r[0]: (r[1], r[2]) for r in rows}
    elif source_type == SOURCE_CATEGORY:
        word_model = catalog_model(lang)
        catalog = "words"
        # category_id lives on Word only; for ru/en catalog_model is Word itself —
        # joining Word→Word is ambiguous, so skip the join in that case.
        if word_model is Word:
            q = (
                select(Word.id, Word.word, Word.id)
                .where(Word.category_id == source_id, _visible_word_for(user_id, Word))
                .order_by(Word.id)
            )
        else:
            q = (
                select(Word.id, word_model.word, Word.id)
                .select_from(Word)
                .join(word_model, Word.id == word_model.id)
                .where(Word.category_id == source_id, _visible_word_for(user_id, word_model))
                .order_by(Word.id)
            )
        rows = list((await session.execute(q)).all())
        ids = [r[0] for r in rows]
        meta = {r[0]: (r[1], r[2]) for r in rows}
    else:  # my
        word_model = catalog_model(lang)
        catalog = "words"
        q = (
            select(UserWord.word_id, word_model.word, UserWord.id)
            .join(word_model, UserWord.word_id == word_model.id)
            .where(UserWord.user_id == user_id, _visible_word_for(user_id, word_model))
            .order_by(UserWord.id)
        )
        rows = list((await session.execute(q)).all())
        ids = [r[0] for r in rows]
        meta = {r[0]: (r[1], r[2]) for r in rows}

    if not ids:
        return []

    # status map for this catalog
    status_rows = (
        await session.execute(
            select(WordStatus.word_id, WordStatus.status).where(
                WordStatus.user_id == user_id,
                WordStatus.catalog == catalog,
                WordStatus.word_id.in_(ids),
            )
        )
    ).all()
    status_map = {wid: st for wid, st in status_rows}

    if status_filter == "new":
        ids = [i for i in ids if i not in status_map]
    elif status_filter == "learned":
        ids = [i for i in ids if status_map.get(i) == "learned"]
    elif status_filter == "known":
        ids = [i for i in ids if status_map.get(i) == "known"]

    if sort == "alpha":
        ids.sort(key=lambda i: (meta.get(i, ("", 0))[0] or "").casefold())
    elif sort == "date":
        # higher ord = newer for my/folder; for general ord==id
        ids.sort(key=lambda i: meta.get(i, ("", 0))[1], reverse=True)
    elif sort == "progress":
        rank = {"known": 0, "learned": 1}
        ids.sort(
            key=lambda i: (
                rank.get(status_map.get(i, ""), 2),
                (meta.get(i, ("", 0))[0] or "").casefold(),
            )
        )
    # sort == "id": keep natural order already in ids

    return ids


async def course_word_ids(session: AsyncSession, user_id: int, course: str, lang: str = "en") -> list[int]:
    """Backward-compatible wrapper: course key → source_word_ids."""
    source_type, source_id = parse_source(course)
    return await source_word_ids(session, user_id, source_type, source_id, lang)


def lesson_count(total_words: int) -> int:
    return -(-total_words // LESSON_SIZE)


def lesson_slice(word_ids: list[int], lesson: int) -> list[int]:
    return word_ids[(lesson - 1) * LESSON_SIZE : lesson * LESSON_SIZE] if lesson >= 1 else []


def test_slice(word_ids: list[int], test: int) -> list[int]:
    size = LESSON_SIZE * LESSONS_PER_TEST
    return word_ids[(test - 1) * size : test * size] if test >= 1 else []


async def load_card_words(
    session: AsyncSession,
    user_id: int,
    word_ids: list[int],
    lang: str = "en",
    *,
    source_type: str = SOURCE_MY,
) -> list[dict]:
    """Words in word_ids order; personal translation applies to the words catalog only."""
    if not word_ids:
        return []
    if source_type == SOURCE_GENERAL:
        word_model = general_catalog_model(lang)
        rows = (
            await session.execute(select(word_model).where(word_model.id.in_(word_ids)))
        ).scalars().all()
        by_id = {
            word.id: {
                "id": word.id,
                "term": word.word,
                "tr": word.translation,
                "ipa": word.transcription,
                "ex": word.example,
                "ex_tr": word.example_translation,
                "catalog": "general",
            }
            for word in rows
        }
        return [by_id[i] for i in word_ids if i in by_id]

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
            "catalog": "words",
        }
        for word, link in rows
    }
    return [by_id[i] for i in word_ids if i in by_id]


async def random_translations(
    session: AsyncSession,
    exclude_ids: list[int],
    limit: int,
    lang: str = "en",
    *,
    source_type: str = SOURCE_GENERAL,
) -> list[str]:
    if source_type == SOURCE_GENERAL:
        word_model = general_catalog_model(lang)
        rows = await session.execute(
            select(word_model.translation)
            .where(word_model.id.not_in(exclude_ids or [0]))
            .order_by(func.rand())
            .limit(limit)
        )
    else:
        word_model = catalog_model(lang)
        rows = await session.execute(
            select(word_model.translation)
            .where(word_model.added_by_user_id.is_(None), word_model.id.not_in(exclude_ids or [0]))
            .order_by(func.rand())
            .limit(limit)
        )
    return list(rows.scalars().all())


async def progress_map(
    session: AsyncSession, user_id: int, source_type: str, source_id: int = 0
) -> dict[tuple[int, int], CardProgress]:
    source_type, source_id = parse_source(encode_source(source_type, source_id))
    rows = await session.execute(
        select(CardProgress).where(
            CardProgress.user_id == user_id,
            CardProgress.source_type == source_type,
            CardProgress.source_id == source_id,
        )
    )
    return {(p.lesson, p.stage): p for p in rows.scalars().all()}


async def save_result(
    session: AsyncSession,
    user_id: int,
    source_type: str,
    source_id: int,
    lesson: int,
    stage: int,
    score: int,
    total: int,
    *,
    completed: bool = True,
) -> None:
    """Saves stage progress. completed=False — partial (left mid-stage)."""
    source_type, source_id = parse_source(encode_source(source_type, source_id))
    row = (
        await session.execute(
            select(CardProgress).where(
                CardProgress.user_id == user_id,
                CardProgress.source_type == source_type,
                CardProgress.source_id == source_id,
                CardProgress.lesson == lesson,
                CardProgress.stage == stage,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = CardProgress(
            user_id=user_id,
            source_type=source_type,
            source_id=source_id,
            course=encode_source(source_type, source_id),
            lesson=lesson,
            stage=stage,
            score=0,
            total=total,
            completed=False,
        )
        session.add(row)
    row.total = total
    row.updated_at = utcnow()
    if completed:
        row.score = max(row.score or 0, score)
        row.completed = True
    elif not row.completed:
        row.score = max(row.score or 0, score)
    await session.commit()


async def lesson_completed(
    session: AsyncSession, user_id: int, source_type: str, source_id: int, lesson: int
) -> bool:
    source_type, source_id = parse_source(encode_source(source_type, source_id))
    count = (
        await session.execute(
            select(func.count())
            .select_from(CardProgress)
            .where(
                CardProgress.user_id == user_id,
                CardProgress.source_type == source_type,
                CardProgress.source_id == source_id,
                CardProgress.lesson == lesson,
                CardProgress.stage.between(1, 6),
                CardProgress.completed.is_(True),
            )
        )
    ).scalar_one()
    return count >= 6


async def set_word_status(
    session: AsyncSession,
    user_id: int,
    word_ids: list[int],
    status: str,
    lang: str = "en",
    *,
    catalog: str = "words",
) -> None:
    if not word_ids:
        return
    if catalog == "general":
        word_model = general_catalog_model(lang)
        visible_ids = set(
            (await session.execute(select(word_model.id).where(word_model.id.in_(word_ids)))).scalars()
        )
    else:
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
                select(WordStatus).where(
                    WordStatus.user_id == user_id,
                    WordStatus.catalog == catalog,
                    WordStatus.word_id.in_(word_ids),
                )
            )
        ).scalars()
    }
    for word_id in word_ids:
        row = existing.get(word_id)
        if row is None:
            session.add(
                WordStatus(
                    user_id=user_id,
                    catalog=catalog,
                    word_id=word_id,
                    status=status,
                    updated_at=utcnow(),
                )
            )
        elif not (row.status == "known" and status == "learned"):
            row.status = status
            row.updated_at = utcnow()
    await session.commit()


async def learned_count(session: AsyncSession, user_id: int, lang: str = "en") -> int:
    """Total learned/known across both catalogs (level badge)."""
    word_model = catalog_model(lang)
    gen_model = general_catalog_model(lang)
    words_cnt = int(
        (
            await session.execute(
                select(func.count())
                .select_from(WordStatus)
                .join(word_model, WordStatus.word_id == word_model.id)
                .where(
                    WordStatus.user_id == user_id,
                    WordStatus.catalog == "words",
                    _visible_word_for(user_id, word_model),
                )
            )
        ).scalar_one()
    )
    general_cnt = int(
        (
            await session.execute(
                select(func.count())
                .select_from(WordStatus)
                .join(gen_model, WordStatus.word_id == gen_model.id)
                .where(WordStatus.user_id == user_id, WordStatus.catalog == "general")
            )
        ).scalar_one()
    )
    return words_cnt + general_cnt


async def save_example(
    session: AsyncSession,
    word_id: int,
    sentence: str,
    translation: str | None,
    lang: str = "en",
    *,
    catalog: str = "words",
) -> None:
    """The English example is shared by all language mirrors; translation goes to `lang` only."""
    target = catalog_lang(lang)
    models = GENERAL_CATALOG_MODELS if catalog == "general" else CATALOG_MODELS
    for code, model in models.items():
        word = await session.get(model, word_id)
        if word is None:
            continue
        if not word.example:
            word.example, word.example_translation = sentence, None
        if code == target and word.example == sentence:
            word.example_translation = translation
    await session.commit()


async def get_or_create_topic_text(
    session: AsyncSession,
    *,
    user_id: int,
    source_type: str,
    source_id: int,
    kind: str,
    ref: int,
    lang: str,
    words: list[dict],
    generator,
) -> TopicText:
    """Return cached reading text or generate via `generator(terms) -> (text, translation)`."""
    source_type, source_id = parse_source(encode_source(source_type, source_id))
    row = (
        await session.execute(
            select(TopicText).where(
                TopicText.user_id == user_id,
                TopicText.source_type == source_type,
                TopicText.source_id == source_id,
                TopicText.kind == kind,
                TopicText.ref == ref,
                TopicText.lang == lang,
            )
        )
    ).scalar_one_or_none()
    if row is not None:
        return row
    terms = [w["term"] for w in words]
    text, translation = await generator(terms)
    row = TopicText(
        user_id=user_id,
        source_type=source_type,
        source_id=source_id,
        kind=kind,
        ref=ref,
        lang=lang,
        text=text or "",
        translation=translation,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def list_it_categories(session: AsyncSession) -> list[WordCategory]:
    rows = await session.execute(
        select(WordCategory)
        .where(WordCategory.scope.in_(("it", "general", "other")))
        .order_by(WordCategory.sort_order, WordCategory.id)
    )
    return list(rows.scalars().all())


async def category_word_count(session: AsyncSession, category_id: int) -> int:
    return int(
        (
            await session.execute(
                select(func.count()).select_from(Word).where(Word.category_id == category_id)
            )
        ).scalar_one()
    )
