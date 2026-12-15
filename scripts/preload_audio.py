"""Preload EN TTS into shared assets/audio (idempotent).

Layout:
  assets/audio/en/{sonia|ryan}/word/{sha1}.mp3
  assets/audio/en/{sonia|ryan}/sentence/{sha1}.mp3
  assets/audio/en/{sonia|ryan}/combo/{word_sha1}_{sentence_sha1}.mp3

Combo = word + silent MP3 frames + sentence (built from the two clips, no extra TTS).
Re-runs skip existing non-empty files.

Examples (run on the server, not from this agent session):
  python scripts/preload_audio.py --dry-run
  python scripts/preload_audio.py
  python scripts/preload_audio.py --voices sonia,ryan --concurrency 2
  python scripts/preload_audio.py --limit 50
  python scripts/preload_audio.py --rebuild-combos   # re-glue every combo, reset its Telegram file_id
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import delete, select

from bot.config import get_settings
from bot.db import SessionLocal
from bot.models import AudioFileCache, Word
from bot.services.audio import (
    KIND_SENTENCE,
    KIND_WORD,
    clip_path,
    combo_path,
    ensure_clip,
    ensure_combo,
)
from bot.services.textutil import collapse_spaces
from bot.services.voice import VOICE_BY_ID, VOICE_ID_FEMALE, VOICE_ID_MALE

DEFAULT_VOICES = (VOICE_ID_FEMALE, VOICE_ID_MALE)


async def _one(
    term: str,
    example: str | None,
    voice_id: str,
    *,
    dry_run: bool,
    rebuild_combos: bool,
) -> tuple[int, int, int]:
    """Returns (generated, skipped, failed)."""
    generated = skipped = failed = 0
    jobs: list[tuple[str, str]] = [(KIND_WORD, term)]
    if example:
        jobs.append((KIND_SENTENCE, example))

    for kind, text in jobs:
        path = clip_path(kind, text, voice_id)
        if path.exists() and path.stat().st_size > 0:
            skipped += 1
            continue
        if dry_run:
            generated += 1
            continue
        try:
            await ensure_clip(text, kind, voice_id)
            generated += 1
        except Exception as exc:
            failed += 1
            print(f"FAIL {voice_id}/{kind}: {text[:60]!r} — {exc}", file=sys.stderr)

    if example:
        cpath = combo_path(term, example, voice_id)
        if not rebuild_combos and cpath.exists() and cpath.stat().st_size > 0:
            skipped += 1
        elif dry_run:
            generated += 1
        else:
            try:
                await ensure_combo(term, example, voice_id, rebuild=rebuild_combos)
                generated += 1
            except Exception as exc:
                failed += 1
                print(f"FAIL {voice_id}/combo: {term[:40]!r} — {exc}", file=sys.stderr)

    return generated, skipped, failed


async def run(
    *, voices: list[str], concurrency: int, limit: int | None, dry_run: bool, rebuild_combos: bool
) -> None:
    for vid in voices:
        if vid not in VOICE_BY_ID:
            raise SystemExit(f"Unknown voice id {vid!r}; choose from {', '.join(VOICE_BY_ID)}")

    settings = get_settings()
    print(f"assets: {settings.assets_audio_dir}")
    print(
        f"voices: {', '.join(voices)}  pause_ms={settings.tts_pause_ms}  "
        f"dry_run={dry_run}  rebuild_combos={rebuild_combos}"
    )

    async with SessionLocal() as session:
        rows = (await session.execute(select(Word.word, Word.example).order_by(Word.id))).all()
        if rebuild_combos and not dry_run:
            # combo files change in place, so their old Telegram uploads must not be reused
            for vid in voices:
                await session.execute(
                    delete(AudioFileCache).where(AudioFileCache.storage_key.like(f"en/{vid}/combo/%"))
                )
            await session.commit()

    items: list[tuple[str, str | None]] = []
    seen: set[str] = set()
    for raw_term, raw_ex in rows:
        term = collapse_spaces(raw_term or "")
        if not term:
            continue
        key = term.casefold()
        if key in seen:
            continue
        seen.add(key)
        example = collapse_spaces(raw_ex or "") or None
        items.append((term, example))
        if limit is not None and len(items) >= limit:
            break

    print(f"catalog terms: {len(items)} (unique)")

    sem = asyncio.Semaphore(max(1, concurrency))
    totals = [0, 0, 0]

    async def worker(term: str, example: str | None, vid: str) -> None:
        async with sem:
            g, s, f = await _one(term, example, vid, dry_run=dry_run, rebuild_combos=rebuild_combos)
            totals[0] += g
            totals[1] += s
            totals[2] += f

    tasks = [worker(term, example, vid) for term, example in items for vid in voices]
    # Progress in batches to avoid huge gather memory spikes on huge catalogs
    batch = 200
    for i in range(0, len(tasks), batch):
        await asyncio.gather(*tasks[i : i + batch])
        done = min(i + batch, len(tasks))
        print(f"progress {done}/{len(tasks)}  gen={totals[0]} skip={totals[1]} fail={totals[2]}")

    print(f"done: generated={totals[0]} skipped={totals[1]} failed={totals[2]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Preload shared EN TTS assets (idempotent).")
    parser.add_argument(
        "--voices",
        default=",".join(DEFAULT_VOICES),
        help=f"Comma-separated voice ids (default: {','.join(DEFAULT_VOICES)})",
    )
    parser.add_argument("--concurrency", type=int, default=2, help="Parallel TTS jobs (default 2)")
    parser.add_argument("--limit", type=int, default=None, help="Max unique terms (debug)")
    parser.add_argument("--dry-run", action="store_true", help="Count missing files only")
    parser.add_argument(
        "--rebuild-combos",
        action="store_true",
        help="Re-glue every combo from existing word/sentence clips and reset their Telegram file_id",
    )
    args = parser.parse_args()
    voices = [v.strip() for v in args.voices.split(",") if v.strip()]
    asyncio.run(
        run(
            voices=voices,
            concurrency=args.concurrency,
            limit=args.limit,
            dry_run=args.dry_run,
            rebuild_combos=args.rebuild_combos,
        )
    )


if __name__ == "__main__":
    main()
