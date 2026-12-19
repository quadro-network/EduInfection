from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, nullable=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    user_type: Mapped[str] = mapped_column(String(32), default="user")
    # female | male — TTS voice (edge-tts)
    voice_gender: Mapped[str] = mapped_column(String(8), default="female")
    ui_lang: Mapped[str] = mapped_column(String(8), default="en")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AccessKey(Base):
    __tablename__ = "access_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key_code: Mapped[str] = mapped_column(String(64), unique=True)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    redeemed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    redeemed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class WordCategory(Base):
    __tablename__ = "word_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(32), unique=True)
    name_ru: Mapped[str] = mapped_column(String(64))
    name_en: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(16), default="other")  # it | general | other
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Word(Base):
    __tablename__ = "words"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    word: Mapped[str] = mapped_column(String(100))
    translation: Mapped[str] = mapped_column(String(255))
    transcription: Mapped[str | None] = mapped_column(String(128), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    # NULL = shared catalog; otherwise the word was added by a user
    added_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    category_id: Mapped[int] = mapped_column(ForeignKey("word_categories.id"), default=1)
    # example sentence for cards, generated once
    example: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_translation: Mapped[str | None] = mapped_column(Text, nullable=True)


class WordCn(Base):
    """Chinese gloss catalog: one row per words.id (same id, same English term)."""

    __tablename__ = "words_cn"

    id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True, autoincrement=False
    )
    word: Mapped[str] = mapped_column(String(100))
    translation: Mapped[str] = mapped_column(String(255))
    transcription: Mapped[str | None] = mapped_column(String(128), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    added_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    example: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_translation: Mapped[str | None] = mapped_column(Text, nullable=True)


class WordVi(Base):
    """Vietnamese gloss catalog: one row per words.id (same id, same English term)."""

    __tablename__ = "words_vi"

    id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True, autoincrement=False
    )
    word: Mapped[str] = mapped_column(String(100))
    translation: Mapped[str] = mapped_column(String(255))
    transcription: Mapped[str | None] = mapped_column(String(128), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    added_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    example: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_translation: Mapped[str | None] = mapped_column(Text, nullable=True)


class WordGeneral(Base):
    """Starter general catalog (~1000 common words) for Course · General."""

    __tablename__ = "words_general"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    word: Mapped[str] = mapped_column(String(100))
    translation: Mapped[str] = mapped_column(String(255))
    transcription: Mapped[str | None] = mapped_column(String(128), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    example: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_translation: Mapped[str | None] = mapped_column(Text, nullable=True)


class WordGeneralCn(Base):
    __tablename__ = "words_general_cn"

    id: Mapped[int] = mapped_column(
        ForeignKey("words_general.id", ondelete="CASCADE", onupdate="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    word: Mapped[str] = mapped_column(String(100))
    translation: Mapped[str] = mapped_column(String(255))
    transcription: Mapped[str | None] = mapped_column(String(128), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    example: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_translation: Mapped[str | None] = mapped_column(Text, nullable=True)


class WordGeneralVi(Base):
    __tablename__ = "words_general_vi"

    id: Mapped[int] = mapped_column(
        ForeignKey("words_general.id", ondelete="CASCADE", onupdate="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    word: Mapped[str] = mapped_column(String(100))
    translation: Mapped[str] = mapped_column(String(255))
    transcription: Mapped[str | None] = mapped_column(String(128), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    example: Mapped[str | None] = mapped_column(Text, nullable=True)
    example_translation: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserWord(Base):
    __tablename__ = "user_words"
    __table_args__ = (UniqueConstraint("user_id", "word_id", name="uq_user_word"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id", ondelete="CASCADE"))
    # user's personal translation; overrides the catalog gloss of the same language only
    translation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    translation_lang: Mapped[str | None] = mapped_column(String(8), nullable=True)
    # own = added by the user, catalog = taken from the shared dictionary
    source: Mapped[str] = mapped_column(String(16), default="catalog")
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Folder(Base):
    __tablename__ = "folders"
    __table_args__ = (UniqueConstraint("owner_user_id", "title", name="uq_folders_owner_title"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class FolderWord(Base):
    __tablename__ = "folder_words"
    __table_args__ = (UniqueConstraint("folder_id", "word_id", name="uq_folder_word"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    folder_id: Mapped[int] = mapped_column(ForeignKey("folders.id", ondelete="CASCADE"))
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class CardProgress(Base):
    """Result of a lesson stage (stage 1..6) or mini-test (stage 7, lesson = test number)."""

    __tablename__ = "card_progress"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "source_type", "source_id", "lesson", "stage", name="uq_card_progress_source"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # general | my | folder | category
    source_type: Mapped[str] = mapped_column(String(16))
    # 0 for general/my; folder_id or category_id otherwise
    source_id: Mapped[int] = mapped_column(Integer, default=0)
    # legacy column kept nullable after migration
    course: Mapped[str | None] = mapped_column(String(32), nullable=True)
    lesson: Mapped[int] = mapped_column(Integer)
    stage: Mapped[int] = mapped_column(Integer)
    score: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class WordStatus(Base):
    """known = marked as known, learned = completed a lesson with the word."""

    __tablename__ = "word_status"
    __table_args__ = (UniqueConstraint("user_id", "catalog", "word_id", name="uq_word_status_catalog"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # words = admin/user catalog; general = words_general*
    catalog: Mapped[str] = mapped_column(String(16), default="words")
    word_id: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class TopicText(Base):
    """Cached 5-sentence reading text for a mini-test / lesson slice."""

    __tablename__ = "topic_texts"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "source_type", "source_id", "kind", "ref", "lang", name="uq_topic_text"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    source_type: Mapped[str] = mapped_column(String(16))
    source_id: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(16), default="test")
    ref: Mapped[int] = mapped_column(Integer)
    lang: Mapped[str] = mapped_column(String(8), default="en")
    text: Mapped[str] = mapped_column(Text)
    translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class WordTopic(Base):
    __tablename__ = "word_topics"
    __table_args__ = (UniqueConstraint("user_id", "word_id", "lang", name="uq_word_topic"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id", ondelete="CASCADE"))
    lang: Mapped[str] = mapped_column(String(8))
    topics_json: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class GeneratedSentence(Base):
    __tablename__ = "generated_sentences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id", ondelete="CASCADE"))
    topic: Mapped[str] = mapped_column(String(128))
    sentence: Mapped[str] = mapped_column(Text)
    translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Dialog(Base):
    __tablename__ = "dialogs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id", ondelete="CASCADE"))
    topic: Mapped[str] = mapped_column(String(128))
    character_name: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class DialogLine(Base):
    __tablename__ = "dialog_lines"
    __table_args__ = (UniqueConstraint("dialog_id", "line_no", name="uq_dialog_line"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dialog_id: Mapped[int] = mapped_column(ForeignKey("dialogs.id", ondelete="CASCADE"))
    line_no: Mapped[int] = mapped_column(Integer)
    speaker: Mapped[str] = mapped_column(String(96))
    text: Mapped[str] = mapped_column(Text)
    translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    voice: Mapped[str | None] = mapped_column(String(128), nullable=True)


class AudioFileCache(Base):
    """Telegram file_id for a shared asset under assets/audio (no re-upload)."""

    __tablename__ = "audio_file_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # path relative to assets/audio, e.g. en/sonia/combo/abc_def.mp3
    storage_key: Mapped[str] = mapped_column(String(255), unique=True)
    telegram_file_id: Mapped[str] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
