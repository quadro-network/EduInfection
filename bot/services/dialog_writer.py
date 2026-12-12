"""Naturalization of mini-dialogs.

A dialog is built as a tiny scene, not a line exchange:
  1. scene plan — place, ticking clock (why it must be decided now), each character has their own goal;
  2. four-beat drama — setup → method argument → escalation → resolution;
  3. "robotic" speech filter — bureaucratic tone, professional jargon instead of character, joke explanations.

A cloud model writes the whole scene in one request (more coherent); a local one writes line by line on the same plan.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from difflib import SequenceMatcher

from bot.services import llm
from bot.services.llm_profiles import uses_cloud_for_content
from bot.services.textutil import clean_english, collapse_spaces

logger = logging.getLogger(__name__)

MIN_WORDS = 8
MAX_WORDS = 20
# how many times the study word must appear across the whole dialog
KEYWORD_MIN_USES = 2


@dataclass(frozen=True)
class Beat:
    name: str
    task: str


# Lines alternate: user, character, user, character.
BEATS: tuple[Beat, ...] = (
    Beat(
        "setup",
        "Setup. Name the problem and the deadline in plain spoken words, and push your own quick fix.",
    ),
    Beat(
        "pushback",
        "Conflict. Reject or twist that fix because of YOUR goal; argue for your own method with one concrete detail.",
    ),
    Beat(
        "escalation",
        "Escalation. The attempt just made things worse: say exactly what went wrong and how close the deadline is.",
    ),
    Beat(
        "resolution",
        "Resolution. Do something unexpected and concrete that solves it or creates a funny new problem. Short, punchy, final.",
    ),
)
DIALOG_LINES = len(BEATS)

STYLE_RULES: tuple[str, ...] = (
    "Casual spoken English, like two friends in a hurry: contractions, short clauses, interruptions are fine.",
    "Each line reacts to the exact words of the previous line and changes the situation.",
    "Show personality through what the character wants and how they react. "
    "Never mention their profession, never turn it into jargon jokes, never explain a joke.",
    "Concrete details: objects, numbers, people nearby, the clock. No abstract talk, no morals.",
    "No robotic or formal words: protocol, optimal, efficiency, units, parameters, initiate, commence, "
    "indeed, furthermore, fascinating.",
)

_ROBOTIC_RE = re.compile(
    r"\b(protocol|optim\w*|efficien\w*|calibrat\w*|parameters?|initiat\w*|commenc\w*|furthermore|indeed|"
    r"fascinating|integrated|maximum|units?\b|as an? (?:programmer|robot|ai|teacher|doctor)|"
    r"my (?:programming|personality|protocol)|just kidding|pun intended|get it\?|haha|ha ha)",
    re.IGNORECASE,
)

_GOOD_EXAMPLE = (
    "PLACE: a supermarket checkout\n"
    "URGENCY: the store closes in two minutes and the guard is locking the doors\n"
    "PROBLEM: the self-checkout freezes on five identical cans of soup\n"
    "USER_GOAL: grab anything and get out before the doors lock\n"
    "PARTNER_GOAL: keep all five cans, they are his whole weekend plan\n"
    "ESCALATION: every rescan makes the register louder and the guard comes over\n"
    "RESOLUTION: he scans one can five times as a weighed item\n"
    "1. Neo: Two minutes till closing. Drop the soup, grab some chips, and let's run!\n"
    "2. Max: No way, those five cans are my whole weekend. The machine just hates repeat scans.\n"
    "3. Neo: I don't care what it hates, the guard is already walking over with his keys.\n"
    "4. Max: Done. I scanned one can five times by weight. Pay before it calls a manager!"
)

_PLAN_FIELDS = ("PLACE", "URGENCY", "PROBLEM", "USER_GOAL", "PARTNER_GOAL", "ESCALATION", "RESOLUTION")
_PLAN_LINE_RE = re.compile(r"^\W*(" + "|".join(_PLAN_FIELDS) + r")\W*[:\-]\s*(.+)$", re.IGNORECASE)
_NUMBERED_LINE_RE = re.compile(r"^\s*\**\s*(\d)\s*[.)]\s*(.+)$")
_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]+")
_WORD_RE = re.compile(r"[A-Za-z']+")


@dataclass(frozen=True)
class ScenePlan:
    place: str
    urgency: str
    problem: str
    user_goal: str
    partner_goal: str
    escalation: str
    resolution: str

    def describe(self, user_name: str, partner_name: str) -> str:
        return (
            f"Place: {self.place}\n"
            f"Deadline: {self.urgency}\n"
            f"Problem: {self.problem}\n"
            f"{user_name} wants: {self.user_goal}\n"
            f"{partner_name} secretly wants: {self.partner_goal}\n"
            f"Escalation: {self.escalation}\n"
            f"Resolution: {self.resolution}"
        )


def _fallback_plan(topic: str) -> ScenePlan:
    return ScenePlan(
        place=f"a crowded place connected to {topic}",
        urgency="it closes in three minutes",
        problem=f"something about {topic} suddenly goes wrong",
        user_goal="fix it fast and leave on time",
        partner_goal="do it their own way and look clever",
        escalation="the quick fix makes everything louder and worse",
        resolution="an unexpected trick saves them at the last second",
    )


def _word_count(text: str) -> int:
    return len(_WORD_RE.findall(text))


def _first_word(text: str) -> str:
    match = _WORD_RE.search(text)
    return match.group(0).lower() if match else ""


def _contains_keyword(line: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word.lower())}", line.lower()) is not None


def _too_similar(line: str, history: list[str]) -> bool:
    return any(SequenceMatcher(None, text.lower(), line.lower()).ratio() > 0.6 for text in history)


def fit_line(line: str | None) -> str | None:
    """1-2 consecutive complete sentences within the word limit; ellipses and stray quotes removed."""
    if not line:
        return None
    text = re.sub(r"\s*(?:\.{2,}|…)\s*", ". ", line)
    text = re.sub(r"(?<![A-Za-z])'|'(?![A-Za-z])", "", text)
    text = re.sub(r"\*+|\([^)]*\)", "", text)
    text = collapse_spaces(text).strip()
    sentences = [collapse_spaces(part) for part in _SENTENCE_RE.findall(text)] or [text]
    sentences = [s for s in sentences if s[:1].isupper() or s[:1].isdigit()] or sentences[:1]
    for start in range(len(sentences)):
        chunk = sentences[start]
        for extra in sentences[start + 1 : start + 3]:
            if _word_count(chunk) >= MIN_WORDS:
                break
            chunk = f"{chunk} {extra}"
        if MIN_WORDS <= _word_count(chunk) <= MAX_WORDS:
            return chunk if chunk[-1:] in ".!?" else chunk + "."
    first = sentences[0]
    return first if first[-1:] in ".!?" else first + "."


def line_problem(line: str, *, word: str, history: list[str], need_keyword: bool) -> str | None:
    """Why a line was rejected (hint for the model retry) or None."""
    count = _word_count(line)
    if count < MIN_WORDS:
        return f"Too short. Write {MIN_WORDS}-{MAX_WORDS} words."
    if count > MAX_WORDS:
        return f"Too long. Use at most {MAX_WORDS} words."
    if "..." in line or "…" in line:
        return "No ellipses. Finish the thought."
    if line.rstrip()[-1:] not in ".!?":
        return "End with . ! or ?"
    robotic = _ROBOTIC_RE.search(line)
    if robotic:
        return f'"{robotic.group(0)}" sounds robotic. Say it like a real person in a hurry.'
    if _first_word(line) == _first_word(word):
        return f'Do not start the line with "{word}".'
    if need_keyword and not _contains_keyword(line, word):
        return f'Use the word "{word}" naturally in this line.'
    if history and _first_word(line) == _first_word(history[-1]):
        return "Do not start the same way as the previous line."
    if _too_similar(line, history):
        return "This repeats an earlier line. Move the scene forward."
    return None


def line_usable(line: str | None, *, word: str, history: list[str]) -> bool:
    """Soft bar for a fallback candidate: anything except length, repeats, robotic speech, and word-at-start."""
    if not line:
        return False
    return (
        MIN_WORDS <= _word_count(line) <= MAX_WORDS
        and "..." not in line
        and "…" not in line
        and not _ROBOTIC_RE.search(line)
        and _first_word(line) != _first_word(word)
        and not _too_similar(line, history)
    )


def fallback_line(index: int, word: str) -> str:
    lines = [
        f'Three minutes left, and I still can\'t say "{word}" without everyone staring at me.',
        "Relax, I've got a plan, but you have to do exactly what I say.",
        f'Great, your plan made it worse, and now even the cashier is laughing at "{word}".',
        f'Fine, I\'ll just say "{word}" louder and walk out like it was the plan.',
    ]
    return lines[index % len(lines)]


async def plan_scene(
    *, word: str, meaning: str, topic: str, user_name: str, partner_name: str, partner_traits: str
) -> ScenePlan:
    system = (
        "You plan a short comic scene for an English-learning dialogue.\n"
        "Realistic everyday place, a ticking clock, and two people who want DIFFERENT things "
        "and argue about the method.\n"
        "Reply with exactly these 7 lines, each starting with its label, each under 18 words:\n"
        "PLACE: concrete location\n"
        "URGENCY: why it must be solved right now (a concrete deadline)\n"
        "PROBLEM: what exactly goes wrong\n"
        "USER_GOAL: what the first person wants\n"
        "PARTNER_GOAL: the second person's hidden motive that clashes with the first person's method\n"
        "ESCALATION: how the first attempt makes things worse\n"
        "RESOLUTION: an unexpected way out or a funny new problem\n"
        "No dialogue, no extra text."
    )
    user = (
        f"First person: {user_name}. Second person: {partner_name} ({partner_traits}).\n"
        f"Topic: {topic}\n"
        f'The word "{word}" (meaning: {meaning}) must fit naturally into this scene.\n\n'
        "Example of the format (do not reuse its story):\n" + _GOOD_EXAMPLE.split("\n1.")[0]
    )
    for attempt in range(2):
        content = await llm._chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            max_tokens=260,
            temperature=0.85 + 0.1 * attempt,
            repeat_penalty=1.1,
            task="service",
        )
        fields: dict[str, str] = {}
        for raw in (content or "").splitlines():
            match = _PLAN_LINE_RE.match(raw.strip())
            if match:
                value = clean_english(match.group(2).strip(" \"'*"), max_len=200)
                if value:
                    fields.setdefault(match.group(1).upper(), value)
        if len(fields) >= 5:
            base = _fallback_plan(topic)
            return ScenePlan(
                place=fields.get("PLACE", base.place),
                urgency=fields.get("URGENCY", base.urgency),
                problem=fields.get("PROBLEM", base.problem),
                user_goal=fields.get("USER_GOAL", base.user_goal),
                partner_goal=fields.get("PARTNER_GOAL", base.partner_goal),
                escalation=fields.get("ESCALATION", base.escalation),
                resolution=fields.get("RESOLUTION", base.resolution),
            )
        logger.info("scene plan rejected (%s fields): %r", len(fields), content)
    return _fallback_plan(topic)


def _speaker(index: int, user_name: str, partner_name: str) -> tuple[str, str]:
    return (user_name, partner_name) if index % 2 == 0 else (partner_name, user_name)


def _dialog_problems(lines: list[str], word: str) -> list[str]:
    problems: list[str] = []
    for index, line in enumerate(lines):
        problem = line_problem(line, word=word, history=lines[:index], need_keyword=False)
        if problem:
            problems.append(f"Line {index + 1}: {problem}")
    uses = sum(_contains_keyword(line, word) for line in lines)
    if uses < KEYWORD_MIN_USES:
        problems.append(f'Use the word "{word}" in at least {KEYWORD_MIN_USES} different lines.')
    return problems


async def _write_whole(
    *, word: str, meaning: str, plan: ScenePlan, user_name: str, partner_name: str, partner_traits: str
) -> list[str] | None:
    """Whole scene in one request (cloud model): coherent plot, shared logic, single tone."""
    beats = "\n".join(
        f"{i + 1}. {_speaker(i, user_name, partner_name)[0]} — {beat.task}" for i, beat in enumerate(BEATS)
    )
    system = (
        "You are a sitcom writer creating a tiny scene for B1 English learners.\n"
        "The scene must have a goal, a ticking clock and a change: by the last line the situation is "
        "different from the first line.\n"
        "Both characters push their own goal and argue about HOW to solve the problem; "
        "they do not just exchange comments.\n"
        "Rules:\n- " + "\n- ".join(STYLE_RULES) + "\n"
        f"- Every line is {MIN_WORDS}-{MAX_WORDS} words, one or two sentences, ends with . ! or ?\n"
        f'- Use the word "{word}" (meaning: {meaning}) naturally in at least {KEYWORD_MIN_USES} lines, '
        "never as the first word of a line.\n"
        f"Reply with exactly {DIALOG_LINES} numbered lines in the form `N. Name: text`, nothing else.\n\n"
        "Example of the quality and tone (different story):\n" + _GOOD_EXAMPLE
    )
    user = (
        f"Scene plan:\n{plan.describe(user_name, partner_name)}\n\n"
        f"{partner_name}'s personality: {partner_traits}\n\n"
        f"Line by line:\n{beats}"
    )
    hint = ""
    for attempt in range(3):
        content = await llm._chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user + (f"\n\nFix these problems from your last draft:\n{hint}" if hint else "")},
            ],
            max_tokens=420,
            temperature=0.9 if attempt == 0 else 0.8,
        )
        lines: dict[int, str] = {}
        for raw in (content or "").splitlines():
            match = _NUMBERED_LINE_RE.match(raw)
            if not match:
                continue
            index = int(match.group(1)) - 1
            if 0 <= index < DIALOG_LINES and index not in lines:
                text = fit_line(llm.clean_dialog_line(match.group(2), user_name, partner_name))
                if text:
                    lines[index] = text
        if len(lines) == DIALOG_LINES:
            ordered = [lines[i] for i in range(DIALOG_LINES)]
            problems = _dialog_problems(ordered, word)
            if not problems:
                return ordered
            hint = "\n".join(problems)
            logger.info("dialog draft rejected: %s | %r", hint, ordered)
        else:
            hint = f"Write exactly {DIALOG_LINES} numbered lines."
    return None


async def _write_line(
    *,
    word: str,
    meaning: str,
    plan: ScenePlan,
    index: int,
    user_name: str,
    partner_name: str,
    partner_traits: str,
    history: list[str],
    need_keyword: bool,
    attempt: int,
    fix_hint: str | None,
) -> str | None:
    speaker, other = _speaker(index, user_name, partner_name)
    beat = BEATS[index % len(BEATS)]
    goal = plan.user_goal if speaker == user_name else plan.partner_goal
    rules = [
        *STYLE_RULES,
        f"{MIN_WORDS}-{MAX_WORDS} words, one or two sentences, ends with . ! or ?",
        f'Never start with "{word}".',
        f'Use the word "{word}" naturally.' if need_keyword else f'Use "{word}" only if it fits naturally.',
    ]
    if speaker == partner_name:
        rules.append(f"{partner_name}'s personality: {partner_traits}")
    if fix_hint:
        rules.append(f"Fix this: {fix_hint}")
    history_text = "\n".join(
        f"{_speaker(i, user_name, partner_name)[0]}: {text}" for i, text in enumerate(history)
    ) or "(scene starts now)"
    content = await llm._chat(
        [
            {
                "role": "system",
                "content": (
                    "You write ONE line of a tiny comic scene for English learners.\n"
                    "Return only the spoken words of the requested person: no name, no quotes, no stage directions.\n"
                    "Rules:\n- " + "\n- ".join(rules)
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Scene plan:\n{plan.describe(user_name, partner_name)}\n"
                    f'Keyword: "{word}" (meaning: {meaning})\n'
                    f"{speaker}'s goal: {goal}\n"
                    f"This line: {beat.task}\n\n"
                    f"Scene so far:\n{history_text}\n\n"
                    f"{speaker}:"
                ),
            },
        ],
        max_tokens=64,
        temperature=min(0.95, 0.75 + 0.1 * attempt),
        repeat_penalty=1.2,
        frequency_penalty=0.5,
        presence_penalty=0.3,
        stop=["\n", f"{other}:", f"{speaker}:", "User:"],
    )
    return fit_line(llm.clean_dialog_line(content, speaker, other))


async def _write_line_by_line(
    *,
    word: str,
    meaning: str,
    plan: ScenePlan,
    user_name: str,
    partner_name: str,
    partner_traits: str,
    on_line: Callable[[int], Awaitable[None]] | None,
) -> list[str]:
    attempts = 4 if uses_cloud_for_content() else 3
    history: list[str] = []
    for index in range(DIALOG_LINES):
        uses = sum(_contains_keyword(text, word) for text in history)
        lines_left_after = DIALOG_LINES - index - 1
        need_keyword = uses + lines_left_after < KEYWORD_MIN_USES
        line = backup = fix_hint = None
        for attempt in range(attempts):
            candidate = await _write_line(
                word=word,
                meaning=meaning,
                plan=plan,
                index=index,
                user_name=user_name,
                partner_name=partner_name,
                partner_traits=partner_traits,
                history=history,
                need_keyword=need_keyword,
                attempt=attempt,
                fix_hint=fix_hint,
            )
            if not candidate:
                continue
            fix_hint = line_problem(candidate, word=word, history=history, need_keyword=need_keyword)
            if fix_hint is None:
                line = candidate
                break
            if backup is None and line_usable(candidate, word=word, history=history):
                backup = candidate
            logger.info("dialog line %s rejected (%s): %r", index + 1, fix_hint, candidate)
        history.append(line or backup or fallback_line(index, word))
        if on_line is not None:
            await on_line(index + 1)
    return history


async def write_dialog(
    *,
    word: str,
    meaning: str,
    topic: str,
    user_name: str,
    partner_name: str,
    partner_traits: str,
    on_line: Callable[[int], Awaitable[None]] | None = None,
) -> list[str]:
    """Scene lines in order: even — user, odd — character."""
    meaning_text = await llm._english_context(meaning)
    plan = await plan_scene(
        word=word,
        meaning=meaning_text,
        topic=topic,
        user_name=user_name,
        partner_name=partner_name,
        partner_traits=partner_traits,
    )
    logger.info("dialog plan: %s", plan)
    if uses_cloud_for_content():
        lines = await _write_whole(
            word=word,
            meaning=meaning_text,
            plan=plan,
            user_name=user_name,
            partner_name=partner_name,
            partner_traits=partner_traits,
        )
        if lines:
            if on_line is not None:
                await on_line(len(lines))
            return lines
    return await _write_line_by_line(
        word=word,
        meaning=meaning_text,
        plan=plan,
        user_name=user_name,
        partner_name=partner_name,
        partner_traits=partner_traits,
        on_line=on_line,
    )
