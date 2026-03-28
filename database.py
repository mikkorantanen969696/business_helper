from pathlib import Path

from sqlalchemy import Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text, Time, func
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from config import get_database_url, settings

Base = declarative_base()


def _resolve_engine_url(url: str) -> str:
    """SQLite: абсолютный путь от каталога проекта, чтобы БД не зависела от cwd."""
    prefix = "sqlite+aiosqlite:///"
    if not url.startswith(prefix):
        return url
    path_part = url[len(prefix) :].lstrip("/")
    raw = Path(path_part)
    if not raw.is_absolute():
        raw = Path(__file__).resolve().parent / path_part
    raw.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite+aiosqlite:///{raw.resolve().as_posix()}"


_engine_url = _resolve_engine_url(get_database_url())
engine = create_async_engine(_engine_url, echo=settings.is_debug)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    telegram_id = Column(Integer, unique=True, nullable=False)
    username = Column(String(100))
    first_name = Column(String(100))
    last_name = Column(String(100))
    created_at = Column(DateTime, default=func.now())
    is_active = Column(Boolean, default=True)


class Reminder(Base):
    __tablename__ = "reminders"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text)
    reminder_date = Column(Date, nullable=False)
    reminder_time = Column(Time)
    location = Column(String(200))
    difficulty = Column(String(50))
    address = Column(String(300))
    people = Column(Text)
    is_completed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.now())
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now())


class Friend(Base):
    __tablename__ = "friends"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    full_name = Column(String(200), nullable=False)
    birth_date = Column(Date)
    city = Column(String(100))
    notes = Column(Text)
    description = Column(Text)
    created_at = Column(DateTime, default=func.now())


class FriendConnection(Base):
    __tablename__ = "friend_connections"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    friend1_id = Column(Integer, ForeignKey("friends.id"), nullable=False)
    friend2_id = Column(Integer, ForeignKey("friends.id"), nullable=False)
    created_at = Column(DateTime, default=func.now())


class Training(Base):
    __tablename__ = "trainings"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    training_type = Column(String(100), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text)
    training_date = Column(Date, nullable=False)
    training_time = Column(Time)
    location = Column(String(200))
    is_completed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.now())


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()
