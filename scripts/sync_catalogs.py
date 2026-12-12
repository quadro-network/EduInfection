"""Keep words / words_cn / words_vi in sync and fill their translations through the translator.

- creates missing words_cn / words_vi rows for every words.id (placeholder gloss = English term);
- translates placeholder glosses and glosses written in the wrong script;
- translates example sentences whose translation is missing, in the wrong language or keeps English words.

Glosses that pass the checks are never overwritten, so hand-curated data stays intact.

Example:
  python scripts/sync_catalogs.py --dry-run
  python scripts/sync_catalogs.py
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import select

from bot.db import SessionLocal, engine
from bot.models import Word, WordCn, WordVi
from bot.services import translator
from bot.services.textutil import script_ok, translation_ok
from bot.services.words import CATALOG_MODELS, is_placeholder

_CONCURRENCY = 4


def _gloss_ok(row, code: str) -> bool:
    return not is_placeholder(row) and script_ok(row.translation, code)


async def run(dry_run: bool) -> None:
    if not translator.enabled():
        raise SystemExit("No translator configured: set DEEPL_API_KEY or MYMEMORY_FALLBACK=true.")
    semaphore = asyncio.Semaphore(_CONCURRENCY)

    async def limited(coro):
        async with semaphore:
            return await coro

    async with SessionLocal() as session:
        masters = {w.id: w for w in (await session.execute(select(Word))).scalars()}
        created = 0
        for model in (WordCn, WordVi):
            existing = set((await session.execute(select(model.id))).scalars())
            for word_id, master in masters.items():
                if word_id in existing:
                    continue
                created += 1
                if not dry_run:
                    session.add(
                        model(
                            id=word_id,
                            word=master.word,
                            translation=master.word,
                            transcription=master.transcription,
                            used=master.used,
                            added_by_user_id=master.added_by_user_id,
                            example=master.example,
                        )
                    )
        if not dry_run:
            await session.flush()
        print(f"missing catalog rows: {created}")

        for code, model in CATALOG_MODELS.items():
            rows = list((await session.execute(select(model).order_by(model.id))).scalars())
            bad_glosses = [row for row in rows if not _gloss_ok(row, code)]
            bad_examples = [
                row for row in rows if row.example and not translation_ok(row.example, row.example_translation, code)
            ]
            print(f"[{code}] glosses to fix: {len(bad_glosses)}, example translations to fix: {len(bad_examples)}")
            if dry_run:
                for row in bad_glosses:
                    print(f"  gloss   #{row.id} {row.word!r}: {row.translation!r}")
                for row in bad_examples:
                    print(f"  example #{row.id} {row.example!r}: {row.example_translation!r}")
                continue

            glosses = await asyncio.gather(*(limited(translator.translate_term(row.word, code)) for row in bad_glosses))
            for row, gloss in zip(bad_glosses, glosses):
                if gloss:
                    row.translation = gloss
                else:
                    print(f"  ! no {code} gloss for #{row.id} {row.word!r}")

            examples = await asyncio.gather(
                *(limited(translator.translate(row.example, code)) for row in bad_examples)
            )
            for row, translation in zip(bad_examples, examples):
                row.example_translation = translation
                if translation is None:
                    print(f"  ! no {code} example translation for #{row.id}; cleared")
            await session.commit()
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="only report what would change")
    args = parser.parse_args()
    asyncio.run(run(args.dry_run))
