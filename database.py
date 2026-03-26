from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean, ForeignKey, Date, Time, func
from datetime import datetime
from config import get_database_url

# Base class for all models
Base = declarative_base()

# Database engine and session
engine = create_async_engine("sqlite+aiosqlite:///./business_helper.db", echo=True)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# Models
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
    difficulty = Column(String(50))  # easy, medium, hard
    address = Column(String(300))
    people = Column(Text)  # JSON string of people involved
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
    training_type = Column(String(100), nullable=False)  # hockey, gym, etc.
    title = Column(String(200), nullable=False)
    description = Column(Text)
    training_date = Column(Date, nullable=False)
    training_time = Column(Time)
    location = Column(String(200))
    is_completed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=func.now())

# Database initialization
async def init_db():
    """Initialize database with all tables"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

# Dependency to get database session
async def get_db():
    """Get database session"""
    async with async_session() as session:
        try:
            yield session
        finally:
            await session.close()
