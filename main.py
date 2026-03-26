import asyncio
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from aiogram import Bot, Dispatcher, Router, types, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean, ForeignKey, Date, Time
from sqlalchemy.sql import func
from pydantic_settings import BaseSettings
from dateutil import relativedelta
import pytz
from typing import Optional, List
import openpyxl
from io import BytesIO
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.date import DateTrigger
import aiofiles

# Import our modules
from config import settings
from database import init_db, async_session, User, Reminder, Friend, Training
from handlers import router
from scheduler import init_scheduler
from utils import get_current_time

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# FSM States
class ReminderStates(StatesGroup):
    title = State()
    description = State()
    date = State()
    time = State()
    location = State()
    difficulty = State()
    address = State()

class FriendStates(StatesGroup):
    full_name = State()
    birth_date = State()
    city = State()
    notes = State()
    description = State()

class TrainingStates(StatesGroup):
    training_type = State()
    title = State()
    description = State()
    date = State()
    time = State()
    location = State()

# Bot setup
bot = Bot(
    token=settings.bot_token,
    default=DefaultBotProperties(
        parse_mode=ParseMode.HTML,
        disable_notification=False
    )
)

dp = Dispatcher(storage=MemoryStorage())
router = Router()
scheduler = AsyncIOScheduler()

# Helper functions
async def get_user(session: AsyncSession, telegram_id: int) -> Optional[User]:
    from sqlalchemy import select
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    return result.scalar_one_or_none()

async def create_user_if_not_exists(session: AsyncSession, telegram_id: int, message: Message) -> User:
    user = await get_user(session, telegram_id)
    if not user:
        user = User(
            telegram_id=telegram_id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
    return user

def get_calendar_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 Календарь", callback_data="calendar")
    builder.button(text="➕ Создать напоминание", callback_data="create_reminder")
    builder.button(text="👥 Друзья", callback_data="friends")
    builder.button(text="🏒 Тренировки", callback_data="trainings")
    builder.button(text="📊 Статистика", callback_data="statistics")
    builder.adjust(2)
    return builder.as_markup()

def get_difficulty_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🟢 Легко", callback_data="difficulty_easy")
    builder.button(text="🟡 Средне", callback_data="difficulty_medium")
    builder.button(text="🔴 Сложно", callback_data="difficulty_hard")
    builder.adjust(1)
    return builder.as_markup()

def get_training_types_keyboard() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="🏒 Хоккей", callback_data="training_hockey")
    builder.button(text="💪 Спортзал", callback_data="training_gym")
    builder.button(text="🏃 Бег", callback_data="training_running")
    builder.button(text="🎮 Игры", callback_data="training_games")
    builder.button(text="⚽ Футбол", callback_data="training_football")
    builder.adjust(2)
    return builder.as_markup()

# Handlers
@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession):
    if message.from_user.id != settings.owner_id:
        await message.answer("❌ Этот бот доступен только для владельца.")
        return
    
    user = await create_user_if_not_exists(session, message.from_user.id, message)
    
    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n\n"
        f"Добро пожаловать в твоего личного ежедневника! 📝\n\n"
        f"Здесь ты можешь управлять своими задачами, напоминаниями, "
        f"отслеживать тренировки и хранить информацию о друзьях.\n\n"
        f"Выбери действие:",
        reply_markup=get_calendar_keyboard()
    )

@router.callback_query(F.data == "calendar")
async def show_calendar(callback: CallbackQuery, session: AsyncSession):
    from sqlalchemy import select, func
    from datetime import date, timedelta
    
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    # Get reminders for current month
    today = date.today()
    first_day = today.replace(day=1)
    if today.month == 12:
        last_day = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
    else:
        last_day = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
    
    result = await session.execute(
        select(Reminder.reminder_date, func.count(Reminder.id))
        .where(Reminder.user_id == user.id)
        .where(Reminder.reminder_date >= first_day)
        .where(Reminder.reminder_date <= last_day)
        .where(Reminder.is_completed == False)
        .group_by(Reminder.reminder_date)
    )
    
    reminders_by_date = dict(result.all())
    
    # Build calendar
    calendar_text = f"📅 Календарь на {today.strftime('%B %Y')}\n\n"
    
    for day in range(1, last_day.day + 1):
        current_date = today.replace(day=day)
        reminders_count = reminders_by_date.get(current_date, 0)
        
        if reminders_count == 0:
            emoji = "🟩"
        elif reminders_count <= 3:
            emoji = "🟨"
        else:
            emoji = "🟥"
        
        calendar_text += f"{day:02d}/{today.month:02d} {emoji} ({reminders_count} задач)\n"
    
    await callback.message.edit_text(calendar_text, reply_markup=get_calendar_keyboard())

@router.callback_query(F.data == "create_reminder")
async def start_create_reminder(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "📝 Создание нового напоминания\n\n"
        "Введите заголовок напоминания:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
        )
    )
    await state.set_state(ReminderStates.title)

@router.message(ReminderStates.title)
async def process_reminder_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await message.answer(
        "📝 Введите описание напоминания (или отправьте '-', чтобы пропустить):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
        )
    )
    await state.set_state(ReminderStates.description)

@router.message(ReminderStates.description)
async def process_reminder_description(message: Message, state: FSMContext):
    description = message.text if message.text != "-" else None
    await state.update_data(description=description)
    await message.answer(
        "📅 Введите дату напоминания (в формате ДД.ММ.ГГГГ):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
        )
    )
    await state.set_state(ReminderStates.date)

@router.message(ReminderStates.date)
async def process_reminder_date(message: Message, state: FSMContext):
    try:
        reminder_date = datetime.strptime(message.text, "%d.%m.%Y").date()
        await state.update_data(reminder_date=reminder_date)
        await message.answer(
            "⏰ Введите время напоминания (в формате ЧЧ:ММ или отправьте '-', чтобы пропустить):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
            )
        )
        await state.set_state(ReminderStates.time)
    except ValueError:
        await message.answer(
            "❌ Неверный формат даты. Попробуйте еще раз (ДД.ММ.ГГГГ):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
            )
        )

@router.message(ReminderStates.time)
async def process_reminder_time(message: Message, state: FSMContext):
    try:
        if message.text == "-":
            reminder_time = None
        else:
            reminder_time = datetime.strptime(message.text, "%H:%M").time()
        
        await state.update_data(reminder_time=reminder_time)
        await message.answer(
            "📍 Введите место проведения (или отправьте '-', чтобы пропустить):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
            )
        )
        await state.set_state(ReminderStates.location)
    except ValueError:
        await message.answer(
            "❌ Неверный формат времени. Попробуйте еще раз (ЧЧ:ММ):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
            )
        )

@router.message(ReminderStates.location)
async def process_reminder_location(message: Message, state: FSMContext):
    location = message.text if message.text != "-" else None
    await state.update_data(location=location)
    
    await message.answer(
        "💪 Выберите сложность задачи:",
        reply_markup=get_difficulty_keyboard()
    )
    await state.set_state(ReminderStates.difficulty)

@router.callback_query(F.data.startswith("difficulty_"))
async def process_reminder_difficulty(callback: CallbackQuery, state: FSMContext):
    difficulty_map = {
        "difficulty_easy": "easy",
        "difficulty_medium": "medium", 
        "difficulty_hard": "hard"
    }
    
    difficulty = difficulty_map[callback.data]
    await state.update_data(difficulty=difficulty)
    
    await callback.message.edit_text(
        "🏠 Введите адрес (или отправьте '-', чтобы пропустить):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
        )
    )
    await state.set_state(ReminderStates.address)

@router.message(ReminderStates.address)
async def process_reminder_address(message: Message, state: FSMContext, session: AsyncSession):
    address = message.text if message.text != "-" else None
    await state.update_data(address=address)
    
    data = await state.get_data()
    user = await get_user(session, message.from_user.id)
    
    reminder = Reminder(
        user_id=user.id,
        title=data["title"],
        description=data.get("description"),
        reminder_date=data["reminder_date"],
        reminder_time=data.get("reminder_time"),
        location=data.get("location"),
        difficulty=data["difficulty"],
        address=address
    )
    
    session.add(reminder)
    await session.commit()
    
    await message.answer(
        f"✅ Напоминание создано!\n\n"
        f"📝 {data['title']}\n"
        f"📅 {data['reminder_date'].strftime('%d.%m.%Y')}\n"
        f"⏰ {data.get('reminder_time', 'Время не указано')}\n"
        f"📍 {data.get('location', 'Место не указано')}\n"
        f"💪 {data['difficulty']}\n"
        f"🏠 {address or 'Адрес не указан'}",
        reply_markup=get_calendar_keyboard()
    )
    
    await state.clear()

@router.callback_query(F.data == "friends")
async def show_friends_menu(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="👥 Список друзей", callback_data="friends_list")
    builder.button(text="➕ Добавить друга", callback_data="add_friend")
    builder.button(text="📂 Импорт из Excel", callback_data="import_friends")
    builder.button(text="🔔 День рождения сегодня", callback_data="birthday_today")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(2)
    
    await callback.message.edit_text(
        "👥 Управление друзьями\n\n"
        "Здесь ты можешь добавлять друзей, просматривать их информацию "
        "и получать напоминания о днях рождения.",
        reply_markup=builder.as_markup()
    )

@router.callback_query(F.data == "add_friend")
async def start_add_friend(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "👥 Добавление нового друга\n\n"
        "Введите полное имя друга:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="friends")]]
        )
    )
    await state.set_state(FriendStates.full_name)

@router.message(FriendStates.full_name)
async def process_friend_name(message: Message, state: FSMContext):
    await state.update_data(full_name=message.text)
    await message.answer(
        "🎂 Введите дату рождения (ДД.ММ.ГГГГ или отправьте '-', чтобы пропустить):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="friends")]]
        )
    )
    await state.set_state(FriendStates.birth_date)

@router.message(FriendStates.birth_date)
async def process_friend_birth_date(message: Message, state: FSMContext):
    try:
        if message.text == "-":
            birth_date = None
        else:
            birth_date = datetime.strptime(message.text, "%d.%m.%Y").date()
        
        await state.update_data(birth_date=birth_date)
        await message.answer(
            "🏙️ Введите город (или отправьте '-', чтобы пропустить):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="friends")]]
            )
        )
        await state.set_state(FriendStates.city)
    except ValueError:
        await message.answer(
            "❌ Неверный формат даты. Попробуйте еще раз (ДД.ММ.ГГГГ):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="friends")]]
            )
        )

@router.message(FriendStates.city)
async def process_friend_city(message: Message, state: FSMContext):
    city = message.text if message.text != "-" else None
    await state.update_data(city=city)
    
    await message.answer(
        "📝 Введите заметки о друге (или отправьте '-', чтобы пропустить):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="friends")]]
        )
    )
    await state.set_state(FriendStates.notes)

@router.message(FriendStates.notes)
async def process_friend_notes(message: Message, state: FSMContext):
    notes = message.text if message.text != "-" else None
    await state.update_data(notes=notes)
    
    await message.answer(
        "📄 Введите описание друга (или отправьте '-', чтобы пропустить):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="friends")]]
        )
    )
    await state.set_state(FriendStates.description)

@router.message(FriendStates.description)
async def process_friend_description(message: Message, state: FSMContext, session: AsyncSession):
    description = message.text if message.text != "-" else None
    await state.update_data(description=description)
    
    data = await state.get_data()
    user = await get_user(session, message.from_user.id)
    
    friend = Friend(
        user_id=user.id,
        full_name=data["full_name"],
        birth_date=data.get("birth_date"),
        city=data.get("city"),
        notes=data.get("notes"),
        description=description
    )
    
    session.add(friend)
    await session.commit()
    
    await message.answer(
        f"✅ Друг добавлен!\n\n"
        f"👥 {data['full_name']}\n"
        f"🎂 {data.get('birth_date', 'Дата рождения не указана')}\n"
        f"🏙️ {data.get('city', 'Город не указан')}\n"
        f"📝 {data.get('notes', 'Заметок нет')}\n"
        f"📄 {description or 'Описание отсутствует'}",
        reply_markup=get_calendar_keyboard()
    )
    
    await state.clear()

@router.callback_query(F.data == "trainings")
async def show_trainings_menu(callback: CallbackQuery):
    builder = InlineKeyboardBuilder()
    builder.button(text="🏒 Хоккей", callback_data="training_hockey")
    builder.button(text="💪 Спортзал", callback_data="training_gym")
    builder.button(text="🏃 Бег", callback_data="training_running")
    builder.button(text="🎮 Игры", callback_data="training_games")
    builder.button(text="📊 Статистика тренировок", callback_data="training_stats")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(2)
    
    await callback.message.edit_text(
        "🏆 Тренировки и активность\n\n"
        "Отслеживай свои тренировки, игры и спортивные достижения!",
        reply_markup=builder.as_markup()
    )

@router.callback_query(F.data.startswith("training_"))
async def start_add_training(callback: CallbackQuery, state: FSMContext):
    training_types = {
        "training_hockey": "Хоккей",
        "training_gym": "Спортзал", 
        "training_running": "Бег",
        "training_games": "Игры",
        "training_football": "Футбол"
    }
    
    training_type = training_types.get(callback.data, callback.data.replace("training_", ""))
    
    await state.update_data(training_type=training_type)
    await callback.message.edit_text(
        f"🏆 Добавление тренировки: {training_type}\n\n"
        f"Введите название тренировки:",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="trainings")]]
        )
    )
    await state.set_state(TrainingStates.training_type)

@router.message(TrainingStates.training_type)
async def process_training_title(message: Message, state: FSMContext):
    await state.update_data(title=message.text)
    await message.answer(
        "📝 Введите описание тренировки (или отправьте '-', чтобы пропустить):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="trainings")]]
        )
    )
    await state.set_state(TrainingStates.title)

@router.message(TrainingStates.title)
async def process_training_description(message: Message, state: FSMContext):
    description = message.text if message.text != "-" else None
    await state.update_data(description=description)
    
    await message.answer(
        "📅 Введите дату тренировки (ДД.ММ.ГГГГ):",
        reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="trainings")]]
        )
    )
    await state.set_state(TrainingStates.description)

@router.message(TrainingStates.description)
async def process_training_date(message: Message, state: FSMContext):
    try:
        training_date = datetime.strptime(message.text, "%d.%m.%Y").date()
        await state.update_data(training_date=training_date)
        
        await message.answer(
            "⏰ Введите время тренировки (ЧЧ:ММ или отправьте '-', чтобы пропустить):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="trainings")]]
            )
        )
        await state.set_state(TrainingStates.date)
    except ValueError:
        await message.answer(
            "❌ Неверный формат даты. Попробуйте еще раз (ДД.ММ.ГГГГ):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="trainings")]]
            )
        )

@router.message(TrainingStates.date)
async def process_training_time(message: Message, state: FSMContext):
    try:
        if message.text == "-":
            training_time = None
        else:
            training_time = datetime.strptime(message.text, "%H:%M").time()
        
        await state.update_data(training_time=training_time)
        
        await message.answer(
            "📍 Введите место проведения (или отправьте '-', чтобы пропустить):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="trainings")]]
            )
        )
        await state.set_state(TrainingStates.time)
    except ValueError:
        await message.answer(
            "❌ Неверный формат времени. Попробуйте еще раз (ЧЧ:ММ):",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="trainings")]]
            )
        )

@router.message(TrainingStates.time)
async def process_training_location(message: Message, state: FSMContext, session: AsyncSession):
    location = message.text if message.text != "-" else None
    await state.update_data(location=location)
    
    data = await state.get_data()
    user = await get_user(session, message.from_user.id)
    
    training = Training(
        user_id=user.id,
        training_type=data["training_type"],
        title=data["title"],
        description=data.get("description"),
        training_date=data["training_date"],
        training_time=data.get("training_time"),
        location=location
    )
    
    session.add(training)
    await session.commit()
    
    await message.answer(
        f"✅ Тренировка добавлена!\n\n"
        f"🏆 {data['training_type']}\n"
        f"📝 {data['title']}\n"
        f"📅 {data['training_date'].strftime('%d.%m.%Y')}\n"
        f"⏰ {data.get('training_time', 'Время не указано')}\n"
        f"📍 {location or 'Место не указано'}",
        reply_markup=get_calendar_keyboard()
    )
    
    await state.clear()

@router.callback_query(F.data == "statistics")
async def show_statistics(callback: CallbackQuery, session: AsyncSession):
    from sqlalchemy import select, func
    
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    # Get statistics
    reminders_result = await session.execute(
        select(func.count(Reminder.id), 
               func.sum(func.case((Reminder.is_completed == True, 1), else_=0)))
        .where(Reminder.user_id == user.id)
    )
    total_reminders, completed_reminders = reminders_result.first()
    
    trainings_result = await session.execute(
        select(func.count(Training.id),
               func.sum(func.case((Training.is_completed == True, 1), else_=0)))
        .where(Training.user_id == user.id)
    )
    total_trainings, completed_trainings = trainings_result.first()
    
    friends_result = await session.execute(
        select(func.count(Friend.id))
        .where(Friend.user_id == user.id)
    )
    total_friends = friends_result.scalar()
    
    completion_rate = (completed_reminders / total_reminders * 100) if total_reminders > 0 else 0
    
    stats_text = (
        f"📊 Твоя статистика\n\n"
        f"📝 Напоминания: {completed_reminders}/{total_reminders} выполнено ({completion_rate:.1f}%)\n"
        f"🏆 Тренировки: {completed_trainings}/{total_trainings} выполнено\n"
        f"👥 Друзья: {total_friends} в списке\n\n"
        f"💪 Продолжай в том же духе!"
    )
    
    builder = InlineKeyboardBuilder()
    builder.button(text="📈 Детальная статистика", callback_data="detailed_stats")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(1)
    
    await callback.message.edit_text(stats_text, reply_markup=builder.as_markup())

@router.callback_query(F.data == "cancel")
async def cancel_action(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "❌ Действие отменено",
        reply_markup=get_calendar_keyboard()
    )

@router.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "🏠 Главное меню",
        reply_markup=get_calendar_keyboard()
    )

# Middleware for database session
async def session_middleware(handler, event, data):
    async with async_session() as session:
        data['session'] = session
        return await handler(event, data)

# Main function
async def main():
    try:
        # Initialize database
        await init_db()
        
        # Setup middleware for database session
        dp.update.middleware(session_middleware)
        
        # Include router
        dp.include_router(router)
        
        # Initialize and start scheduler
        notification_scheduler = await init_scheduler(bot)
        
        logger.info("Starting bot...")
        # Start bot
        await dp.start_polling(bot)
        
    except Exception as e:
        logger.error(f"Error starting bot: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())
