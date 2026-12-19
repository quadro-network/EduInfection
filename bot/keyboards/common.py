from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from bot.i18n import menu_button, menu_labels, t, topic_label
from bot.services.words import PAGE_SIZE, WordView
from bot.topics import TOPIC_PROMPTS

BTN_CATALOG = menu_button("en", "catalog")
BTN_MY = menu_button("en", "my")
BTN_FAV = menu_button("en", "fav")
BTN_ADD = menu_button("en", "add")
BTN_CABINET = menu_button("en", "cabinet")
BTN_CARDS = menu_button("en", "cards")

MENU_BUTTONS = menu_labels()


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def main_menu(lang: str = "en") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=menu_button(lang, "cards"))],
            [KeyboardButton(text=menu_button(lang, "catalog")), KeyboardButton(text=menu_button(lang, "my"))],
            [KeyboardButton(text=menu_button(lang, "fav")), KeyboardButton(text=menu_button(lang, "add"))],
            [KeyboardButton(text=menu_button(lang, "cabinet"))],
        ],
        resize_keyboard=True,
        input_field_placeholder=t(lang, "main.placeholder"),
    )


def cancel_keyboard(lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[_btn(t(lang, "common.cancel"), "cancel")]])


def _list_label(kind: str, word: WordView) -> str:
    if kind == "a":
        text = f"{'✅ ' if word.in_list else ''}{word.term} — {word.translation}"
    else:
        marks = ("⭐" if word.is_favorite else "") + ("✍️" if word.is_own else "📚")
        text = f"{marks} {word.term} — {word.translation}"
    return text if len(text) <= 60 else text[:59] + "…"


def list_keyboard(kind: str, page: int, total: int, words: list[WordView]) -> InlineKeyboardMarkup:
    rows = [[_btn(_list_label(kind, w), f"W:{kind}:{page}:{w.id}")] for w in words]
    pages = max(1, -(-total // PAGE_SIZE))
    if pages > 1:
        rows.append(
            [
                _btn("⬅️", f"L:{kind}:{page - 1}") if page > 0 else _btn(" ", "noop"),
                _btn(f"{page + 1}/{pages}", "noop"),
                _btn("➡️", f"L:{kind}:{page + 1}") if page < pages - 1 else _btn(" ", "noop"),
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def word_card_keyboard(word: WordView, kind: str, page: int, lang: str = "en") -> InlineKeyboardMarkup:
    ctx = f"{kind}:{page}:{word.id}"
    rows = [
        [_btn(t(lang, "word.speak"), f"S:{word.id}")],
        [_btn(t(lang, "word.sentence"), f"T:{word.id}"), _btn(t(lang, "word.dialog"), f"DL:{word.id}")],
    ]
    if word.in_list:
        rows.append(
            [
                _btn(t(lang, "word.edit_translation"), f"E:{word.id}"),
                _btn(t(lang, "word.remove_fav") if word.is_favorite else t(lang, "word.add_fav"), f"F:{ctx}"),
            ]
        )
        rows.append([_btn(t(lang, "cards.add_to_folder"), f"af:{kind}:{page}:{word.id}")])
        rows.append([_btn(t(lang, "word.delete"), f"D:{ctx}")])
    else:
        rows.append([_btn(t(lang, "word.add_my"), f"A:{ctx}"), _btn(t(lang, "word.add_fav"), f"F:{ctx}")])
    rows.append([_btn(t(lang, "common.back_list"), f"L:{kind}:{page}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def delete_confirm_keyboard(kind: str, page: int, word_id: int, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _btn(t(lang, "word.delete_yes"), f"X:{kind}:{page}:{word_id}"),
                _btn(t(lang, "common.cancelled_alert"), f"W:{kind}:{page}:{word_id}"),
            ]
        ]
    )


def topics_keyboard(word_id: int, lang: str = "en") -> InlineKeyboardMarkup:
    presets = [_btn(topic_label(lang, key), f"G:{word_id}:{key}") for key in TOPIC_PROMPTS]
    rows = [presets[i : i + 2] for i in range(0, len(presets), 2)]
    rows.append([_btn(t(lang, "topic.custom"), f"C:{word_id}")])
    rows.append([_btn(t(lang, "common.back_word"), f"W:x:0:{word_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def dialog_topics_keyboard(word_id: int, labels: list[str], lang: str = "en") -> InlineKeyboardMarkup:
    rows = [[_btn(topic if len(topic) <= 48 else topic[:47] + "…", f"DT:{i}")] for i, topic in enumerate(labels[:6])]
    rows.append([_btn(t(lang, "dialog.refresh_topics"), f"DR:{word_id}")])
    rows.append([_btn(t(lang, "dialog.custom"), "DC")])
    rows.append([_btn(t(lang, "common.back_word"), f"W:x:0:{word_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def sentence_keyboard(sentence_id: int, word_id: int, lang: str = "en") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_btn(t(lang, "sentence.more"), f"R:{sentence_id}"), _btn(t(lang, "sentence.other_topic"), f"T:{word_id}")],
            [_btn(t(lang, "common.back_word"), f"W:x:0:{word_id}")],
        ]
    )
