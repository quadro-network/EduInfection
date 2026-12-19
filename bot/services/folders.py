"""User/admin word folders (decks for Cards)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy import delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from bot.models import Folder, FolderWord, UserWord, Word


async def list_folders(session: AsyncSession, user_id: int) -> list[Folder]:
    rows = await session.execute(
        select(Folder).where(Folder.owner_user_id == user_id).order_by(Folder.title, Folder.id)
    )
    return list(rows.scalars().all())


async def folder_counts(session: AsyncSession, user_id: int) -> dict[int, int]:
    rows = await session.execute(
        select(FolderWord.folder_id, func.count())
        .join(Folder, Folder.id == FolderWord.folder_id)
        .where(Folder.owner_user_id == user_id)
        .group_by(FolderWord.folder_id)
    )
    return {int(fid): int(cnt) for fid, cnt in rows.all()}


async def get_folder(session: AsyncSession, user_id: int, folder_id: int) -> Folder | None:
    folder = await session.get(Folder, folder_id)
    if folder is None or folder.owner_user_id != user_id:
        return None
    return folder


async def create_folder(session: AsyncSession, user_id: int, title: str) -> Folder | None:
    title = " ".join(title.split())[:64]
    if not title:
        return None
    existing = (
        await session.execute(
            select(Folder).where(Folder.owner_user_id == user_id, Folder.title == title)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    folder = Folder(owner_user_id=user_id, title=title)
    session.add(folder)
    await session.commit()
    await session.refresh(folder)
    return folder


async def rename_folder(session: AsyncSession, user_id: int, folder_id: int, title: str) -> Folder | None:
    folder = await get_folder(session, user_id, folder_id)
    if folder is None:
        return None
    title = " ".join(title.split())[:64]
    if not title:
        return None
    clash = (
        await session.execute(
            select(Folder).where(
                Folder.owner_user_id == user_id,
                Folder.title == title,
                Folder.id != folder_id,
            )
        )
    ).scalar_one_or_none()
    if clash is not None:
        return None
    folder.title = title
    await session.commit()
    return folder


async def delete_folder(session: AsyncSession, user_id: int, folder_id: int) -> bool:
    folder = await get_folder(session, user_id, folder_id)
    if folder is None:
        return False
    await session.delete(folder)
    await session.commit()
    return True


async def add_word_to_folder(session: AsyncSession, user_id: int, folder_id: int, word_id: int) -> bool:
    folder = await get_folder(session, user_id, folder_id)
    if folder is None:
        return False
    word = await session.get(Word, word_id)
    if word is None:
        return False
    # ensure the word is on the user's list
    link = (
        await session.execute(
            select(UserWord).where(UserWord.user_id == user_id, UserWord.word_id == word_id)
        )
    ).scalar_one_or_none()
    if link is None:
        session.add(UserWord(user_id=user_id, word_id=word_id, source="catalog", is_favorite=False))
    existing = (
        await session.execute(
            select(FolderWord).where(FolderWord.folder_id == folder_id, FolderWord.word_id == word_id)
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(FolderWord(folder_id=folder_id, word_id=word_id))
    await session.commit()
    return True


async def remove_word_from_folder(session: AsyncSession, user_id: int, folder_id: int, word_id: int) -> bool:
    folder = await get_folder(session, user_id, folder_id)
    if folder is None:
        return False
    await session.execute(
        sql_delete(FolderWord).where(FolderWord.folder_id == folder_id, FolderWord.word_id == word_id)
    )
    await session.commit()
    return True


async def folder_word_ids(session: AsyncSession, user_id: int, folder_id: int) -> list[int]:
    folder = await get_folder(session, user_id, folder_id)
    if folder is None:
        return []
    rows = await session.execute(
        select(FolderWord.word_id).where(FolderWord.folder_id == folder_id).order_by(FolderWord.id)
    )
    return list(rows.scalars().all())
