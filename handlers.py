from aiogram import Router, F, types
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_, or_, delete
from datetime import date, datetime, timedelta
from typing import Optional, List
import io
import openpyxl

from database import User, Reminder, Friend, Training
from utils import (
    get_current_time, format_date, format_time, parse_date, parse_time,
    get_difficulty_emoji, get_training_type_emoji, get_calendar_keyboard,
    get_calendar_with_reminders_keyboard, get_difficulty_keyboard, get_training_types_keyboard, get_friends_menu_keyboard,
    get_friends_list_keyboard, get_trainings_menu_keyboard, get_cancel_keyboard, get_back_keyboard,
    get_day_load_emoji, create_statistics_chart, parse_people_list, serialize_people_list,
    calculate_age, get_upcoming_birthdays, get_today_birthdays, format_reminder_text,
    format_friend_text, format_training_text, save_excel_template, validate_excel_data,
    get_backup_menu_keyboard, export_full_database_excel, parse_full_backup_excel,
)
from config import settings

# Router
router = Router()

# FSM States
class ReminderStates(StatesGroup):
    title = State()
    description = State()
    date = State()
    time = State()
    location = State()
    difficulty = State()
    address = State()
    people = State()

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


class ImportExcelStates(StatesGroup):
    waiting_document = State()


class BackupImportStates(StatesGroup):
    waiting_file = State()


# Helper functions
async def get_user(session: AsyncSession, telegram_id: int) -> Optional[User]:
    """Get user by telegram ID"""
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    return result.scalar_one_or_none()

async def create_user_if_not_exists(session: AsyncSession, telegram_id: int, message: Message) -> User:
    """Create user if not exists"""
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

# Command handlers
@router.message(CommandStart())
async def cmd_start(message: Message, session: AsyncSession):
    """Handle /start command"""
    if message.from_user.id != settings.owner_id:
        await message.answer("❌ Этот бот доступен только для владельца.")
        return
    
    user = await create_user_if_not_exists(session, message.from_user.id, message)
    
    await message.answer(
        f"👋 Привет, {message.from_user.first_name}!\n\n"
        f"Добро пожаловать в твоего личного ежедневника! 📝\n\n"
        f"Здесь ты можешь управлять своими задачами, напоминаниями, "
        f"отслеживать тренировки и хранить информацию о контактах.\n\n"
        f"Выбери действие:",
        reply_markup=get_calendar_keyboard()
    )

# Calendar handlers
@router.callback_query(F.data == "calendar")
async def show_calendar(callback: CallbackQuery, session: AsyncSession):
    """Show calendar with task visualization"""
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
    
    # Get reminders grouped by date
    result = await session.execute(
        select(Reminder.reminder_date, func.count(Reminder.id))
        .where(Reminder.user_id == user.id)
        .where(Reminder.reminder_date >= first_day)
        .where(Reminder.reminder_date <= last_day)
        .where(Reminder.is_completed == False)
        .group_by(Reminder.reminder_date)
    )
    
    reminders_by_date = dict(result.all())
    
    # Build calendar text with date selection buttons
    builder = InlineKeyboardBuilder()
    
    calendar_text = f"📅 Календарь на {today.strftime('%B %Y')}\n\n"
    
    # Show next 14 days for better visibility
    for day_offset in range(14):
        current_date = today + timedelta(days=day_offset)
        reminders_count = reminders_by_date.get(current_date, 0)
        emoji = get_day_load_emoji(reminders_count)
        
        if current_date == today:
            calendar_text += f"{current_date.day:02d}/{current_date.month:02d} {emoji} ({reminders_count} задач) — Сегодня\n"
        else:
            calendar_text += f"{current_date.day:02d}/{current_date.month:02d} {emoji} ({reminders_count} задач)\n"
        
        # Add date selection button
        builder.button(
            text=f"{current_date.day:02d}/{current_date.month:02d} {emoji}",
            callback_data=f"show_date_{current_date.strftime('%Y-%m-%d')}"
        )
    
    # Add navigation buttons
    builder.button(text="➕ Создать напоминание", callback_data="create_reminder")
    builder.button(text="👥 Контакты", callback_data="friends")
    builder.button(text="🏒 Тренировки", callback_data="trainings")
    builder.button(text="📊 Статистика", callback_data="statistics")
    builder.button(text="💾 Бэкап Excel", callback_data="backup_menu")
    
    # Adjust layout - 7 days per row for calendar, then 2 columns for navigation
    builder.adjust(*([7] * 2 + [2, 2, 2]))
    
    await callback.message.edit_text(calendar_text, reply_markup=builder.as_markup())

@router.callback_query(F.data.startswith("show_date_"))
async def show_date_reminders(callback: CallbackQuery, session: AsyncSession):
    """Show reminders for specific date with delete buttons"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    date_str = callback.data.split("_")[2]
    selected_date = datetime.strptime(date_str, "%Y-%m-%d").date()
    
    # Get reminders for this date
    reminders_result = await session.execute(
        select(Reminder).where(
            Reminder.user_id == user.id,
            Reminder.reminder_date == selected_date,
            Reminder.is_completed == False
        ).order_by(Reminder.reminder_time, Reminder.created_at)
    )
    reminders = reminders_result.scalars().all()
    
    if not reminders:
        await callback.message.edit_text(
            f"📅 Задачи на {format_date(selected_date)}\n\n"
            f"На эту дату нет активных задач.",
            reply_markup=get_calendar_with_reminders_keyboard([], selected_date)
        )
        return
    
    text = f"📅 Задачи на {format_date(selected_date)}:\n\n"
    
    reminders_data = []
    for reminder in reminders:
        reminder_data = {
            'id': reminder.id,
            'title': reminder.title,
            'description': reminder.description,
            'reminder_time': reminder.reminder_time,
            'location': reminder.location,
            'difficulty': reminder.difficulty,
            'address': reminder.address,
            'people': reminder.people
        }
        reminders_data.append(reminder_data)
        text += format_reminder_text(reminder_data) + "\n"
    
    # Split message if too long
    if len(text) > 4000:
        parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for i, part in enumerate(parts):
            if i == 0:
                await callback.message.edit_text(part, reply_markup=get_calendar_with_reminders_keyboard(reminders_data, selected_date))
            else:
                await callback.message.answer(part)
    else:
        await callback.message.edit_text(text, reply_markup=get_calendar_with_reminders_keyboard(reminders_data, selected_date))

@router.callback_query(F.data.startswith("delete_reminder_"))
async def delete_reminder(callback: CallbackQuery, session: AsyncSession):
    """Delete reminder with confirmation"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    reminder_id = int(callback.data.split("_")[2])
    
    # Get reminder info
    reminder_result = await session.execute(
        select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user.id)
    )
    reminder = reminder_result.scalar_one_or_none()
    
    if not reminder:
        await callback.answer("❌ Задача не найдена")
        return
    
    # Create confirmation keyboard
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑️ Удалить", callback_data=f"confirm_delete_reminder_{reminder_id}")
    builder.button(text="❌ Отмена", callback_data=f"calendar")
    builder.adjust(1)
    
    reminder_data = {
        'title': reminder.title,
        'description': reminder.description,
        'reminder_time': reminder.reminder_time,
        'location': reminder.location,
        'difficulty': reminder.difficulty,
        'address': reminder.address,
        'people': reminder.people
    }
    
    await callback.message.edit_text(
        f"⚠️ Удалить задачу?\n\n"
        f"{format_reminder_text(reminder_data)}",
        reply_markup=builder.as_markup()
    )

@router.callback_query(F.data.startswith("confirm_delete_reminder_"))
async def confirm_delete_reminder(callback: CallbackQuery, session: AsyncSession):
    """Confirm reminder deletion"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    reminder_id = int(callback.data.split("_")[3])
    
    # Delete reminder
    delete_stmt = delete(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user.id)
    await session.execute(delete_stmt)
    await session.commit()
    
    await callback.answer("✅ Задача удалена")
    
    # Return to calendar
    await show_calendar(callback, session)

@router.callback_query(F.data == "upcoming_plan")
async def show_upcoming_plan(callback: CallbackQuery, session: AsyncSession):
    """Show upcoming plan with reminders, birthdays and trainings"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    today = date.today()
    end_date = today + timedelta(days=7)  # Show plan for next 7 days
    
    # Get upcoming reminders
    reminders_result = await session.execute(
        select(Reminder).where(
            Reminder.user_id == user.id,
            Reminder.reminder_date >= today,
            Reminder.reminder_date <= end_date,
            Reminder.is_completed == False
        ).order_by(Reminder.reminder_date, Reminder.reminder_time)
    )
    reminders = reminders_result.scalars().all()
    
    # Get upcoming birthdays
    friends_result = await session.execute(
        select(Friend).where(Friend.user_id == user.id)
    )
    friends = friends_result.scalars().all()
    
    upcoming_birthdays = []
    for friend in friends:
        if friend.birth_date:
            # Create birthday for current year
            this_year_birthday = friend.birth_date.replace(year=today.year)
            if this_year_birthday < today:
                this_year_birthday = this_year_birthday.replace(year=today.year + 1)
            
            if today <= this_year_birthday <= end_date:
                upcoming_birthdays.append({
                    'friend': friend,
                    'birthday': this_year_birthday,
                    'days_until': (this_year_birthday - today).days
                })
    
    # Sort birthdays by date
    upcoming_birthdays.sort(key=lambda x: x['birthday'])
    
    # Get upcoming trainings
    trainings_result = await session.execute(
        select(Training).where(
            Training.user_id == user.id,
            Training.training_date >= today,
            Training.training_date <= end_date,
            Training.is_completed == False
        ).order_by(Training.training_date, Training.training_time)
    )
    trainings = trainings_result.scalars().all()
    
    # Build plan text
    plan_text = f"🗓️ План на ближайшее время ({today.strftime('%d.%m.%Y')} - {end_date.strftime('%d.%m.%Y')})\n\n"
    
    # Add reminders section
    if reminders:
        plan_text += "📝 **ЗАДАЧИ:**\n"
        for reminder in reminders:
            reminder_data = {
                'title': reminder.title,
                'description': reminder.description,
                'reminder_time': reminder.reminder_time,
                'location': reminder.location,
                'difficulty': reminder.difficulty,
                'address': reminder.address,
                'people': reminder.people
            }
            plan_text += f"📅 {format_date(reminder.reminder_date)}\n"
            plan_text += f"{format_reminder_text(reminder_data)}\n\n"
    else:
        plan_text += "📝 **ЗАДАЧИ:**\nНет запланированных задач.\n\n"
    
    # Add birthdays section
    if upcoming_birthdays:
        plan_text += "🎂 **ДНИ РОЖДЕНИЯ:**\n"
        for birthday_info in upcoming_birthdays:
            friend = birthday_info['friend']
            days_until = birthday_info['days_until']
            age = calculate_age(friend.birth_date, birthday_info['birthday'])
            
            if days_until == 0:
                plan_text += f"🎉 **СЕГОДНЯ!** {friend.full_name} ({age} лет)\n"
            elif days_until == 1:
                plan_text += f"🎂 **ЗАВТРА** {friend.full_name} ({age} лет)\n"
            else:
                plan_text += f"🎂 Через {days_until} дня: {friend.full_name} ({age} лет)\n"
            
            if friend.city:
                plan_text += f"🏙️ {friend.city}\n"
            plan_text += "\n"
    else:
        plan_text += "🎂 **ДНИ РОЖДЕНИЯ:**\nНет предстоящих дней рождения.\n\n"
    
    # Add trainings section
    if trainings:
        plan_text += "🏒 **ТРЕНИРОВКИ:**\n"
        for training in trainings:
            training_data = {
                'training_type': training.training_type,
                'title': training.title,
                'description': training.description,
                'training_time': training.training_time,
                'location': training.location
            }
            plan_text += f"📅 {format_date(training.training_date)}\n"
            plan_text += f"{format_training_text(training_data)}\n\n"
    else:
        plan_text += "🏒 **ТРЕНИРОВКИ:**\nНет запланированных тренировок.\n\n"
    
    # Add summary
    total_items = len(reminders) + len(upcoming_birthdays) + len(trainings)
    plan_text += f"📊 **ИТОГО:** {total_items} событий на ближайшую неделю"
    
    # Create keyboard
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 Календарь", callback_data="calendar")
    builder.button(text="➕ Создать напоминание", callback_data="create_reminder")
    builder.button(text="👥 Контакты", callback_data="friends")
    builder.button(text="🏒 Тренировки", callback_data="trainings")
    builder.button(text="📊 Статистика", callback_data="statistics")
    builder.button(text="💾 Бэкап Excel", callback_data="backup_menu")
    builder.adjust(2)
    
    # Split message if too long
    if len(plan_text) > 4000:
        parts = [plan_text[i:i+4000] for i in range(0, len(plan_text), 4000)]
        for i, part in enumerate(parts):
            if i == 0:
                await callback.message.edit_text(part, reply_markup=builder.as_markup())
            else:
                await callback.message.answer(part)
    else:
        await callback.message.edit_text(plan_text, reply_markup=builder.as_markup())

# Reminder handlers
@router.callback_query(F.data == "create_reminder")
async def start_create_reminder(callback: CallbackQuery, state: FSMContext):
    """Start reminder creation process"""
    await callback.message.edit_text(
        "📝 Создание нового напоминания\n\n"
        "Введите заголовок напоминания:",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(ReminderStates.title)

@router.message(ReminderStates.title)
async def process_reminder_title(message: Message, state: FSMContext):
    """Process reminder title"""
    await state.update_data(title=message.text)
    await message.answer(
        "📝 Введите описание напоминания (или отправьте '-', чтобы пропустить):",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(ReminderStates.description)

@router.message(ReminderStates.description)
async def process_reminder_description(message: Message, state: FSMContext):
    """Process reminder description"""
    description = message.text if message.text != "-" else None
    await state.update_data(description=description)
    await message.answer(
        "📅 Введите дату напоминания (в формате ДД.ММ.ГГГГ):",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(ReminderStates.date)

@router.message(ReminderStates.date)
async def process_reminder_date(message: Message, state: FSMContext):
    """Process reminder date"""
    reminder_date = parse_date(message.text)
    if not reminder_date:
        await message.answer(
            "❌ Неверный формат даты. Попробуйте еще раз (ДД.ММ.ГГГГ):",
            reply_markup=get_cancel_keyboard()
        )
        return
    
    await state.update_data(reminder_date=reminder_date)
    await message.answer(
        "⏰ Введите время напоминания (в формате ЧЧ:ММ или отправьте '-', чтобы пропустить):",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(ReminderStates.time)

@router.message(ReminderStates.time)
async def process_reminder_time(message: Message, state: FSMContext):
    """Process reminder time"""
    if message.text == "-":
        reminder_time = None
    else:
        reminder_time = parse_time(message.text)
        if not reminder_time:
            await message.answer(
                "❌ Неверный формат времени. Попробуйте еще раз (ЧЧ:ММ):",
                reply_markup=get_cancel_keyboard()
            )
            return
    
    await state.update_data(reminder_time=reminder_time)
    await message.answer(
        "📍 Введите место проведения (или отправьте '-', чтобы пропустить):",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(ReminderStates.location)

@router.message(ReminderStates.location)
async def process_reminder_location(message: Message, state: FSMContext):
    """Process reminder location"""
    location = message.text if message.text != "-" else None
    await state.update_data(location=location)
    
    await message.answer(
        "💪 Выберите сложность задачи:",
        reply_markup=get_difficulty_keyboard()
    )
    await state.set_state(ReminderStates.difficulty)

@router.callback_query(F.data.startswith("difficulty_"))
async def process_reminder_difficulty(callback: CallbackQuery, state: FSMContext):
    """Process reminder difficulty selection"""
    difficulty_map = {
        "difficulty_easy": "easy",
        "difficulty_medium": "medium", 
        "difficulty_hard": "hard"
    }
    
    difficulty = difficulty_map[callback.data]
    await state.update_data(difficulty=difficulty)
    
    await callback.message.edit_text(
        "🏠 Введите адрес (или отправьте '-', чтобы пропустить):",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(ReminderStates.address)

@router.message(ReminderStates.address)
async def process_reminder_address(message: Message, state: FSMContext):
    """Process reminder address"""
    address = message.text if message.text != "-" else None
    await state.update_data(address=address)
    
    await message.answer(
        "👥 Введите участников (через запятую) или отправьте '-', чтобы пропустить:",
        reply_markup=get_cancel_keyboard()
    )
    await state.set_state(ReminderStates.people)

@router.message(ReminderStates.people)
async def process_reminder_people(message: Message, state: FSMContext, session: AsyncSession):
    """Process reminder people and save reminder"""
    if message.text == "-":
        people = []
    else:
        people = [person.strip() for person in message.text.split(",") if person.strip()]
    
    await state.update_data(people=people)
    
    data = await state.get_data()
    user = await get_user(session, message.from_user.id)
    saved_address = data.get("address")

    reminder = Reminder(
        user_id=user.id,
        title=data["title"],
        description=data.get("description"),
        reminder_date=data["reminder_date"],
        reminder_time=data.get("reminder_time"),
        location=data.get("location"),
        difficulty=data["difficulty"],
        address=saved_address,
        people=serialize_people_list(people)
    )
    
    session.add(reminder)
    await session.commit()
    
    # Format confirmation message
    confirmation_text = (
        f"✅ Напоминание создано!\n\n"
        f"📝 {data['title']}\n"
        f"📅 {format_date(data['reminder_date'])}\n"
        f"⏰ {format_time(data.get('reminder_time'))}\n"
    )
    
    if data.get("location"):
        confirmation_text += f"📍 {data['location']}\n"
    
    confirmation_text += f"💪 {get_difficulty_emoji(data['difficulty'])}\n"
    
    if saved_address:
        confirmation_text += f"🏠 {saved_address}\n"
    
    if people:
        confirmation_text += f"👥 {', '.join(people)}\n"
    
    if data.get("description"):
        confirmation_text += f"📄 {data['description']}\n"
    
    await message.answer(confirmation_text, reply_markup=get_calendar_keyboard())
    await state.clear()

# Friends handlers
@router.callback_query(F.data == "friends")
async def show_friends_menu(callback: CallbackQuery, session: AsyncSession):
    """Show friends menu"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    # Check for today's birthdays
    friends_result = await session.execute(select(Friend).where(Friend.user_id == user.id))
    all_friends = friends_result.scalars().all()
    
    friends_list = []
    for friend in all_friends:
        friends_list.append({
            'id': friend.id,
            'full_name': friend.full_name,
            'birth_date': friend.birth_date,
            'city': friend.city,
            'notes': friend.notes,
            'description': friend.description
        })
    
    today_birthdays = get_today_birthdays(friends_list)
    
    menu_text = "👥 Управление контактами\n\n"
    
    if today_birthdays:
        menu_text += f"🎂 Сегодня день рождения!\n"
        for birthday_friend in today_birthdays:
            menu_text += f"• {birthday_friend['full_name']} ({birthday_friend['age']} лет)\n"
        menu_text += "\n"
    
    menu_text += "Здесь ты можешь добавлять контакты, просматривать информацию и получать напоминания о днях рождения."
    
    await callback.message.edit_text(menu_text, reply_markup=get_friends_menu_keyboard())

@router.callback_query(F.data == "add_friend")
async def start_add_friend(callback: CallbackQuery, state: FSMContext):
    """Start friend addition process"""
    await callback.message.edit_text(
        "👥 Добавление контакта\n\n"
        "Введите полное имя:",
        reply_markup=get_back_keyboard("friends")
    )
    await state.set_state(FriendStates.full_name)

@router.message(FriendStates.full_name)
async def process_friend_name(message: Message, state: FSMContext):
    """Process friend name"""
    await state.update_data(full_name=message.text)
    await message.answer(
        "🎂 Введите дату рождения (ДД.ММ.ГГГГ или отправьте '-', чтобы пропустить):",
        reply_markup=get_back_keyboard("friends")
    )
    await state.set_state(FriendStates.birth_date)

@router.message(FriendStates.birth_date)
async def process_friend_birth_date(message: Message, state: FSMContext):
    """Process friend birth date"""
    if message.text == "-":
        birth_date = None
    else:
        birth_date = parse_date(message.text)
        if not birth_date:
            await message.answer(
                "❌ Неверный формат даты. Попробуйте еще раз (ДД.ММ.ГГГГ):",
                reply_markup=get_back_keyboard("friends")
            )
            return
    
    await state.update_data(birth_date=birth_date)
    await message.answer(
        "🏙️ Введите город (или отправьте '-', чтобы пропустить):",
        reply_markup=get_back_keyboard("friends")
    )
    await state.set_state(FriendStates.city)

@router.message(FriendStates.city)
async def process_friend_city(message: Message, state: FSMContext):
    """Process friend city"""
    city = message.text if message.text != "-" else None
    await state.update_data(city=city)
    
    await message.answer(
        "📝 Введите заметки (или отправьте '-', чтобы пропустить):",
        reply_markup=get_back_keyboard("friends")
    )
    await state.set_state(FriendStates.notes)

@router.message(FriendStates.notes)
async def process_friend_notes(message: Message, state: FSMContext):
    """Process friend notes"""
    notes = message.text if message.text != "-" else None
    await state.update_data(notes=notes)
    
    await message.answer(
        "📄 Введите описание (или отправьте '-', чтобы пропустить):",
        reply_markup=get_back_keyboard("friends")
    )
    await state.set_state(FriendStates.description)

@router.message(FriendStates.description)
async def process_friend_description(message: Message, state: FSMContext, session: AsyncSession):
    """Process friend description and save friend"""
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
    
    # Format confirmation message
    confirmation_text = (
        f"✅ Контакт добавлен!\n\n"
        f"👥 {data['full_name']}\n"
    )
    
    if data.get("birth_date"):
        age = calculate_age(data["birth_date"])
        confirmation_text += f"🎂 {format_date(data['birth_date'])} ({age} лет)\n"
    
    if data.get("city"):
        confirmation_text += f"🏙️ {data['city']}\n"
    
    if data.get("notes"):
        confirmation_text += f"📝 {data['notes']}\n"
    
    if description:
        confirmation_text += f"📄 {description}\n"
    
    await message.answer(confirmation_text, reply_markup=get_calendar_keyboard())
    await state.clear()

@router.callback_query(F.data == "friends_list")
async def show_friends_list(callback: CallbackQuery, session: AsyncSession):
    """Show friends list with delete buttons"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    friends_result = await session.execute(select(Friend).where(Friend.user_id == user.id))
    friends = friends_result.scalars().all()
    
    if not friends:
        await callback.message.edit_text(
            "👥 В списке пока нет контактов.\n\n"
            "Нажми «➕ Добавить контакт», чтобы добавить первую запись!",
            reply_markup=get_friends_list_keyboard([])
        )
        return
    
    text = "👥 Список контактов:\n\n"
    
    friends_data = []
    for friend in friends:
        friend_data = {
            'id': friend.id,
            'full_name': friend.full_name,
            'birth_date': friend.birth_date,
            'city': friend.city,
            'notes': friend.notes,
            'description': friend.description
        }
        friends_data.append(friend_data)
        text += format_friend_text(friend_data) + "\n"
    
    # Split message if too long
    if len(text) > 4000:
        parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for i, part in enumerate(parts):
            if i == 0:
                await callback.message.edit_text(part, reply_markup=get_friends_list_keyboard(friends_data))
            else:
                await callback.message.answer(part)
    else:
        await callback.message.edit_text(text, reply_markup=get_friends_list_keyboard(friends_data))

@router.callback_query(F.data == "birthday_today")
async def show_today_birthdays(callback: CallbackQuery, session: AsyncSession):
    """Show today's birthdays"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    friends_result = await session.execute(select(Friend).where(Friend.user_id == user.id))
    all_friends = friends_result.scalars().all()
    
    friends_list = []
    for friend in all_friends:
        friends_list.append({
            'id': friend.id,
            'full_name': friend.full_name,
            'birth_date': friend.birth_date,
            'city': friend.city,
            'notes': friend.notes,
            'description': friend.description
        })
    
    today_birthdays = get_today_birthdays(friends_list)
    
    if not today_birthdays:
        await callback.message.edit_text(
            "🎂 Сегодня нет дней рождения в списке контактов.\n\n"
            "Проверь календарь, чтобы увидеть предстоящие дни рождения!",
            reply_markup=get_friends_menu_keyboard()
        )
        return
    
    text = "🎂 Сегодня день рождения!\n\n"
    
    for birthday_friend in today_birthdays:
        text += f"🎉 {birthday_friend['full_name']} ({birthday_friend['age']} лет)\n"
        
        if birthday_friend.get('city'):
            text += f"🏙️ {birthday_friend['city']}\n"
        
        if birthday_friend.get('notes'):
            text += f"📝 {birthday_friend['notes']}\n"
        
        text += "\n"
    
    await callback.message.edit_text(text, reply_markup=get_friends_menu_keyboard())

@router.callback_query(F.data == "import_friends")
async def show_import_options(callback: CallbackQuery):
    """Show import options"""
    builder = InlineKeyboardBuilder()
    builder.button(text="📂 Скачать шаблон Excel", callback_data="download_template")
    builder.button(text="📤 Загрузить Excel файл", callback_data="upload_excel")
    builder.button(text="⬅️ Назад", callback_data="friends")
    builder.adjust(1)
    
    await callback.message.edit_text(
        "📂 Импорт контактов из Excel\n\n"
        "1. Скачайте шаблон Excel файла\n"
        "2. Заполните данными о людях в списке\n"
        "3. Загрузите заполненный файл\n\n"
        "Формат файла:\n"
        "• ФИО (обязательно)\n"
        "• Дата рождения (ДД.ММ.ГГГГ)\n"
        "• Город\n"
        "• Заметки\n"
        "• Описание",
        reply_markup=builder.as_markup()
    )

@router.callback_query(F.data == "download_template")
async def download_excel_template(callback: CallbackQuery):
    """Send Excel template to user"""
    buffer = await save_excel_template()
    
    await callback.message.answer_document(
        FSInputFile(buffer, filename="friends_template.xlsx"),
        caption="📂 Шаблон для импорта контактов\n\n"
                "Заполните файл данными и загрузите обратно в бота."
    )


@router.callback_query(F.data == "upload_excel")
async def ask_upload_excel(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "📤 Отправь Excel-файл (.xlsx) документом (как файл, не картинкой).",
        reply_markup=get_back_keyboard("import_friends"),
    )
    await state.set_state(ImportExcelStates.waiting_document)


@router.message(ImportExcelStates.waiting_document, F.document)
async def process_excel_upload(message: Message, state: FSMContext, session: AsyncSession):
    doc = message.document
    if not doc or not doc.file_name or not doc.file_name.lower().endswith(".xlsx"):
        await message.answer(
            "Нужен файл с расширением .xlsx",
            reply_markup=get_back_keyboard("import_friends"),
        )
        return

    buf = io.BytesIO()
    await message.bot.download(doc, destination=buf)
    buf.seek(0)

    try:
        wb = openpyxl.load_workbook(buf, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
    except Exception:
        await message.answer(
            "Не удалось прочитать файл. Проверь формат .xlsx",
            reply_markup=get_back_keyboard("import_friends"),
        )
        return

    if len(rows) < 2:
        await message.answer("В файле нет строк с данными.", reply_markup=get_calendar_keyboard())
        await state.clear()
        return

    data_rows: List[List[str]] = []
    for row in rows[1:]:
        data_rows.append([str(c).strip() if c is not None else "" for c in row])

    valid_friends, errors = validate_excel_data(data_rows)
    user = await get_user(session, message.from_user.id)
    if not user:
        await message.answer("Пользователь не найден.", reply_markup=get_calendar_keyboard())
        await state.clear()
        return

    for fd in valid_friends:
        session.add(
            Friend(
                user_id=user.id,
                full_name=fd["full_name"],
                birth_date=fd.get("birth_date"),
                city=fd.get("city"),
                notes=fd.get("notes"),
                description=fd.get("description"),
            )
        )
    await session.commit()

    lines = [f"✅ Импортировано контактов: {len(valid_friends)}"]
    if errors:
        lines.append("⚠️ Ошибки (первые 15):")
        lines.extend(errors[:15])
    await message.answer("\n".join(lines), reply_markup=get_friends_menu_keyboard())
    await state.clear()


# Training handlers
@router.callback_query(F.data == "trainings")
async def show_trainings_menu(callback: CallbackQuery):
    """Show trainings menu"""
    await callback.message.edit_text(
        "🏆 Тренировки и активность\n\n"
        "Отслеживай свои тренировки, игры и спортивные достижения!",
        reply_markup=get_trainings_menu_keyboard()
    )


@router.callback_query(F.data == "training_stats")
async def show_training_stats(callback: CallbackQuery, session: AsyncSession):
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return

    result = await session.execute(
        select(Training.training_type, func.count(Training.id))
        .where(Training.user_id == user.id)
        .group_by(Training.training_type)
    )
    rows = result.all()
    if not rows:
        text = "📊 Пока нет записей о тренировках."
    else:
        lines = ["📊 Тренировки по типам:\n"]
        for t_type, cnt in rows:
            lines.append(f"{get_training_type_emoji(t_type)} {t_type}: {cnt}")
        text = "\n".join(lines)

    await callback.message.edit_text(text, reply_markup=get_trainings_menu_keyboard())


_TRAINING_TYPE_CALLBACKS = frozenset({
    "training_hockey",
    "training_gym",
    "training_running",
    "training_games",
    "training_football",
})


@router.callback_query(F.data.in_(_TRAINING_TYPE_CALLBACKS))
async def start_add_training(callback: CallbackQuery, state: FSMContext):
    """Start training addition process"""
    training_types = {
        "training_hockey": "Хоккей",
        "training_gym": "Спортзал",
        "training_running": "Бег",
        "training_games": "Игры",
        "training_football": "Футбол",
    }

    training_type = training_types[callback.data]
    
    await state.update_data(training_type=training_type)
    await callback.message.edit_text(
        f"🏆 Добавление тренировки: {training_type}\n\n"
        f"Введите название тренировки:",
        reply_markup=get_back_keyboard("trainings")
    )
    await state.set_state(TrainingStates.training_type)

@router.message(TrainingStates.training_type)
async def process_training_title(message: Message, state: FSMContext):
    """Process training title"""
    await state.update_data(title=message.text)
    await message.answer(
        "📝 Введите описание тренировки (или отправьте '-', чтобы пропустить):",
        reply_markup=get_back_keyboard("trainings")
    )
    await state.set_state(TrainingStates.title)

@router.message(TrainingStates.title)
async def process_training_description(message: Message, state: FSMContext):
    """Process training description"""
    description = message.text if message.text != "-" else None
    await state.update_data(description=description)
    
    await message.answer(
        "📅 Введите дату тренировки (ДД.ММ.ГГГГ):",
        reply_markup=get_back_keyboard("trainings")
    )
    await state.set_state(TrainingStates.description)

@router.message(TrainingStates.description)
async def process_training_date(message: Message, state: FSMContext):
    """Process training date"""
    training_date = parse_date(message.text)
    if not training_date:
        await message.answer(
            "❌ Неверный формат даты. Попробуйте еще раз (ДД.ММ.ГГГГ):",
            reply_markup=get_back_keyboard("trainings")
        )
        return
    
    await state.update_data(training_date=training_date)
    await message.answer(
        "⏰ Введите время тренировки (ЧЧ:ММ или отправьте '-', чтобы пропустить):",
        reply_markup=get_back_keyboard("trainings")
    )
    await state.set_state(TrainingStates.date)

@router.message(TrainingStates.date)
async def process_training_time(message: Message, state: FSMContext):
    """Process training time"""
    if message.text == "-":
        training_time = None
    else:
        training_time = parse_time(message.text)
        if not training_time:
            await message.answer(
                "❌ Неверный формат времени. Попробуйте еще раз (ЧЧ:ММ):",
                reply_markup=get_back_keyboard("trainings")
            )
            return
    
    await state.update_data(training_time=training_time)
    
    await message.answer(
        "📍 Введите место проведения (или отправьте '-', чтобы пропустить):",
        reply_markup=get_back_keyboard("trainings")
    )
    await state.set_state(TrainingStates.time)

@router.message(TrainingStates.time)
async def process_training_location(message: Message, state: FSMContext, session: AsyncSession):
    """Process training location and save training"""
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
    
    # Format confirmation message
    confirmation_text = (
        f"✅ Тренировка добавлена!\n\n"
        f"{get_training_type_emoji(data['training_type'])} {data['training_type']}\n"
        f"📝 {data['title']}\n"
        f"📅 {format_date(data['training_date'])}\n"
        f"⏰ {format_time(data.get('training_time'))}\n"
    )
    
    if location:
        confirmation_text += f"📍 {location}\n"
    
    if data.get("description"):
        confirmation_text += f"📄 {data['description']}\n"
    
    await message.answer(confirmation_text, reply_markup=get_calendar_keyboard())
    await state.clear()

# Statistics handlers
@router.callback_query(F.data == "statistics")
async def show_statistics(callback: CallbackQuery, session: AsyncSession):
    """Show general statistics"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    # Get reminders statistics
    reminders_result = await session.execute(
        select(func.count(Reminder.id), 
               func.sum(func.case((Reminder.is_completed == True, 1), else_=0)))
        .where(Reminder.user_id == user.id)
    )
    total_reminders, completed_reminders = reminders_result.first()
    
    # Get trainings statistics
    trainings_result = await session.execute(
        select(func.count(Training.id),
               func.sum(func.case((Training.is_completed == True, 1), else_=0)))
        .where(Training.user_id == user.id)
    )
    total_trainings, completed_trainings = trainings_result.first()
    
    # Get friends count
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
        f"👥 Контакты: {total_friends} в списке\n\n"
        f"💪 Продолжай в том же духе!"
    )
    
    builder = InlineKeyboardBuilder()
    builder.button(text="📈 Детальная статистика", callback_data="detailed_stats")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(1)
    
    await callback.message.edit_text(stats_text, reply_markup=builder.as_markup())

@router.callback_query(F.data == "detailed_stats")
async def show_detailed_statistics(callback: CallbackQuery, session: AsyncSession):
    """Show detailed statistics with chart"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    # Get detailed data for charts
    reminders_result = await session.execute(
        select(Reminder).where(Reminder.user_id == user.id)
    )
    reminders = reminders_result.scalars().all()
    
    trainings_result = await session.execute(
        select(Training).where(Training.user_id == user.id)
    )
    trainings = trainings_result.scalars().all()
    
    # Prepare data for charts
    reminders_data = []
    for reminder in reminders:
        reminders_data.append({
            'is_completed': reminder.is_completed,
            'difficulty': reminder.difficulty,
            'reminder_date': reminder.reminder_date
        })
    
    trainings_data = []
    for training in trainings:
        trainings_data.append({
            'training_type': training.training_type,
            'is_completed': training.is_completed
        })
    
    # Create chart
    chart_buffer = await create_statistics_chart(reminders_data, trainings_data)
    
    # Send chart
    await callback.message.answer_photo(
        FSInputFile(chart_buffer, filename="statistics.png"),
        caption="📈 Детальная статистика твоей продуктивности"
    )
    
    await callback.answer()

# Полный бэкап БД в Excel
@router.callback_query(F.data == "backup_menu")
async def show_backup_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        "💾 Резервная копия в Excel\n\n"
        "⬇️ Скачать — один файл с листами reminders, friends, trainings и readme.\n"
        "⬆️ Добавить — строки из файла дополняют текущие данные.\n"
        "🔄 Заменить всё — сначала удаляются все твои напоминания, контакты и тренировки, "
        "затем подставляется содержимое файла.\n\n"
        "Заголовки колонок — как в скачанном бэкапе (англ.).",
        reply_markup=get_backup_menu_keyboard(),
    )


@router.callback_query(F.data == "backup_export")
async def backup_export(callback: CallbackQuery, session: AsyncSession):
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("Сначала /start", show_alert=True)
        return
    await callback.answer()
    buf = await export_full_database_excel(session, user.id)
    await callback.message.answer_document(
        FSInputFile(buf, filename="business_helper_backup.xlsx"),
        caption="📥 Полный бэкап: напоминания, контакты, тренировки.",
    )


@router.callback_query(F.data == "backup_import_merge")
async def backup_import_merge(callback: CallbackQuery, state: FSMContext):
    await state.update_data(backup_mode="merge")
    await callback.message.edit_text(
        "⬆️ Отправь файл .xlsx (как скачанный бэкап: листы reminders, friends, trainings).\n"
        "Строки из файла будут добавлены к текущим данным.",
        reply_markup=get_back_keyboard("backup_menu"),
    )
    await state.set_state(BackupImportStates.waiting_file)


@router.callback_query(F.data == "backup_import_replace")
async def backup_import_replace(callback: CallbackQuery, state: FSMContext):
    await state.update_data(backup_mode="replace")
    await callback.message.edit_text(
        "⚠️ Все напоминания, контакты и тренировки будут удалены и заменены данными из файла.\n\n"
        "Отправь .xlsx.",
        reply_markup=get_back_keyboard("backup_menu"),
    )
    await state.set_state(BackupImportStates.waiting_file)


@router.message(BackupImportStates.waiting_file, F.document)
async def process_backup_upload(message: Message, state: FSMContext, session: AsyncSession):
    doc = message.document
    if not doc.file_name or not doc.file_name.lower().endswith(".xlsx"):
        await message.answer(
            "Нужен файл с расширением .xlsx",
            reply_markup=get_back_keyboard("backup_menu"),
        )
        return

    buf = io.BytesIO()
    await message.bot.download(doc, destination=buf)
    buf.seek(0)

    try:
        rem_rows, fr_rows, tr_rows, parse_errors = parse_full_backup_excel(buf)
    except Exception as e:
        await message.answer(
            f"Не удалось прочитать файл: {e}",
            reply_markup=get_backup_menu_keyboard(),
        )
        await state.clear()
        return

    data = await state.get_data()
    mode = data.get("backup_mode", "merge")

    user = await get_user(session, message.from_user.id)
    if not user:
        await message.answer("Пользователь не найден. Нажми /start.")
        await state.clear()
        return

    if mode == "replace":
        await session.execute(delete(Reminder).where(Reminder.user_id == user.id))
        await session.execute(delete(Friend).where(Friend.user_id == user.id))
        await session.execute(delete(Training).where(Training.user_id == user.id))
        await session.commit()

    for row in rem_rows:
        session.add(Reminder(user_id=user.id, **row))
    for row in fr_rows:
        session.add(Friend(user_id=user.id, **row))
    for row in tr_rows:
        session.add(Training(user_id=user.id, **row))
    await session.commit()

    msg = (
        f"✅ Готово.\n"
        f"Напоминаний: {len(rem_rows)}, контактов: {len(fr_rows)}, тренировок: {len(tr_rows)}."
    )
    if parse_errors:
        msg += "\n\n⚠️ Замечания при разборе строк:\n" + "\n".join(parse_errors[:25])
        if len(parse_errors) > 25:
            msg += f"\n… и ещё {len(parse_errors) - 25}"

    await message.answer(msg, reply_markup=get_calendar_keyboard())
    await state.clear()


# Navigation handlers
@router.callback_query(F.data == "cancel")
async def cancel_action(callback: CallbackQuery, state: FSMContext):
    """Cancel current action"""
    await state.clear()
    await callback.message.edit_text(
        "❌ Действие отменено",
        reply_markup=get_calendar_keyboard()
    )

@router.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    """Return to main menu"""
    await state.clear()
    await callback.message.edit_text(
        "🏠 Главное меню",
        reply_markup=get_calendar_keyboard()
    )

@router.callback_query(F.data.startswith("delete_friend_"))
async def delete_friend(callback: CallbackQuery, session: AsyncSession):
    """Delete friend with confirmation"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    friend_id = int(callback.data.split("_")[2])
    
    # Get friend info
    friend_result = await session.execute(select(Friend).where(Friend.id == friend_id, Friend.user_id == user.id))
    friend = friend_result.scalar_one_or_none()
    
    if not friend:
        await callback.answer("❌ Контакт не найден")
        return
    
    # Create confirmation keyboard
    builder = InlineKeyboardBuilder()
    builder.button(text="🗑️ Удалить", callback_data=f"confirm_delete_friend_{friend_id}")
    builder.button(text="❌ Отмена", callback_data="friends_list")
    builder.adjust(1)
    
    await callback.message.edit_text(
        f"⚠️ Удалить контакт?\n\n"
        f"👤 {friend.full_name}\n"
        f"🎂 {format_date(friend.birth_date) if friend.birth_date else 'Дата не указана'}\n"
        f"🏙️ {friend.city or 'Город не указан'}",
        reply_markup=builder.as_markup()
    )

@router.callback_query(F.data.startswith("confirm_delete_friend_"))
async def confirm_delete_friend(callback: CallbackQuery, session: AsyncSession):
    """Confirm friend deletion"""
    user = await get_user(session, callback.from_user.id)
    if not user:
        await callback.answer("❌ Пользователь не найден")
        return
    
    friend_id = int(callback.data.split("_")[3])
    
    # Delete friend
    delete_stmt = delete(Friend).where(Friend.id == friend_id, Friend.user_id == user.id)
    await session.execute(delete_stmt)
    await session.commit()
    
    await callback.answer("✅ Контакт удален")
    
    # Refresh friends list
    await show_friends_list(callback, session)
