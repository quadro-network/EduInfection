"""Attach existing words from a dump to a user (by telegram_id).

Example:
  python scripts/seed_user_words.py --telegram-id 1808835150 --limit 50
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
from bot.models import User, UserWord, Word


async def run(telegram_id: int, limit: int) -> None:
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.telegram_id == telegram_id))
        ).scalar_one_or_none()
        if user is None:
            raise SystemExit(f"User telegram_id={telegram_id} not found. Redeem a key first.")

        words = (
            await session.execute(
                select(Word).where(Word.added_by_user_id.is_(None)).order_by(Word.id).limit(limit)
            )
        ).scalars().all()
        added = 0
        for w in words:
            exists = (
                await session.execute(
                    select(UserWord.id).where(UserWord.user_id == user.id, UserWord.word_id == w.id)
                )
            ).scalar_one_or_none()
            if exists is None:
                session.add(UserWord(user_id=user.id, word_id=w.id, source="catalog", is_favorite=False))
                added += 1
        await session.commit()
        print(f"Linked {added} words to user #{user.id}")
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--telegram-id", type=int, required=True)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    asyncio.run(run(args.telegram_id, args.limit))
