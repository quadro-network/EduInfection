"""Play Cards mode: course → lesson → 6 stages + mini-tests.

Game state lives in FSM (key "g"). Each new question replaces the previous
scoreboard. Voice is on-demand via 🔊 (shared assets, no auto-TTS on card show).
"""

from __future__ import annotations

import asyncio
import random
import re
from collections import defaultdict

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot.filters import HasAccess
from bot.handlers.common import show
from bot.i18n import lang_of, t
from bot.keyboards.common import cancel_keyboard
from bot.models import User
from bot.services import cards as svc
from bot.services import llm, translator
from bot.services.audio import send_card_voice
from bot.services.textutil import collapse_spaces, h, translation_ok
from bot.services.voice import edge_voice
from bot.services.words import add_to_list, catalog_lang
from bot.states import AddWord, Cards, FolderCreate, FolderRename

router = Router(name="cards")
router.message.filter(HasAccess())
router.callback_query.filter(HasAccess())

TEST = svc.TEST_STAGE
ENTRIES_PER_PAGE = 10
MAX_TILES = 24
TILES_PER_ROW = 6
SOUND_STAGES = {1, 2, 4, 5, 6, TEST}

_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])


def _cut(text: str, limit: int = 28) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _bar(done: int, total: int) -> str:
    filled = round(10 * done / total) if total else 0
    return "▰" * filled + "▱" * (10 - filled)


def _stars(score: int, total: int) -> int:
    ratio = score / total if total else 0
    return 3 if ratio >= 0.9 else 2 if ratio >= 0.7 else 1 if ratio >= 0.5 else 0


def _norm(text: str) -> str:
    return collapse_spaces(text).lower()


def _stage_name(lang: str, stage: int) -> str:
    return t(lang, f"cards.stage.{stage}") if stage else ""


def _parse_nav(parts: list[str], *, min_len: int) -> tuple[str, int, str, str] | None:
    """Parse src + trailing filt/sort from callback parts after the prefix."""
    if len(parts) < min_len:
        return None
    src = parts[1]
    try:
        svc.parse_source(src)
    except Exception:
        return None
    # legacy: cc:src:page  OR  cc:src:page:filt:sort
    filt, sort = "all", "id"
    if len(parts) >= min_len + 2:
        filt = parts[min_len] if parts[min_len] in svc.FILTERS else "all"
        sort = parts[min_len + 1] if parts[min_len + 1] in svc.SORTS else "id"
    return src, filt, sort, parts[2] if len(parts) > 2 else "0"


def _nav(src: str, page: int, filt: str = "all", sort: str = "id") -> str:
    return f"cc:{src}:{page}:{filt}:{sort}"


def _lesson_nav(src: str, lesson: int, filt: str = "all", sort: str = "id") -> str:
    return f"cl:{src}:{lesson}:{filt}:{sort}"


def _stage_nav(src: str, lesson: int, stage: int, filt: str = "all", sort: str = "id") -> str:
    return f"cs:{src}:{lesson}:{stage}:{filt}:{sort}"


def _test_nav(src: str, test: int, filt: str = "all", sort: str = "id") -> str:
    return f"ct:{src}:{test}:{filt}:{sort}"


async def _source_title(session: AsyncSession, user_id: int, src: str, lang: str) -> str:
    source_type, source_id = svc.parse_source(src)
    if source_type == svc.SOURCE_GENERAL:
        return t(lang, "cards.course.general")
    if source_type == svc.SOURCE_MY:
        return t(lang, "cards.course.my")
    if source_type == svc.SOURCE_FOLDER:
        from bot.services.folders import get_folder

        folder = await get_folder(session, user_id, source_id)
        title = folder.title if folder else f"#{source_id}"
        return t(lang, "cards.course.folder", title=title)
    if source_type == svc.SOURCE_CATEGORY:
        from bot.models import WordCategory

        cat = await session.get(WordCategory, source_id)
        name = (cat.name_ru if lang == "ru" else (cat.name_en if cat else "")) if cat else f"#{source_id}"
        return t(lang, "cards.course.category", title=name)
    return t(lang, "cards.course.general")


# --- course and lesson screen -----------------------------------------------


def _entries(lessons: int) -> list[tuple[str, int]]:
    entries: list[tuple[str, int]] = []
    for lesson in range(1, lessons + 1):
        entries.append(("L", lesson))
        if lesson % svc.LESSONS_PER_TEST == 0:
            entries.append(("T", lesson // svc.LESSONS_PER_TEST))
    return entries


def _page_of(lesson: int) -> int:
    return ((lesson - 1) + (lesson - 1) // svc.LESSONS_PER_TEST) // ENTRIES_PER_PAGE


async def render_course(
    session: AsyncSession,
    user_id: int,
    course: str,
    page: int,
    lang: str = "en",
    *,
    status_filter: str = "all",
    sort: str = "id",
    is_admin: bool = False,
) -> tuple[str, InlineKeyboardMarkup]:
    src = svc.encode_source(*svc.parse_source(course))
    source_type, source_id = svc.parse_source(src)
    status_filter = status_filter if status_filter in svc.FILTERS else "all"
    sort = sort if sort in svc.SORTS else "id"

    word_ids = await svc.source_word_ids(
        session, user_id, source_type, source_id, lang, status_filter=status_filter, sort=sort
    )
    lessons = svc.lesson_count(len(word_ids))
    progress = await svc.progress_map(session, user_id, source_type, source_id)
    learned = await svc.learned_count(session, user_id, lang)
    level = min(100, 1 + learned // 10)
    title = await _source_title(session, user_id, src, lang)

    text = f"{t(lang, 'cards.level', level=level, learned=learned)}\n\n<b>{title}</b>"
    text += f"\n{t(lang, 'cards.filter_line', filter=t(lang, f'cards.filter.{status_filter}'), sort=t(lang, f'cards.sort.{sort}'))}"

    # tabs: General | My words
    tab_general = ("● " if source_type == svc.SOURCE_GENERAL else "") + t(lang, "cards.tab.general")
    tab_my = ("● " if source_type in (svc.SOURCE_MY, svc.SOURCE_FOLDER) else "") + t(lang, "cards.tab.my")
    rows: list[list[InlineKeyboardButton]] = [
        [
            _btn(tab_general, _nav(svc.SOURCE_GENERAL, 0, status_filter, sort)),
            _btn(tab_my, _nav(svc.SOURCE_MY, 0, status_filter, sort)),
        ],
    ]

    # folders under My
    if source_type in (svc.SOURCE_MY, svc.SOURCE_FOLDER):
        from bot.services import folders as folder_svc

        folders = await folder_svc.list_folders(session, user_id)
        counts = await folder_svc.folder_counts(session, user_id)
        folder_row: list[InlineKeyboardButton] = [
            _btn(
                ("● " if source_type == svc.SOURCE_MY else "") + t(lang, "cards.folder_all"),
                _nav(svc.SOURCE_MY, 0, status_filter, sort),
            )
        ]
        for folder in folders[:8]:
            mark = "● " if source_type == svc.SOURCE_FOLDER and source_id == folder.id else ""
            folder_row.append(
                _btn(
                    f"{mark}📁 {_cut(folder.title, 16)} ({counts.get(folder.id, 0)})",
                    _nav(svc.encode_source(svc.SOURCE_FOLDER, folder.id), 0, status_filter, sort),
                )
            )
        # pack folder buttons 2 per row
        packed = [folder_row[:1]]
        rest = folder_row[1:]
        for i in range(0, len(rest), 2):
            packed.append(rest[i : i + 2])
        rows.extend(packed)
        rows.append(
            [
                _btn(t(lang, "cards.folder_create"), "cfnew"),
                _btn(t(lang, "cards.folder_manage"), "cfmgmt"),
            ]
        )

    # admin IT categories
    if is_admin and source_type == svc.SOURCE_CATEGORY:
        text += "\n" + t(lang, "cards.admin_category_hint")

    if is_admin:
        cats = await svc.list_it_categories(session)
        cat_btns = []
        for cat in cats:
            if cat.scope != "it" and cat.slug not in {"general", "other"}:
                continue
            mark = "● " if source_type == svc.SOURCE_CATEGORY and source_id == cat.id else ""
            label = cat.name_ru if lang == "ru" else cat.name_en
            cat_btns.append(
                _btn(
                    f"{mark}{_cut(label, 14)}",
                    _nav(svc.encode_source(svc.SOURCE_CATEGORY, cat.id), 0, status_filter, sort),
                )
            )
        for i in range(0, len(cat_btns), 3):
            rows.append(cat_btns[i : i + 3])

    # filter + sort
    rows.append(
        [
            _btn(
                ("● " if status_filter == f else "") + t(lang, f"cards.filter.{f}"),
                _nav(src, 0, f, sort),
            )
            for f in ("all", "new", "learned", "known")
        ]
    )
    rows.append(
        [
            _btn(
                ("● " if sort == s else "") + t(lang, f"cards.sort.{s}"),
                _nav(src, 0, status_filter, s),
            )
            for s in ("id", "alpha", "date", "progress")
        ]
    )
    rows.append([_btn(t(lang, "cards.add_words"), "ca")])

    if lessons == 0:
        hint = t(lang, "cards.add_to_my_hint") if source_type in (svc.SOURCE_MY, svc.SOURCE_FOLDER) else ""
        text += "\n\n" + t(lang, "cards.no_words") + hint
        return text, _kb(rows)

    done_stages = {
        lesson: sum(1 for s in range(1, 7) if (p := progress.get((lesson, s))) and p.completed)
        for lesson in range(1, lessons + 1)
    }
    today = next((lesson for lesson in range(1, lessons + 1) if done_stages[lesson] < 6), None)

    entries = _entries(lessons)
    pages = max(1, -(-len(entries) // ENTRIES_PER_PAGE))
    page = min(max(page, 0), pages - 1)
    for kind, number in entries[page * ENTRIES_PER_PAGE : (page + 1) * ENTRIES_PER_PAGE]:
        if kind == "L":
            done = done_stages[number]
            top = min(number * svc.LESSON_SIZE, len(word_ids))
            label = f"{t(lang, 'cards.lesson', lesson=number)} · {t(lang, 'cards.top', top=top)} · {done}/6"
            if done == 6:
                label += " ✅"
            elif number == today:
                label += f" · 🔥 {t(lang, 'cards.today')}"
            elif today is not None and number == today + 1:
                label += f" · {t(lang, 'cards.tomorrow')}"
            rows.append([_btn(label, _lesson_nav(src, number, status_filter, sort))])
        else:
            result = progress.get((number, TEST))
            stars = _stars(result.score, result.total) if result else 0
            # button shows actual quiz size (TEST_SIZE cap)
            pool = svc.test_slice(word_ids, number)
            size = min(len(pool), svc.TEST_SIZE)
            rows.append(
                [
                    _btn(
                        t(lang, "cards.test", size=size, stars=f"{'★' * stars}{'☆' * (3 - stars)}"),
                        _test_nav(src, number, status_filter, sort),
                    )
                ]
            )
    if pages > 1:
        rows.append(
            [
                _btn("⬅️", _nav(src, page - 1, status_filter, sort)) if page > 0 else _btn(" ", "noop"),
                _btn(f"{page + 1}/{pages}", "noop"),
                _btn("➡️", _nav(src, page + 1, status_filter, sort)) if page < pages - 1 else _btn(" ", "noop"),
            ]
        )
    return text, _kb(rows)


async def render_lesson(
    session: AsyncSession,
    user_id: int,
    course: str,
    lesson: int,
    lang: str = "en",
    *,
    status_filter: str = "all",
    sort: str = "id",
) -> tuple[str, InlineKeyboardMarkup] | None:
    src = svc.encode_source(*svc.parse_source(course))
    source_type, source_id = svc.parse_source(src)
    word_ids = svc.lesson_slice(
        await svc.source_word_ids(
            session, user_id, source_type, source_id, lang, status_filter=status_filter, sort=sort
        ),
        lesson,
    )
    if not word_ids:
        return None
    words = await svc.load_card_words(session, user_id, word_ids, lang, source_type=source_type)
    progress = await svc.progress_map(session, user_id, source_type, source_id)
    title = await _source_title(session, user_id, src, lang)

    text = (
        f"📘 <b>{t(lang, 'cards.lesson', lesson=lesson)}</b> · {title}\n\n"
        + " · ".join(h(w["term"]) for w in words)
    )
    rows = []
    for stage, name in svc.STAGES.items():
        result = progress.get((lesson, stage))
        if result and result.completed:
            status = f"✅ {result.score}/{result.total or len(words)}"
        elif result and result.score > 0:
            status = f"{result.score}/{result.total or len(words)}"
        else:
            status = f"0/{len(words)}"
        rows.append(
            [
                _btn(
                    f"{svc.STAGE_ICONS[stage]} {stage}. {_stage_name(lang, stage)} · {status}",
                    _stage_nav(src, lesson, stage, status_filter, sort),
                )
            ]
        )
    rows.append([_btn(t(lang, "cards.back_course"), _nav(src, _page_of(lesson), status_filter, sort))])
    return text, _kb(rows)


@router.callback_query(F.data.startswith("cc:"))
async def course_cb(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    parts = callback.data.split(":")
    # cc:src:page[:filt:sort]
    if len(parts) < 3:
        await callback.answer()
        return
    src = parts[1]
    if not parts[2].isdigit():
        await callback.answer()
        return
    page = int(parts[2])
    filt = parts[3] if len(parts) > 3 and parts[3] in svc.FILTERS else "all"
    sort = parts[4] if len(parts) > 4 and parts[4] in svc.SORTS else "id"
    await callback.answer()
    await show(
        callback,
        *(
            await render_course(
                session,
                db_user.id,
                src,
                page,
                lang_of(db_user),
                status_filter=filt,
                sort=sort,
                is_admin=db_user.user_type == "admin",
            )
        ),
    )


@router.callback_query(F.data.startswith("cl:"))
async def lesson_cb(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    parts = callback.data.split(":")
    # cl:src:lesson[:filt:sort]
    if len(parts) < 3 or not parts[2].isdigit():
        await callback.answer()
        return
    src = parts[1]
    lesson = int(parts[2])
    filt = parts[3] if len(parts) > 3 and parts[3] in svc.FILTERS else "all"
    sort = parts[4] if len(parts) > 4 and parts[4] in svc.SORTS else "id"
    lang = lang_of(db_user)
    screen = await render_lesson(
        session, db_user.id, src, lesson, lang, status_filter=filt, sort=sort
    )
    if screen is None:
        await callback.answer(t(lang, "cards.lesson_missing"), show_alert=True)
        return
    await callback.answer()
    await show(callback, *screen)


@router.callback_query(F.data == "ca")
async def add_from_course(callback: CallbackQuery, state: FSMContext, db_user: User) -> None:
    lang = lang_of(db_user)
    await state.set_state(AddWord.term)
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        t(lang, "cards.add_from_course"),
        reply_markup=cancel_keyboard(lang),
    )


# --- start stage ------------------------------------------------------------


async def _clear(bot: Bot, chat_id: int, g: dict) -> None:
    for message_id in g.get("msgs", []):
        try:
            await bot.delete_message(chat_id, message_id)
        except Exception:  # noqa: BLE001
            pass
    g["msgs"] = []


def _partial_score(g: dict) -> int:
    stage = g["stage"]
    if stage == TEST:
        return int(g.get("score") or 0)
    return int(g.get("done") or 0)


async def _save_partial(session: AsyncSession, user: User, g: dict) -> None:
    score = _partial_score(g)
    if score <= 0:
        return
    source_type, source_id = svc.parse_source(g.get("course") or svc.SOURCE_GENERAL)
    await svc.save_result(
        session,
        user.id,
        source_type,
        source_id,
        g["lesson"],
        g["stage"],
        score,
        g["total"],
        completed=False,
    )


async def stop_game(
    bot: Bot,
    chat_id: int,
    state: FSMContext,
    session: AsyncSession | None = None,
    user: User | None = None,
) -> None:
    """Clears FSM; saves partial progress and removes game messages."""
    if await state.get_state() == Cards.playing.state:
        g = (await state.get_data()).get("g")
        if g and session is not None and user is not None:
            await _save_partial(session, user, g)
        if g:
            await _clear(bot, chat_id, g)
    await state.clear()


@router.callback_query(F.data.startswith(("cs:", "ct:")))
async def start_cb(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    parts = callback.data.split(":")
    is_test = parts[0] == "ct"
    # cs:src:lesson:stage[:filt:sort]  |  ct:src:test[:filt:sort]
    if len(parts) < (4 if not is_test else 3):
        await callback.answer()
        return
    src = parts[1]
    if not parts[2].isdigit():
        await callback.answer()
        return
    lesson = int(parts[2])
    if is_test:
        stage = TEST
        filt = parts[3] if len(parts) > 3 and parts[3] in svc.FILTERS else "all"
        sort = parts[4] if len(parts) > 4 and parts[4] in svc.SORTS else "id"
    else:
        if not parts[3].isdigit() or int(parts[3]) not in svc.STAGES:
            await callback.answer()
            return
        stage = int(parts[3])
        filt = parts[4] if len(parts) > 4 and parts[4] in svc.FILTERS else "all"
        sort = parts[5] if len(parts) > 5 and parts[5] in svc.SORTS else "id"

    source_type, source_id = svc.parse_source(src)
    lang = lang_of(db_user)
    all_ids = await svc.source_word_ids(
        session, db_user.id, source_type, source_id, lang, status_filter=filt, sort=sort
    )
    word_ids = svc.test_slice(all_ids, lesson) if is_test else svc.lesson_slice(all_ids, lesson)
    if not word_ids:
        await callback.answer(t(lang, "cards.lesson_missing"), show_alert=True)
        return
    await callback.answer()

    async with _locks[db_user.id]:
        old = (await state.get_data()).get("g")
        if old:
            await _clear(callback.bot, callback.from_user.id, old)

        words = await svc.load_card_words(session, db_user.id, word_ids, lang, source_type=source_type)
        order = list(range(len(words)))
        if stage != 1:
            random.shuffle(order)
        if is_test:
            order = order[: svc.TEST_SIZE]
        pool = [w["tr"] for w in words]
        if len(set(pool)) < 4:
            pool += await svc.random_translations(
                session, word_ids, 10, lang, source_type=source_type
            )

        g = {
            "course": src,
            "source_type": source_type,
            "source_id": source_id,
            "filt": filt,
            "sort": sort,
            "lesson": lesson,
            "stage": stage,
            "words": words,
            "queue": order,
            "total": len(order),
            "done": 0,
            "score": 0,
            "failed": [],
            "mistakes": 0,
            "hints": svc.HINTS.get(stage, 0),
            "pool": pool,
            "q": {},
            "fb": None,
            "board": None,
            "ex_tried": [],
            "voice": edge_voice(db_user),
            "lang": lang,
            "catalog": svc.catalog_kind_for(source_type),
            "msgs": [callback.message.message_id] if isinstance(callback.message, Message) else [],
            "topic_shown": False,
        }
        if stage == 3:
            g["left"] = random.sample(order, len(order))
            g["right"] = random.sample(order, len(order))
            g["ml"], g["mr"], g["sel"] = [], [], None

        await state.set_state(Cards.playing)
        if is_test:
            await _show_topic_text(callback.bot, callback.from_user.id, session, state, g, db_user)
        await _next(callback.bot, callback.from_user.id, session, state, g, db_user)


# --- questions --------------------------------------------------------------


def _current(g: dict) -> dict:
    return g["words"][g["queue"][0]]


def _options(g: dict, word: dict) -> list[str]:
    distractors = list({t for t in g["pool"] if t != word["tr"]})
    random.shuffle(distractors)
    options = distractors[:3] + [word["tr"]]
    random.shuffle(options)
    return options


def _tiles(term: str) -> list[str]:
    tiles = list(term)
    if len(set(term.lower())) > 1:
        while "".join(tiles).lower() == term.lower():
            random.shuffle(tiles)
    return tiles


async def _ensure_example(session: AsyncSession, g: dict, word: dict) -> None:
    """English example from the LLM, its translation from the translator. A stored translation
    in the wrong language or with English left inside is replaced (or hidden if that fails)."""
    target = catalog_lang(g.get("lang"))
    sentence = word.get("ex")
    if word["id"] in g["ex_tried"] or (sentence and translation_ok(sentence, word.get("ex_tr"), target)):
        return
    g["ex_tried"].append(word["id"])
    if not sentence:
        sentence = await llm.example_sentence(word["term"], word["tr"])
        if sentence is None:
            return
    translation = await translator.translate(sentence, target)
    word["ex"], word["ex_tr"] = sentence, translation
    await svc.save_example(
        session,
        word["id"],
        sentence,
        translation,
        target,
        catalog=g.get("catalog") or word.get("catalog") or "words",
    )


async def _show_topic_text(
    bot: Bot, chat_id: int, session: AsyncSession, state: FSMContext, g: dict, user: User
) -> None:
    """Show a 5-sentence reading text with the mini-test words before questions."""
    if g.get("topic_shown"):
        return
    lang = g.get("lang", lang_of(user))
    source_type = g.get("source_type") or svc.parse_source(g["course"])[0]
    source_id = g.get("source_id") if "source_id" in g else svc.parse_source(g["course"])[1]

    async def _gen(terms: list[str]):
        text = await llm.topic_reading_text(terms)
        if not text:
            text = " ".join(
                f"People often use the word “{term}” in everyday conversations." for term in terms[:5]
            )
            while text.count(".") < 5 and terms:
                text += f" Remember to practice “{terms[len(text.split('.')) % len(terms)]}”."
        target = catalog_lang(lang)
        translation = await translator.translate(text, target) if target != "en" else None
        return text, translation

    row = await svc.get_or_create_topic_text(
        session,
        user_id=user.id,
        source_type=source_type,
        source_id=source_id,
        kind="test",
        ref=g["lesson"],
        lang=lang,
        words=g["words"],
        generator=_gen,
    )
    # Only English context — RU translation would spoil the typed-translation test.
    body = (
        f"📖 <b>{t(lang, 'cards.topic_text_title')}</b>\n\n{h(row.text)}"
        f"\n\n{t(lang, 'cards.topic_text_hint')}"
    )
    msg = await bot.send_message(chat_id, body)
    g["msgs"].append(msg.message_id)
    g["topic_shown"] = True
    await state.update_data(g=g)


async def _next(bot: Bot, chat_id: int, session: AsyncSession, state: FSMContext, g: dict, user: User) -> None:
    """Next question (or stage summary): clears previous messages, sends text card immediately."""
    g["fb"] = None
    stage = g["stage"]
    finished = g["done"] >= g["total"] if stage == 3 else not g["queue"]
    if finished:
        await _finish(bot, chat_id, session, state, g, user)
        return

    if stage != 3:
        word = _current(g)
        q: dict = {}
        if stage in (1, TEST):
            await _ensure_example(session, g, word)
        if stage == 2:
            q["opts"], q["removed"] = _options(g, word), []
        if stage == TEST:
            # Sentence → type RU translation. Fallback to word gloss if no example.
            q["wrong"] = None
            if not word.get("ex"):
                word["ex"] = f'Please use the word "{word["term"]}" in this sentence.'
            if not word.get("ex_tr"):
                word["ex_tr"] = word.get("tr") or ""
        if stage in (4, 5, 6):
            q["built"], q["wrong"] = "", None
            if stage in (4, 5) and len(word["term"]) <= MAX_TILES:
                q["tiles"] = _tiles(word["term"])
                q["used"] = [False] * len(q["tiles"])
        g["q"] = q

    await _clear(bot, chat_id, g)
    # No auto-voice: card text (word + example) first; 🔊 loads shared assets on demand.

    text, markup = _board(g)
    board = await bot.send_message(chat_id, text, reply_markup=markup)
    g["msgs"].append(board.message_id)
    g["board"] = board.message_id
    await state.update_data(g=g)


async def _refresh(bot: Bot, chat_id: int, state: FSMContext, g: dict) -> None:
    text, markup = _board(g)
    try:
        await bot.edit_message_text(text, chat_id=chat_id, message_id=g["board"], reply_markup=markup)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc):
            board = await bot.send_message(chat_id, text, reply_markup=markup)
            g["msgs"].append(board.message_id)
            g["board"] = board.message_id
    await state.update_data(g=g)


def _boxes(term: str, shown: str) -> str:
    cells = []
    for index, char in enumerate(term):
        if char == " ":
            cells.append(" ")
        elif index < len(shown):
            cells.append(char.upper())
        else:
            cells.append("▢")
    return " ".join(cells)


def _highlight(sentence: str, term: str) -> str:
    escaped = h(sentence)
    return re.sub(re.escape(h(term)), lambda m: f"<b>{m.group(0)}</b>", escaped, flags=re.IGNORECASE)


def _board(g: dict) -> tuple[str, InlineKeyboardMarkup]:
    stage = g["stage"]
    lang = g.get("lang", "en")
    title = (
        f"🏆 <b>{t(lang, 'cards.test_title', lesson=g['lesson'])}</b>"
        if stage == TEST
        else f"📘 <b>{t(lang, 'cards.lesson', lesson=g['lesson'])}</b> · {_stage_name(lang, stage)}"
    )
    head = f"{title}\n{_bar(g['done'], g['total'])}  {g['done']}/{g['total']}\n\n"
    exit_btn = _btn(t(lang, "cards.exit"), "g:x")

    if g["fb"]:
        return head + g["fb"], _kb([[_btn(t(lang, "cards.next"), "g:n")], [exit_btn]])

    if stage == 3:
        rows = []
        for left, right in zip(g["left"], g["right"]):
            term = g["words"][left]["term"]
            left_btn = (
                _btn("✅", "noop")
                if left in g["ml"]
                else _btn(("👉 " if g["sel"] == left else "") + _cut(term, 24), f"g:ml:{left}")
            )
            right_btn = (
                _btn("✅", "noop") if right in g["mr"] else _btn(_cut(g["words"][right]["tr"]), f"g:mr:{right}")
            )
            rows.append([left_btn, right_btn])
        rows.append([exit_btn])
        return head + t(lang, "cards.match"), _kb(rows)

    word, q = _current(g), g["q"]
    sound = _btn(t(lang, "cards.sound"), "g:s")

    if stage == 1:
        body = f"<b>{h(word['term'])}</b>"
        if word.get("ipa"):
            body += f"\n<i>{h(word['ipa'])}</i>"
        body += f"\n\n{t(lang, 'word.translation_prefix')} <b>{h(word['tr'])}</b>"
        if word.get("ex"):
            body += f"\n\n🇬🇧 <i>{_highlight(word['ex'], word['term'])}</i>"
            if word.get("ex_tr"):
                body += f"\n{t(lang, 'word.translation_prefix')} {h(word['ex_tr'])}"
        return head + body, _kb(
            [[_btn(t(lang, "cards.know"), "g:k"), _btn(t(lang, "cards.learn"), "g:l")], [sound, exit_btn]]
        )

    if stage == TEST:
        sentence = word.get("ex") or word["term"]
        body = (
            f"🇬🇧 {_highlight(sentence, word['term'])}\n\n"
            f"<i>{t(lang, 'cards.test_keyword')}: <b>{h(word['term'])}</b></i>\n\n"
            f"{t(lang, 'cards.test_type_translation')}"
        )
        if q.get("wrong"):
            body += f"\n\n{t(lang, 'cards.wrong_try', value=h(q['wrong']))}"
        return head + body, _kb(
            [[sound], [_btn(t(lang, "cards.dont_know"), "g:gu"), exit_btn]]
        )

    if stage == 2:
        body = f"<b>{h(word['term'])}</b>"
        if word.get("ipa"):
            body += f"\n<i>{h(word['ipa'])}</i>"
        body += f"\n\n{t(lang, 'cards.choose_translation')}"
        rows = [[_btn(_cut(option, 40), f"g:o:{i}")] for i, option in enumerate(q["opts"]) if i not in q["removed"]]
        tools = [sound, _btn(t(lang, "cards.hint", count=g["hints"]), "g:h")]
        rows += [tools, [exit_btn]]
        return head + body, _kb(rows)

    # 4 listening, 5 writing, 6 reinforcement
    boxes = _boxes(word["term"], q["built"])
    typing = "tiles" not in q
    if stage == 4:
        body = f"{t(lang, 'cards.listen_build')}\n\n<code>{h(boxes)}</code>"
    else:
        body = f"{t(lang, 'word.translation_prefix')} <b>{h(word['tr'])}</b>\n\n<code>{h(boxes)}</code>"
    if typing:
        body += f"\n\n{t(lang, 'cards.type_word')}"
    if q.get("wrong"):
        body += f"\n\n{t(lang, 'cards.wrong_try', value=h(q['wrong']))}"

    rows = []
    if not typing:
        tiles = [
            _btn("␣" if char == " " else char.upper(), f"g:t:{i}")
            for i, char in enumerate(q["tiles"])
            if not q["used"][i]
        ]
        rows += [tiles[i : i + TILES_PER_ROW] for i in range(0, len(tiles), TILES_PER_ROW)]
    rows.append([_btn(t(lang, "cards.hint", count=g["hints"]), "g:h"), sound])
    rows.append([_btn(t(lang, "cards.dont_know"), "g:gu"), exit_btn])
    return head + body, _kb(rows)


# --- stage summary ----------------------------------------------------------


async def _finish(bot: Bot, chat_id: int, session: AsyncSession, state: FSMContext, g: dict, user: User) -> None:
    stage, total = g["stage"], g["total"]
    course, lesson = g["course"], g["lesson"]
    filt, sort = g.get("filt", "all"), g.get("sort", "id")
    source_type, source_id = g.get("source_type"), g.get("source_id")
    if source_type is None:
        source_type, source_id = svc.parse_source(course)
    lang = g.get("lang", lang_of(user))
    catalog = g.get("catalog") or svc.catalog_kind_for(source_type)
    if stage == TEST:
        score = g["score"]
    elif stage == 1:
        score = total
    elif stage == 3:
        score = max(0, total - g["mistakes"])
    else:
        score = max(0, total - len(set(g["failed"])))
    await svc.save_result(session, user.id, source_type, source_id, lesson, stage, score, total)

    await state.clear()
    await _clear(bot, chat_id, g)

    if stage == TEST:
        stars = _stars(score, total)
        text = t(lang, "cards.test_done", lesson=lesson, score=score, total=total, stars=f"{'★' * stars}{'☆' * (3 - stars)}")
        markup = _kb(
            [
                [_btn(t(lang, "cards.restart_test"), _test_nav(course, lesson, filt, sort))],
                [_btn(t(lang, "cards.back_course"), _nav(course, 0, filt, sort))],
            ]
        )
    elif stage < 6:
        text = t(lang, "cards.stage_done", stage=_stage_name(lang, stage), score=score, total=total)
        markup = _kb(
            [
                [
                    _btn(
                        t(lang, "cards.next_stage", stage=_stage_name(lang, stage + 1)),
                        _stage_nav(course, lesson, stage + 1, filt, sort),
                    )
                ],
                [_btn(t(lang, "cards.back_lesson"), _lesson_nav(course, lesson, filt, sort))],
            ]
        )
    else:
        if await svc.lesson_completed(session, user.id, source_type, source_id, lesson):
            await svc.set_word_status(
                session, user.id, [w["id"] for w in g["words"]], "learned", lang, catalog=catalog
            )
            text = t(lang, "cards.lesson_done", lesson=lesson, score=score, total=total)
        else:
            text = t(lang, "cards.lesson_pending", stage=_stage_name(lang, stage), score=score, total=total)
        markup = _kb(
            [
                [_btn(t(lang, "cards.back_lesson"), _lesson_nav(course, lesson, filt, sort))],
                [_btn(t(lang, "cards.back_course"), _nav(course, _page_of(lesson), filt, sort))],
            ]
        )
    await bot.send_message(chat_id, text, reply_markup=markup)


# --- in-game actions --------------------------------------------------------


async def _load_game(callback: CallbackQuery, state: FSMContext) -> dict | None:
    if await state.get_state() != Cards.playing.state:
        await callback.answer(t("en", "cards.game_done"), show_alert=True)
        return None
    g = (await state.get_data()).get("g")
    if not g:
        await state.clear()
        await callback.answer(t("en", "cards.game_done"), show_alert=True)
        return None
    if getattr(callback.message, "message_id", None) != g.get("board"):
        await callback.answer(t(g.get("lang", "en"), "cards.old_message"))
        return None
    return g


async def _accept(bot: Bot, chat_id: int, session: AsyncSession, state: FSMContext, g: dict, user: User) -> None:
    g["done"] += 1
    g["queue"].pop(0)
    await _save_partial(session, user, g)
    await _next(bot, chat_id, session, state, g, user)


def _reveal(word: dict, verdict: str, lang: str = "en") -> str:
    text = f"{verdict}\n\n<b>{h(word['term'])}</b>"
    if word.get("ipa"):
        text += f"  <i>{h(word['ipa'])}</i>"
    return text + f"\n{t(lang, 'word.translation_prefix')} {h(word['tr'])}"


def _reveal_sentence(word: dict, verdict: str, lang: str = "en") -> str:
    sentence = word.get("ex") or word["term"]
    answer = word.get("ex_tr") or word.get("tr") or ""
    text = f"{verdict}\n\n🇬🇧 {_highlight(sentence, word['term'])}"
    text += f"\n\n{t(lang, 'word.translation_prefix')} <b>{h(answer)}</b>"
    return text


def _translations_match(user_text: str, expected: str) -> bool:
    """Loose compare for typed RU translations."""
    a = _norm(user_text)
    b = _norm(expected)
    if not a or not b:
        return False
    if a == b:
        return True
    # strip trailing punctuation / quotes
    strip_chars = " .,;:!?…\"'«»„“”()"
    a2, b2 = a.strip(strip_chars), b.strip(strip_chars)
    return bool(a2) and a2 == b2


async def _test_advance(
    bot: Bot,
    chat_id: int,
    session: AsyncSession,
    state: FSMContext,
    g: dict,
    user: User,
    *,
    correct: bool,
    reveal: bool,
) -> None:
    """Score one mini-test sentence and go next (or show answer)."""
    word = _current(g)
    lang = g.get("lang", lang_of(user))
    g["done"] += 1
    g["score"] += int(correct)
    g["queue"].pop(0)
    await _save_partial(session, user, g)
    if correct and not reveal:
        await _next(bot, chat_id, session, state, g, user)
        return
    g["fb"] = _reveal_sentence(word, t(lang, "cards.correct" if correct else "cards.wrong"), lang)
    await _refresh(bot, chat_id, state, g)


@router.callback_query(F.data.startswith("g:"))
async def game_cb(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    async with _locks[db_user.id]:
        g = await _load_game(callback, state)
        if g is None:
            return
        bot, chat_id = callback.bot, callback.from_user.id
        parts = callback.data.split(":")
        action = parts[1]
        arg = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
        stage, q = g["stage"], g["q"]
        lang = g.get("lang", lang_of(db_user))

        if action == "x":
            await callback.answer()
            await _save_partial(session, db_user, g)
            await state.clear()
            await _clear(bot, chat_id, g)
            filt, sort = g.get("filt", "all"), g.get("sort", "id")
            admin = db_user.user_type == "admin"
            if stage == TEST:
                text, markup = await render_course(
                    session, db_user.id, g["course"], 0, lang, status_filter=filt, sort=sort, is_admin=admin
                )
            else:
                screen = await render_lesson(
                    session, db_user.id, g["course"], g["lesson"], lang, status_filter=filt, sort=sort
                )
                text, markup = screen or await render_course(
                    session, db_user.id, g["course"], 0, lang, status_filter=filt, sort=sort, is_admin=admin
                )
            await bot.send_message(chat_id, text, reply_markup=markup)
            return

        if action == "n":
            await callback.answer()
            if not g["fb"]:
                return
            await _next(bot, chat_id, session, state, g, db_user)
            return

        if g["fb"]:
            await callback.answer(t(lang, "cards.press_next"))
            return

        if action == "s" and stage in SOUND_STAGES:
            await callback.answer("🔊")
            word = _current(g)
            voice = await send_card_voice(
                bot,
                chat_id,
                word["term"],
                word.get("ex"),
                voice=g.get("voice"),
            )
            if voice is not None:
                g["msgs"].append(voice.message_id)
                await state.update_data(g=g)
            return

        # 1. Study
        if stage == 1 and action in ("k", "l"):
            word = _current(g)
            catalog = g.get("catalog") or word.get("catalog") or "words"
            if action == "k":
                await svc.set_word_status(
                    session, db_user.id, [word["id"]], "known", lang, catalog=catalog
                )
                await callback.answer(t(lang, "cards.known_marked"))
            else:
                if catalog == "general":
                    from bot.services.words import create_own_word, find_word_by_term, get_link

                    existing = await find_word_by_term(session, db_user.id, word["term"], lang)
                    if existing is not None:
                        if await get_link(session, db_user.id, existing.id) is None:
                            await add_to_list(session, db_user.id, existing.id, lang=lang)
                    else:
                        await create_own_word(
                            session,
                            user_id=db_user.id,
                            term=word["term"],
                            translation=word["tr"],
                            transcription=word.get("ipa"),
                            lang=lang,
                        )
                else:
                    await add_to_list(session, db_user.id, word["id"], lang=lang)
                await callback.answer(t(lang, "cards.added_my"))
            await _accept(bot, chat_id, session, state, g, db_user)
            return

        # Mini-test: give up → show correct sentence translation
        if stage == TEST and action == "gu":
            await callback.answer()
            await _test_advance(
                bot, chat_id, session, state, g, db_user, correct=False, reveal=True
            )
            return

        # 2. Memorization (multiple choice)
        if stage == 2 and action == "o" and arg is not None and arg < len(q["opts"]):
            word = _current(g)
            right = q["opts"][arg] == word["tr"]
            if right:
                await callback.answer(t(lang, "cards.correct"))
                await _accept(bot, chat_id, session, state, g, db_user)
            else:
                await callback.answer(t(lang, "cards.wrong"))
                g["failed"].append(g["queue"][0])
                g["queue"].append(g["queue"].pop(0))
                g["fb"] = _reveal(word, t(lang, "cards.wrong_return"), lang)
                await _refresh(bot, chat_id, state, g)
            return

        if stage == 2 and action == "h":
            wrong = [i for i, o in enumerate(q["opts"]) if o != _current(g)["tr"] and i not in q["removed"]]
            if g["hints"] <= 0 or not wrong:
                await callback.answer(t(lang, "cards.no_hints"))
                return
            g["hints"] -= 1
            q["removed"].append(random.choice(wrong))
            await callback.answer(t(lang, "cards.removed_option"))
            await _refresh(bot, chat_id, state, g)
            return

        # 3. Review
        if stage == 3 and action in ("ml", "mr") and arg is not None:
            if action == "ml":
                if arg in g["ml"]:
                    await callback.answer()
                    return
                g["sel"] = arg
                await callback.answer()
                await _refresh(bot, chat_id, state, g)
                return
            if arg in g["mr"]:
                await callback.answer()
                return
            if g["sel"] is None:
                await callback.answer(t(lang, "cards.pick_left"))
                return
            if g["words"][g["sel"]]["tr"] == g["words"][arg]["tr"]:
                g["ml"].append(g["sel"])
                g["mr"].append(arg)
                g["done"] += 1
                g["sel"] = None
                await _save_partial(session, db_user, g)
                await callback.answer(t(lang, "cards.pair_found"))
                if g["done"] >= g["total"]:
                    await _next(bot, chat_id, session, state, g, db_user)
                else:
                    await _refresh(bot, chat_id, state, g)
            else:
                g["mistakes"] += 1
                g["sel"] = None
                await callback.answer(t(lang, "cards.not_pair"))
                await _refresh(bot, chat_id, state, g)
            return

        # 4-6. Build the word
        if stage in (4, 5, 6):
            word = _current(g)
            term = word["term"]
            if action == "t" and "tiles" in q and arg is not None and arg < len(q["tiles"]) and not q["used"][arg]:
                expected = term[len(q["built"])]
                if q["tiles"][arg].lower() == expected.lower():
                    q["built"] += expected
                    q["used"][arg] = True
                    q["wrong"] = None
                    if q["built"] == term:
                        await callback.answer(t(lang, "cards.correct"))
                        await _accept(bot, chat_id, session, state, g, db_user)
                        return
                    await callback.answer()
                else:
                    g["mistakes"] += 1
                    if g["queue"][0] not in g["failed"]:
                        g["failed"].append(g["queue"][0])
                    await callback.answer(t(lang, "cards.wrong_letter"))
                await _refresh(bot, chat_id, state, g)
                return

            if action == "h":
                if g["hints"] <= 0:
                    await callback.answer(t(lang, "cards.no_hints"))
                    return
                g["hints"] -= 1
                expected = term[len(q["built"])]
                q["built"] += expected
                if "tiles" in q:
                    for i, char in enumerate(q["tiles"]):
                        if not q["used"][i] and char.lower() == expected.lower():
                            q["used"][i] = True
                            break
                if q["built"] == term:
                    await callback.answer("✅")
                    await _accept(bot, chat_id, session, state, g, db_user)
                    return
                await callback.answer(t(lang, "cards.next_letter", letter=expected.upper() if expected != " " else t(lang, "cards.space")))
                await _refresh(bot, chat_id, state, g)
                return

            if action == "gu":
                if g["queue"][0] not in g["failed"]:
                    g["failed"].append(g["queue"][0])
                g["queue"].append(g["queue"].pop(0))
                g["fb"] = _reveal(word, t(lang, "cards.reveal"), lang)
                await callback.answer()
                await _refresh(bot, chat_id, state, g)
                return

        await callback.answer()


# --- folders ---------------------------------------------------------------


@router.callback_query(F.data == "cfnew")
async def folder_new_cb(callback: CallbackQuery, state: FSMContext, db_user: User) -> None:
    lang = lang_of(db_user)
    await state.set_state(FolderCreate.title)
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        t(lang, "cards.folder_prompt"),
        reply_markup=cancel_keyboard(lang),
    )


@router.message(FolderCreate.title, F.text)
async def folder_create_title(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    from bot.services import folders as folder_svc

    lang = lang_of(db_user)
    folder = await folder_svc.create_folder(session, db_user.id, message.text or "")
    await state.clear()
    if folder is None:
        await message.answer(t(lang, "cards.folder_prompt"), reply_markup=cancel_keyboard(lang))
        return
    await message.answer(t(lang, "cards.folder_created", title=folder.title))
    text, markup = await render_course(
        session,
        db_user.id,
        svc.encode_source(svc.SOURCE_FOLDER, folder.id),
        0,
        lang,
        is_admin=db_user.user_type == "admin",
    )
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data == "cfmgmt")
async def folder_manage_cb(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    from bot.services import folders as folder_svc

    lang = lang_of(db_user)
    folders = await folder_svc.list_folders(session, db_user.id)
    counts = await folder_svc.folder_counts(session, db_user.id)
    if not folders:
        await callback.answer(t(lang, "cards.folder_empty"), show_alert=True)
        return
    rows = []
    for folder in folders:
        rows.append(
            [
                _btn(
                    f"📁 {folder.title} ({counts.get(folder.id, 0)})",
                    _nav(svc.encode_source(svc.SOURCE_FOLDER, folder.id), 0),
                ),
                _btn("✏️", f"cfrn:{folder.id}"),
                _btn("🗑", f"cfdel:{folder.id}"),
            ]
        )
    rows.append([_btn(t(lang, "cards.back_course"), _nav(svc.SOURCE_MY, 0))])
    await callback.answer()
    await show(callback, t(lang, "cards.folder_manage"), _kb(rows))


@router.callback_query(F.data.startswith("cfrn:"))
async def folder_rename_cb(callback: CallbackQuery, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    from bot.services import folders as folder_svc

    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer()
        return
    folder = await folder_svc.get_folder(session, db_user.id, int(parts[1]))
    if folder is None:
        await callback.answer(t(lang_of(db_user), "common.unavailable"), show_alert=True)
        return
    lang = lang_of(db_user)
    await state.set_state(FolderRename.title)
    await state.update_data(folder_id=folder.id)
    await callback.answer()
    await callback.bot.send_message(
        callback.from_user.id,
        t(lang, "cards.folder_rename_prompt", title=folder.title),
        reply_markup=cancel_keyboard(lang),
    )


@router.message(FolderRename.title, F.text)
async def folder_rename_title(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    from bot.services import folders as folder_svc

    lang = lang_of(db_user)
    data = await state.get_data()
    await state.clear()
    folder_id = data.get("folder_id")
    if not folder_id:
        await message.answer(t(lang, "common.unavailable"))
        return
    folder = await folder_svc.rename_folder(session, db_user.id, int(folder_id), message.text or "")
    if folder is None:
        await message.answer(t(lang, "cards.folder_prompt"))
        return
    await message.answer(t(lang, "cards.folder_renamed", title=folder.title))


@router.callback_query(F.data.startswith("cfdel:"))
async def folder_delete_cb(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    from bot.services import folders as folder_svc

    parts = callback.data.split(":")
    if len(parts) != 2 or not parts[1].isdigit():
        await callback.answer()
        return
    ok = await folder_svc.delete_folder(session, db_user.id, int(parts[1]))
    lang = lang_of(db_user)
    await callback.answer(t(lang, "cards.folder_deleted") if ok else t(lang, "common.unavailable"))
    text, markup = await render_course(
        session, db_user.id, svc.SOURCE_MY, 0, lang, is_admin=db_user.user_type == "admin"
    )
    await show(callback, text, markup)


@router.callback_query(F.data.startswith("af:"))
async def add_to_folder_pick(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    """af:kind:page:word_id — pick a folder for the word."""
    from bot.services import folders as folder_svc

    parts = callback.data.split(":")
    if len(parts) != 4 or not parts[3].isdigit():
        await callback.answer()
        return
    lang = lang_of(db_user)
    word_id = int(parts[3])
    folders = await folder_svc.list_folders(session, db_user.id)
    if not folders:
        await callback.answer(t(lang, "cards.folder_empty"), show_alert=True)
        return
    rows = [
        [_btn(f"📁 {folder.title}", f"afok:{folder.id}:{word_id}:{parts[1]}:{parts[2]}")]
        for folder in folders
    ]
    rows.append([_btn(t(lang, "common.back_word"), f"W:{parts[1]}:{parts[2]}:{word_id}")])
    await callback.answer()
    await show(callback, t(lang, "cards.pick_folder"), _kb(rows))


@router.callback_query(F.data.startswith("afok:"))
async def add_to_folder_ok(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    from bot.services import folders as folder_svc

    parts = callback.data.split(":")
    # afok:folder_id:word_id:kind:page
    if len(parts) != 5 or not parts[1].isdigit() or not parts[2].isdigit():
        await callback.answer()
        return
    ok = await folder_svc.add_word_to_folder(session, db_user.id, int(parts[1]), int(parts[2]))
    lang = lang_of(db_user)
    await callback.answer("✅" if ok else t(lang, "common.unavailable"))
    from bot.handlers.words import _render_card

    await _render_card(callback, session, db_user, parts[3], int(parts[4]) if parts[4].isdigit() else 0, int(parts[2]))


@router.message(Cards.playing, F.text)
async def game_text(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    """Keyboard input: mini-test sentence translation; stages 4–6 build the English word."""
    async with _locks[db_user.id]:
        g = (await state.get_data()).get("g")
        if not g:
            await state.clear()
            return
        try:
            await message.delete()
        except Exception:  # noqa: BLE001
            pass
        if g["fb"] or not g["queue"]:
            return

        stage = g["stage"]
        bot, chat_id = message.bot, message.chat.id

        # Mini-test: type Russian translation of the English sentence
        if stage == TEST:
            word = _current(g)
            expected = word.get("ex_tr") or word.get("tr") or ""
            typed = collapse_spaces(message.text or "")
            if _translations_match(typed, expected):
                await _test_advance(
                    bot, chat_id, session, state, g, db_user, correct=True, reveal=False
                )
                return
            g["q"]["wrong"] = typed[:80]
            await _refresh(bot, chat_id, state, g)
            return

        if stage not in (4, 5, 6):
            return

        q, term = g["q"], _current(g)["term"]
        if _norm(message.text or "") == _norm(term):
            await _accept(bot, chat_id, session, state, g, db_user)
            return
        g["mistakes"] += 1
        if g["queue"][0] not in g["failed"]:
            g["failed"].append(g["queue"][0])
        q["wrong"] = collapse_spaces(message.text or "")[:60]
        await _refresh(bot, chat_id, state, g)
