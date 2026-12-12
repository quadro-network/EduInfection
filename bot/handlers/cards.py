"""Play Cards mode: course → lesson → 6 stages + mini-tests.

Game state lives in FSM (key "g"). Each new question deletes the previous
voice message and scoreboard and sends new ones so the scoreboard stays at the bottom of the chat.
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
from bot.services.audio import send_cached_voice
from bot.services.textutil import collapse_spaces, h, translation_ok
from bot.services.voice import edge_voice
from bot.services.words import add_to_list, catalog_lang
from bot.states import AddWord, Cards

router = Router(name="cards")
router.message.filter(HasAccess())
router.callback_query.filter(HasAccess())

TEST = svc.TEST_STAGE
ENTRIES_PER_PAGE = 10
MAX_TILES = 24
TILES_PER_ROW = 6
VOICE_STAGES = {1, 2, 4, 5, 6, TEST}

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


def _course_title(lang: str, course: str) -> str:
    return t(lang, f"cards.course.{course}")


def _stage_name(lang: str, stage: int) -> str:
    return t(lang, f"cards.stage.{stage}") if stage else ""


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
    session: AsyncSession, user_id: int, course: str, page: int, lang: str = "en"
) -> tuple[str, InlineKeyboardMarkup]:
    word_ids = await svc.course_word_ids(session, user_id, course, lang)
    lessons = svc.lesson_count(len(word_ids))
    progress = await svc.progress_map(session, user_id, course)
    learned = await svc.learned_count(session, user_id, lang)
    level = min(100, 1 + learned // 10)

    text = f"{t(lang, 'cards.level', level=level, learned=learned)}\n\n<b>{_course_title(lang, course)}</b>"
    rows = [
        [
            _btn(("● " if c == course else "") + _course_title(lang, c).split(" · ")[0], f"cc:{c}:0")
            for c in svc.COURSES
        ],
        [_btn(t(lang, "cards.add_words"), "ca")],
    ]
    if lessons == 0:
        text += "\n\n" + t(lang, "cards.no_words") + (t(lang, "cards.add_to_my_hint") if course == "my" else "")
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
            rows.append([_btn(label, f"cl:{course}:{number}")])
        else:
            result = progress.get((number, TEST))
            stars = _stars(result.score, result.total) if result else 0
            size = len(svc.test_slice(word_ids, number))
            rows.append([_btn(t(lang, "cards.test", size=size, stars=f"{'★' * stars}{'☆' * (3 - stars)}"), f"ct:{course}:{number}")])
    if pages > 1:
        rows.append(
            [
                _btn("⬅️", f"cc:{course}:{page - 1}") if page > 0 else _btn(" ", "noop"),
                _btn(f"{page + 1}/{pages}", "noop"),
                _btn("➡️", f"cc:{course}:{page + 1}") if page < pages - 1 else _btn(" ", "noop"),
            ]
        )
    return text, _kb(rows)


async def render_lesson(
    session: AsyncSession, user_id: int, course: str, lesson: int, lang: str = "en"
) -> tuple[str, InlineKeyboardMarkup] | None:
    word_ids = svc.lesson_slice(await svc.course_word_ids(session, user_id, course, lang), lesson)
    if not word_ids:
        return None
    words = await svc.load_card_words(session, user_id, word_ids, lang)
    progress = await svc.progress_map(session, user_id, course)

    text = f"📘 <b>{t(lang, 'cards.lesson', lesson=lesson)}</b> · {_course_title(lang, course)}\n\n" + " · ".join(h(w["term"]) for w in words)
    rows = []
    for stage, name in svc.STAGES.items():
        result = progress.get((lesson, stage))
        if result and result.completed:
            status = f"✅ {result.score}/{result.total or len(words)}"
        elif result and result.score > 0:
            status = f"{result.score}/{result.total or len(words)}"
        else:
            status = f"0/{len(words)}"
        rows.append([_btn(f"{svc.STAGE_ICONS[stage]} {stage}. {_stage_name(lang, stage)} · {status}", f"cs:{course}:{lesson}:{stage}")])
    rows.append([_btn(t(lang, "cards.back_course"), f"cc:{course}:{_page_of(lesson)}")])
    return text, _kb(rows)


@router.callback_query(F.data.startswith("cc:"))
async def course_cb(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3 or parts[1] not in svc.COURSES or not parts[2].isdigit():
        await callback.answer()
        return
    await callback.answer()
    await show(callback, *(await render_course(session, db_user.id, parts[1], int(parts[2]), lang_of(db_user))))


@router.callback_query(F.data.startswith("cl:"))
async def lesson_cb(callback: CallbackQuery, session: AsyncSession, db_user: User) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3 or parts[1] not in svc.COURSES or not parts[2].isdigit():
        await callback.answer()
        return
    lang = lang_of(db_user)
    screen = await render_lesson(session, db_user.id, parts[1], int(parts[2]), lang)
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
    await svc.save_result(
        session,
        user.id,
        g["course"],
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
    expected = 3 if is_test else 4
    if (
        len(parts) != expected
        or parts[1] not in svc.COURSES
        or not all(p.isdigit() for p in parts[2:])
        or (not is_test and int(parts[3]) not in svc.STAGES)
    ):
        await callback.answer()
        return

    course, lesson = parts[1], int(parts[2])
    stage = TEST if is_test else int(parts[3])
    lang = lang_of(db_user)
    all_ids = await svc.course_word_ids(session, db_user.id, course, lang)
    word_ids = svc.test_slice(all_ids, lesson) if is_test else svc.lesson_slice(all_ids, lesson)
    if not word_ids:
        await callback.answer(t(lang, "cards.lesson_missing"), show_alert=True)
        return
    await callback.answer()

    async with _locks[db_user.id]:
        old = (await state.get_data()).get("g")
        if old:
            await _clear(callback.bot, callback.from_user.id, old)

        words = await svc.load_card_words(session, db_user.id, word_ids, lang)
        order = list(range(len(words)))
        if stage != 1:
            random.shuffle(order)
        if is_test:
            order = order[: svc.TEST_SIZE]
        pool = [w["tr"] for w in words]
        if len(set(pool)) < 4:
            pool += await svc.random_translations(session, word_ids, 10, lang)

        g = {
            "course": course,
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
            "msgs": [callback.message.message_id] if isinstance(callback.message, Message) else [],
        }
        if stage == 3:
            g["left"] = random.sample(order, len(order))
            g["right"] = random.sample(order, len(order))
            g["ml"], g["mr"], g["sel"] = [], [], None

        await state.set_state(Cards.playing)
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
    await svc.save_example(session, word["id"], sentence, translation, target)


async def _next(bot: Bot, chat_id: int, session: AsyncSession, state: FSMContext, g: dict, user: User) -> None:
    """Next question (or stage summary): clears the previous ones, sends voice and a new scoreboard."""
    g["fb"] = None
    stage = g["stage"]
    finished = g["done"] >= g["total"] if stage == 3 else not g["queue"]
    if finished:
        await _finish(bot, chat_id, session, state, g, user)
        return

    if stage != 3:
        word = _current(g)
        q: dict = {}
        if stage == 1:
            await _ensure_example(session, g, word)
        if stage in (2, TEST):
            q["opts"], q["removed"] = _options(g, word), []
        if stage in (4, 5, 6):
            q["built"], q["wrong"] = "", None
            if stage in (4, 5) and len(word["term"]) <= MAX_TILES:
                q["tiles"] = _tiles(word["term"])
                q["used"] = [False] * len(q["tiles"])
        g["q"] = q

    await _clear(bot, chat_id, g)
    if stage in VOICE_STAGES:
        word = _current(g)
        voice_text = f"{word['term']}. {word['ex']}" if stage == 1 and word.get("ex") else word["term"]
        voice = await send_cached_voice(bot, chat_id, voice_text, voice=g.get("voice"))
        if voice is not None:
            g["msgs"].append(voice.message_id)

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

    if stage in (2, TEST):
        body = f"<b>{h(word['term'])}</b>"
        if word.get("ipa"):
            body += f"\n<i>{h(word['ipa'])}</i>"
        body += f"\n\n{t(lang, 'cards.choose_translation')}"
        rows = [[_btn(_cut(option, 40), f"g:o:{i}")] for i, option in enumerate(q["opts"]) if i not in q["removed"]]
        tools = [sound]
        if stage == 2:
            tools.insert(0, _btn(t(lang, "cards.hint", count=g["hints"]), "g:h"))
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
    lang = g.get("lang", lang_of(user))
    if stage == TEST:
        score = g["score"]
    elif stage == 1:
        score = total
    elif stage == 3:
        score = max(0, total - g["mistakes"])
    else:
        score = max(0, total - len(set(g["failed"])))
    await svc.save_result(session, user.id, course, lesson, stage, score, total)

    await state.clear()
    await _clear(bot, chat_id, g)

    if stage == TEST:
        stars = _stars(score, total)
        text = t(lang, "cards.test_done", lesson=lesson, score=score, total=total, stars=f"{'★' * stars}{'☆' * (3 - stars)}")
        markup = _kb(
            [[_btn(t(lang, "cards.restart_test"), f"ct:{course}:{lesson}")], [_btn(t(lang, "cards.back_course"), f"cc:{course}:0")]]
        )
    elif stage < 6:
        text = t(lang, "cards.stage_done", stage=_stage_name(lang, stage), score=score, total=total)
        markup = _kb(
            [
                [_btn(t(lang, "cards.next_stage", stage=_stage_name(lang, stage + 1)), f"cs:{course}:{lesson}:{stage + 1}")],
                [_btn(t(lang, "cards.back_lesson"), f"cl:{course}:{lesson}")],
            ]
        )
    else:
        if await svc.lesson_completed(session, user.id, course, lesson):
            await svc.set_word_status(session, user.id, [w["id"] for w in g["words"]], "learned", lang)
            text = t(lang, "cards.lesson_done", lesson=lesson, score=score, total=total)
        else:
            text = t(lang, "cards.lesson_pending", stage=_stage_name(lang, stage), score=score, total=total)
        markup = _kb(
            [[_btn(t(lang, "cards.back_lesson"), f"cl:{course}:{lesson}")], [_btn(t(lang, "cards.back_course"), f"cc:{course}:{_page_of(lesson)}")]]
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
            if stage == TEST:
                text, markup = await render_course(session, db_user.id, g["course"], 0, lang)
            else:
                screen = await render_lesson(session, db_user.id, g["course"], g["lesson"], lang)
                text, markup = screen or await render_course(session, db_user.id, g["course"], 0, lang)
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

        if action == "s" and stage != 3:
            await callback.answer("🔊")
            voice = await send_cached_voice(bot, chat_id, _current(g)["term"], voice=g.get("voice"))
            if voice is not None:
                g["msgs"].append(voice.message_id)
                await state.update_data(g=g)
            return

        # 1. Study
        if stage == 1 and action in ("k", "l"):
            word = _current(g)
            if action == "k":
                await svc.set_word_status(session, db_user.id, [word["id"]], "known", lang)
                await callback.answer(t(lang, "cards.known_marked"))
            else:
                await add_to_list(session, db_user.id, word["id"], lang=lang)
                await callback.answer(t(lang, "cards.added_my"))
            await _accept(bot, chat_id, session, state, g, db_user)
            return

        # 2. Memorization and mini-test
        if stage in (2, TEST) and action == "o" and arg is not None and arg < len(q["opts"]):
            word = _current(g)
            right = q["opts"][arg] == word["tr"]
            if stage == TEST:
                g["done"] += 1
                g["score"] += int(right)
                g["queue"].pop(0)
                await _save_partial(session, db_user, g)
                if right:
                    await callback.answer(t(lang, "cards.correct"))
                    await _next(bot, chat_id, session, state, g, db_user)
                else:
                    await callback.answer(t(lang, "cards.wrong"))
                    g["fb"] = _reveal(word, t(lang, "cards.wrong"), lang)
                    await _refresh(bot, chat_id, state, g)
                return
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


@router.message(Cards.playing, F.text)
async def game_text(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    """Keyboard word input: Reinforcement stage and long phrases in stages 4-5."""
    async with _locks[db_user.id]:
        g = (await state.get_data()).get("g")
        if not g:
            await state.clear()
            return
        try:
            await message.delete()
        except Exception:  # noqa: BLE001
            pass
        if g["fb"] or g["stage"] not in (4, 5, 6) or not g["queue"]:
            return

        q, term = g["q"], _current(g)["term"]
        if _norm(message.text or "") == _norm(term):
            await _accept(message.bot, message.chat.id, session, state, g, db_user)
            return
        g["mistakes"] += 1
        if g["queue"][0] not in g["failed"]:
            g["failed"].append(g["queue"][0])
        q["wrong"] = collapse_spaces(message.text or "")[:60]
        await _refresh(message.bot, message.chat.id, state, g)
