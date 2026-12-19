"""Dictionary: one English term per words.id, glossed in three catalogs.

words (ru), words_cn (zh) and words_vi (vi) share the id and the English term; each row holds
the gloss and the example translation in its own language. A gloss equal to the term is a
placeholder that is replaced by a machine translation the first time the word is opened.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TypeAlias

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy import delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from bot.i18n import normalize_lang
from bot.models import (
    GeneratedSentence,
    UserWord,
    Word,
    WordCategory,
    WordCn,
    WordGeneral,
    WordGeneralCn,
    WordGeneralVi,
    WordVi,
)
from bot.services import translator

logger = logging.getLogger(__name__)

PAGE_SIZE = 10

# a = shared catalog, m = my list, f = favorites
LIST_KINDS = ("a", "m", "f")

CatalogWord: TypeAlias = type[Word] | type[WordCn] | type[WordVi]
GeneralWord: TypeAlias = type[WordGeneral] | type[WordGeneralCn] | type[WordGeneralVi]

CATALOG_MODELS: dict[str, CatalogWord] = {"ru": Word, "zh": WordCn, "vi": WordVi}
GENERAL_CATALOG_MODELS: dict[str, GeneralWord] = {
    "ru": WordGeneral,
    "zh": WordGeneralCn,
    "vi": WordGeneralVi,
}
_MODEL_LANG = {model: code for code, model in CATALOG_MODELS.items()}
_MODEL_LANG.update({model: code for code, model in GENERAL_CATALOG_MODELS.items()})

# (catalog, word id) whose placeholder could not be translated in this process
_heal_failed: set[tuple[str, int]] = set()


def catalog_lang(lang: str | None) -> str:
    """Language used for dictionary glosses. English is UI-only and uses Russian content."""
    lang = normalize_lang(lang)
    return lang if lang in CATALOG_MODELS else "ru"


def catalog_model(lang: str | None) -> CatalogWord:
    return CATALOG_MODELS[catalog_lang(lang)]


def general_catalog_model(lang: str | None) -> GeneralWord:
    return GENERAL_CATALOG_MODELS[catalog_lang(lang)]


def is_placeholder(word: Word | WordCn | WordVi | WordGeneral | WordGeneralCn | WordGeneralVi) -> bool:
    return not word.translation or word.translation.strip().casefold() == word.word.strip().casefold()


def display_translation(word: Word | WordCn | WordVi, link: UserWord | None) -> str:
    """The user's own translation wins, but only for the catalog language it was written in."""
    if link is not None and link.translation and link.translation_lang == _MODEL_LANG[type(word)]:
        return link.translation
    return word.translation


def catalog_table(lang: str | None) -> str:
    return catalog_model(lang).__tablename__


@dataclass(frozen=True)
class WordView:
    id: int
    term: str
    translation: str
    transcription: str | None
    in_list: bool
    is_own: bool
    is_favorite: bool
    example: str | None = None
    example_translation: str | None = None


def _gloss_from_example(term: str, example_tr: str | None) -> str | None:
    """Pull a short gloss from curated examples like 'Term — definition…'."""
    if not example_tr:
        return None
    text = " ".join(example_tr.split())
    for sep in (" — ", " – ", " - "):
        if sep not in text:
            continue
        left, right = text.split(sep, 1)
        if left.strip().casefold() != term.strip().casefold():
            continue
        gloss = right.strip()
        for ender in (". ", "; ", "!"):
            idx = gloss.find(ender)
            if idx > 0:
                gloss = gloss[:idx]
                break
        gloss = gloss.strip(" .")
        if gloss and gloss.casefold() != term.casefold() and len(gloss) <= 255:
            return gloss
    return None


def _view(word: Word | WordCn | WordVi, link: UserWord | None) -> WordView:
    return WordView(
        id=word.id,
        term=word.word,
        translation=display_translation(word, link),
        transcription=word.transcription,
        in_list=link is not None,
        is_own=link is not None and link.source == "own",
        is_favorite=link is not None and bool(link.is_favorite),
        example=word.example,
        example_translation=word.example_translation,
    )


def _link_of(user_id: int, word_model: CatalogWord):
    return and_(UserWord.word_id == word_model.id, UserWord.user_id == user_id)


def _visible_word_for(user_id: int, word_model: CatalogWord):
    return or_(word_model.added_by_user_id.is_(None), word_model.added_by_user_id == user_id)


async def get_link(session: AsyncSession, user_id: int, word_id: int) -> UserWord | None:
    result = await session.execute(
        select(UserWord).where(UserWord.user_id == user_id, UserWord.word_id == word_id)
    )
    return result.scalar_one_or_none()


async def get_word_view(session: AsyncSession, user_id: int, word_id: int, lang: str = "en") -> WordView | None:
    """A word available to the user: from the shared catalog or their list."""
    word_model = catalog_model(lang)
    row = (
        await session.execute(
            select(word_model, UserWord).outerjoin(UserWord, _link_of(user_id, word_model)).where(word_model.id == word_id)
        )
    ).first()
    if row is None:
        return None
    word, link = row
    if word.added_by_user_id is not None and word.added_by_user_id != user_id:
        return None
    await _heal_placeholder(session, word)
    return _view(word, link)


async def _heal_placeholder(session: AsyncSession, word: Word | WordCn | WordVi) -> None:
    code = _MODEL_LANG[type(word)]
    if not is_placeholder(word) or (code, word.id) in _heal_failed:
        return
    gloss = _gloss_from_example(word.word, word.example_translation)
    if gloss is None:
        gloss = await translator.translate_term(word.word, code)
    if gloss is None or gloss.strip().casefold() == word.word.strip().casefold():
        _heal_failed.add((code, word.id))
        return
    word.translation = gloss[:255]
    await session.commit()
    logger.info("filled %s gloss for %r: %r", code, word.word, gloss)


async def find_word_by_term(session: AsyncSession, user_id: int, term: str, lang: str = "en") -> Word | WordCn | WordVi | None:
    word_model = catalog_model(lang)
    result = await session.execute(
        select(word_model)
        .where(func.lower(word_model.word) == term.lower(), _visible_word_for(user_id, word_model))
        .order_by(word_model.added_by_user_id.is_(None).desc(), word_model.id)
        .limit(1)
    )
    return result.scalar_one_or_none()


async def list_page(
    session: AsyncSession, user_id: int, kind: str, page: int, lang: str = "en"
) -> tuple[list[WordView], int, int]:
    """Returns (words on the page, total count, actual page)."""
    word_model = catalog_model(lang)
    if kind == "a":
        condition = word_model.added_by_user_id.is_(None)
        count_query = select(func.count()).select_from(word_model).where(condition)
        query = (
            select(word_model, UserWord)
            .outerjoin(UserWord, _link_of(user_id, word_model))
            .where(condition)
            .order_by(word_model.word, word_model.id)
        )
    else:
        count_query = (
            select(func.count())
            .select_from(UserWord)
            .join(word_model, UserWord.word_id == word_model.id)
            .where(UserWord.user_id == user_id, _visible_word_for(user_id, word_model))
        )
        query = (
            select(word_model, UserWord)
            .join(UserWord, _link_of(user_id, word_model))
            .where(_visible_word_for(user_id, word_model))
        )
        if kind == "f":
            count_query = count_query.where(UserWord.is_favorite.is_(True))
            query = query.where(UserWord.is_favorite.is_(True)).order_by(word_model.word, word_model.id)
        else:
            query = query.order_by(UserWord.id.desc())

    total = int((await session.execute(count_query)).scalar_one())
    pages = max(1, -(-total // PAGE_SIZE))
    page = min(max(page, 0), pages - 1)
    rows = (await session.execute(query.offset(page * PAGE_SIZE).limit(PAGE_SIZE))).all()
    return [_view(word, link) for word, link in rows], total, page


async def add_to_list(
    session: AsyncSession, user_id: int, word_id: int, source: str = "catalog", lang: str = "en"
) -> UserWord | None:
    word_model = catalog_model(lang)
    word = await session.get(word_model, word_id)
    if word is None or (word.added_by_user_id is not None and word.added_by_user_id != user_id):
        return None
    link = await get_link(session, user_id, word_id)
    if link is None:
        link = UserWord(user_id=user_id, word_id=word_id, source=source, is_favorite=False)
        session.add(link)
        await session.commit()
    return link


async def get_category_by_slug(session: AsyncSession, slug: str) -> WordCategory | None:
    return (
        await session.execute(select(WordCategory).where(WordCategory.slug == slug))
    ).scalar_one_or_none()


async def default_category_id(session: AsyncSession) -> int:
    row = await get_category_by_slug(session, "other")
    if row is not None:
        return row.id
    first = (await session.execute(select(WordCategory).order_by(WordCategory.id).limit(1))).scalar_one_or_none()
    return first.id if first else 1


async def create_own_word(
    session: AsyncSession,
    *,
    user_id: int,
    term: str,
    translation: str,
    transcription: str | None,
    lang: str = "en",
    glosses: dict[str, str | None] | None = None,
    category_id: int | None = None,
) -> Word:
    """Adds a personal word to all three catalogs. `translation` is the gloss in the user's
    catalog language; `glosses` holds the other languages (missing ones become placeholders)."""
    glosses = {**(glosses or {}), catalog_lang(lang): translation}
    if category_id is None:
        category_id = await default_category_id(session)
    rows = {
        code: model(
            word=term,
            translation=(glosses.get(code) or term)[:255],
            transcription=transcription,
            added_by_user_id=user_id,
            used=False,
            **({"category_id": category_id} if code == "ru" else {}),
        )
        for code, model in CATALOG_MODELS.items()
    }
    word = rows["ru"]
    session.add(word)
    await session.flush()
    for code in ("zh", "vi"):
        rows[code].id = word.id
        session.add(rows[code])
    session.add(UserWord(user_id=user_id, word_id=word.id, source="own", is_favorite=False))
    await session.commit()
    return word


async def set_word_category(session: AsyncSession, word_id: int, category_id: int) -> bool:
    word = await session.get(Word, word_id)
    if word is None:
        return False
    word.category_id = category_id
    await session.commit()
    return True


async def list_categories(session: AsyncSession) -> list[WordCategory]:
    return list(
        (
            await session.execute(select(WordCategory).order_by(WordCategory.sort_order, WordCategory.id))
        ).scalars().all()
    )


async def set_transcription(session: AsyncSession, word_id: int, transcription: str, lang: str = "en") -> None:
    changed = False
    for model in CATALOG_MODELS.values():
        word = await session.get(model, word_id)
        if word is not None and not word.transcription:
            word.transcription = transcription
            changed = True
    if changed:
        await session.commit()


async def set_personal_translation(
    session: AsyncSession, user_id: int, word_id: int, translation: str, lang: str = "en"
) -> None:
    word_model = catalog_model(lang)
    if await get_word_view(session, user_id, word_id, lang) is None:
        return
    link = await get_link(session, user_id, word_id)
    if link is None:
        link = UserWord(user_id=user_id, word_id=word_id, source="catalog", is_favorite=False)
        session.add(link)
    link.translation = translation
    link.translation_lang = catalog_lang(lang)
    word = await session.get(word_model, word_id)
    if word is not None and word.added_by_user_id == user_id:
        word.translation = translation
    await session.commit()


async def toggle_favorite(session: AsyncSession, user_id: int, word_id: int, lang: str = "en") -> bool:
    if await get_word_view(session, user_id, word_id, lang) is None:
        return False
    link = await get_link(session, user_id, word_id)
    if link is None:
        link = UserWord(user_id=user_id, word_id=word_id, source="catalog", is_favorite=False)
        session.add(link)
    link.is_favorite = not link.is_favorite
    await session.commit()
    return link.is_favorite


async def remove_from_list(session: AsyncSession, user_id: int, word_id: int, lang: str = "en") -> bool:
    """Removes the word from the list. A personal word unused by anyone else is deleted entirely."""
    link = await get_link(session, user_id, word_id)
    if link is None:
        return False
    await session.delete(link)
    await session.flush()

    word = await session.get(Word, word_id)
    if word is not None and word.added_by_user_id == user_id:
        remaining = (
            await session.execute(
                select(func.count()).select_from(UserWord).where(UserWord.word_id == word_id)
            )
        ).scalar_one()
        if remaining == 0:
            for model in (WordCn, WordVi, Word):
                await session.execute(sql_delete(model).where(model.id == word_id))
    await session.commit()
    return True


async def user_stats(session: AsyncSession, user_id: int, lang: str = "en") -> tuple[int, int, int]:
    """(total in list, added personally, in favorites)."""
    word_model = catalog_model(lang)
    row = (
        await session.execute(
            select(
                func.count(UserWord.id),
                func.coalesce(func.sum(case((UserWord.source == "own", 1), else_=0)), 0),
                func.coalesce(func.sum(case((UserWord.is_favorite.is_(True), 1), else_=0)), 0),
            )
            .join(word_model, UserWord.word_id == word_model.id)
            .where(UserWord.user_id == user_id, _visible_word_for(user_id, word_model))
        )
    ).one()
    return int(row[0]), int(row[1]), int(row[2])


async def save_sentence(
    session: AsyncSession,
    *,
    user_id: int,
    word_id: int,
    topic: str,
    sentence: str,
    translation: str | None,
) -> GeneratedSentence:
    row = GeneratedSentence(
        user_id=user_id,
        word_id=word_id,
        topic=topic[:128],
        sentence=sentence,
        translation=translation,
    )
    session.add(row)
    await session.commit()
    return row


async def get_sentence(session: AsyncSession, user_id: int, sentence_id: int) -> GeneratedSentence | None:
    result = await session.execute(
        select(GeneratedSentence).where(
            GeneratedSentence.id == sentence_id,
            GeneratedSentence.user_id == user_id,
        )
    )
    return result.scalar_one_or_none()
