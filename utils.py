from datetime import datetime, date, time, timedelta
from typing import Optional, List, Dict, Any
import pytz
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
from io import BytesIO
import aiofiles
import json

# Timezone setup
TIMEZONE = pytz.timezone('Europe/Moscow')

def get_current_time() -> datetime:
    """Get current time in Moscow timezone"""
    return datetime.now(TIMEZONE)

def format_date(date_obj: date) -> str:
    """Format date to DD.MM.YYYY"""
    return date_obj.strftime("%d.%m.%Y")

def format_time(time_obj: Optional[time]) -> str:
    """Format time to HH:MM"""
    if time_obj:
        return time_obj.strftime("%H:%M")
    return "Не указано"

def parse_date(date_str: str) -> Optional[date]:
    """Parse date from DD.MM.YYYY format"""
    try:
        return datetime.strptime(date_str, "%d.%m.%Y").date()
    except ValueError:
        return None

def parse_time(time_str: str) -> Optional[time]:
    """Parse time from HH:MM format"""
    try:
        return datetime.strptime(time_str, "%H:%M").time()
    except ValueError:
        return None

def get_difficulty_emoji(difficulty: str) -> str:
    """Get emoji for difficulty level"""
    difficulty_map = {
        "easy": "🟢",
        "medium": "🟡", 
        "hard": "🔴"
    }
    return difficulty_map.get(difficulty, "⚪")

def get_training_type_emoji(training_type: str) -> str:
    """Get emoji for training type"""
    type_map = {
        "Хоккей": "🏒",
        "Спортзал": "💪",
        "Бег": "🏃",
        "Игры": "🎮",
        "Футбол": "⚽"
    }
    return type_map.get(training_type, "🏆")

def get_calendar_keyboard() -> InlineKeyboardMarkup:
    """Main menu keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 Календарь", callback_data="calendar")
    builder.button(text="➕ Создать напоминание", callback_data="create_reminder")
    builder.button(text="👥 Друзья", callback_data="friends")
    builder.button(text="🏒 Тренировки", callback_data="trainings")
    builder.button(text="📊 Статистика", callback_data="statistics")
    builder.adjust(2)
    return builder.as_markup()

def get_difficulty_keyboard() -> InlineKeyboardMarkup:
    """Difficulty selection keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🟢 Легко", callback_data="difficulty_easy")
    builder.button(text="🟡 Средне", callback_data="difficulty_medium")
    builder.button(text="🔴 Сложно", callback_data="difficulty_hard")
    builder.adjust(1)
    return builder.as_markup()

def get_training_types_keyboard() -> InlineKeyboardMarkup:
    """Training types selection keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🏒 Хоккей", callback_data="training_hockey")
    builder.button(text="💪 Спортзал", callback_data="training_gym")
    builder.button(text="🏃 Бег", callback_data="training_running")
    builder.button(text="🎮 Игры", callback_data="training_games")
    builder.button(text="⚽ Футбол", callback_data="training_football")
    builder.adjust(2)
    return builder.as_markup()

def get_friends_menu_keyboard() -> InlineKeyboardMarkup:
    """Friends menu keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="👥 Список друзей", callback_data="friends_list")
    builder.button(text="➕ Добавить друга", callback_data="add_friend")
    builder.button(text="📂 Импорт из Excel", callback_data="import_friends")
    builder.button(text="🔔 День рождения сегодня", callback_data="birthday_today")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(2)
    return builder.as_markup()

def get_trainings_menu_keyboard() -> InlineKeyboardMarkup:
    """Trainings menu keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🏒 Хоккей", callback_data="training_hockey")
    builder.button(text="💪 Спортзал", callback_data="training_gym")
    builder.button(text="🏃 Бег", callback_data="training_running")
    builder.button(text="🎮 Игры", callback_data="training_games")
    builder.button(text="📊 Статистика тренировок", callback_data="training_stats")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(2)
    return builder.as_markup()

def get_cancel_keyboard() -> InlineKeyboardMarkup:
    """Cancel button keyboard"""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена", callback_data="cancel")]]
    )

def get_back_keyboard(back_to: str) -> InlineKeyboardMarkup:
    """Back button keyboard"""
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="⬅️ Назад", callback_data=back_to)]]
    )

def get_day_load_emoji(count: int) -> str:
    """Get emoji based on task count for the day"""
    if count == 0:
        return "🟩"
    elif count <= 3:
        return "🟨"
    else:
        return "🟥"

async def create_statistics_chart(reminders_data: List[Dict], trainings_data: List[Dict]) -> BytesIO:
    """Create statistics chart and return as BytesIO"""
    # Set style
    plt.style.use('seaborn-v0_8')
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(12, 10))
    fig.suptitle('📊 Статистика продуктивности', fontsize=16, fontweight='bold')
    
    # Reminders completion chart
    reminder_labels = ['Выполнено', 'Не выполнено']
    reminder_sizes = [
        sum(1 for r in reminders_data if r['is_completed']),
        sum(1 for r in reminders_data if not r['is_completed'])
    ]
    ax1.pie(reminder_sizes, labels=reminder_labels, autopct='%1.1f%%', 
            colors=['#2ecc71', '#e74c3c'], startangle=90)
    ax1.set_title('📝 Выполнение напоминаний')
    
    # Training types chart
    if trainings_data:
        training_types = {}
        for training in trainings_data:
            training_type = training['training_type']
            training_types[training_type] = training_types.get(training_type, 0) + 1
        
        ax2.bar(training_types.keys(), training_types.values(), color='#3498db')
        ax2.set_title('🏆 Типы тренировок')
        ax2.tick_params(axis='x', rotation=45)
    else:
        ax2.text(0.5, 0.5, 'Нет данных о тренировках', ha='center', va='center', transform=ax2.transAxes)
        ax2.set_title('🏆 Типы тренировок')
    
    # Difficulty distribution
    if reminders_data:
        difficulty_counts = {'easy': 0, 'medium': 0, 'hard': 0}
        for reminder in reminders_data:
            difficulty_counts[reminder['difficulty']] += 1
        
        difficulty_labels = ['Легко', 'Средне', 'Сложно']
        ax3.pie([difficulty_counts['easy'], difficulty_counts['medium'], difficulty_counts['hard']], 
               labels=difficulty_labels, autopct='%1.1f%%',
               colors=['#2ecc71', '#f39c12', '#e74c3c'], startangle=90)
        ax3.set_title('💪 Сложность задач')
    else:
        ax3.text(0.5, 0.5, 'Нет данных о задачах', ha='center', va='center', transform=ax3.transAxes)
        ax3.set_title('💪 Сложность задач')
    
    # Weekly activity
    if reminders_data:
        # Create weekly activity data
        activity_data = {}
        for reminder in reminders_data:
            weekday = reminder['reminder_date'].strftime('%A')
            activity_data[weekday] = activity_data.get(weekday, 0) + 1
        
        weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        weekday_names = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
        activity_counts = [activity_data.get(day, 0) for day in weekdays]
        
        ax4.bar(weekday_names, activity_counts, color='#9b59b6')
        ax4.set_title('📅 Активность по дням недели')
        ax4.set_xlabel('День недели')
        ax4.set_ylabel('Количество задач')
    else:
        ax4.text(0.5, 0.5, 'Нет данных об активности', ha='center', va='center', transform=ax4.transAxes)
        ax4.set_title('📅 Активность по дням недели')
    
    plt.tight_layout()
    
    # Save to BytesIO
    buffer = BytesIO()
    plt.savefig(buffer, format='png', dpi=300, bbox_inches='tight')
    buffer.seek(0)
    plt.close()
    
    return buffer

def parse_people_list(people_str: str) -> List[str]:
    """Parse people list from JSON string"""
    try:
        return json.loads(people_str) if people_str else []
    except json.JSONDecodeError:
        return []

def serialize_people_list(people_list: List[str]) -> str:
    """Serialize people list to JSON string"""
    return json.dumps(people_list) if people_list else ""

def calculate_age(birth_date: date) -> int:
    """Calculate age from birth date"""
    today = date.today()
    age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
    return age

def get_upcoming_birthdays(friends: List[Dict], days_ahead: int = 7) -> List[Dict]:
    """Get upcoming birthdays within specified days"""
    today = date.today()
    upcoming = []
    
    for friend in friends:
        if friend['birth_date']:
            # Create birthday for current year
            birthday_this_year = friend['birth_date'].replace(year=today.year)
            
            # If birthday already passed this year, check next year
            if birthday_this_year < today:
                birthday_this_year = birthday_this_year.replace(year=today.year + 1)
            
            days_until = (birthday_this_year - today).days
            
            if 0 <= days_until <= days_ahead:
                upcoming.append({
                    **friend,
                    'days_until': days_until,
                    'birthday_date': birthday_this_year,
                    'age': calculate_age(friend['birth_date']) + (1 if birthday_this_year.year > friend['birth_date'].year else 0)
                })
    
    return sorted(upcoming, key=lambda x: x['days_until'])

def get_today_birthdays(friends: List[Dict]) -> List[Dict]:
    """Get friends who have birthday today"""
    today = date.today()
    birthdays_today = []
    
    for friend in friends:
        if friend['birth_date']:
            if (friend['birth_date'].day == today.day and 
                friend['birth_date'].month == today.month):
                birthdays_today.append({
                    **friend,
                    'age': calculate_age(friend['birth_date'])
                })
    
    return birthdays_today

def format_reminder_text(reminder: Dict) -> str:
    """Format reminder for display"""
    difficulty_emoji = get_difficulty_emoji(reminder['difficulty'])
    
    text = (
        f"{difficulty_emoji} *{reminder['title']}*\n"
        f"📅 {format_date(reminder['reminder_date'])}\n"
        f"⏰ {format_time(reminder.get('reminder_time'))}\n"
    )
    
    if reminder.get('location'):
        text += f"📍 {reminder['location']}\n"
    
    if reminder.get('address'):
        text += f"🏠 {reminder['address']}\n"
    
    if reminder.get('people'):
        people_list = parse_people_list(reminder['people'])
        if people_list:
            text += f"👥 {', '.join(people_list)}\n"
    
    if reminder.get('description'):
        text += f"📝 {reminder['description']}\n"
    
    if reminder['is_completed']:
        text += f"✅ *Выполнено*\n"
    
    return text

def format_friend_text(friend: Dict) -> str:
    """Format friend information for display"""
    text = f"👥 *{friend['full_name']}*\n"
    
    if friend.get('birth_date'):
        age = calculate_age(friend['birth_date'])
        text += f"🎂 {format_date(friend['birth_date'])} ({age} лет)\n"
    
    if friend.get('city'):
        text += f"🏙️ {friend['city']}\n"
    
    if friend.get('notes'):
        text += f"📝 {friend['notes']}\n"
    
    if friend.get('description'):
        text += f"📄 {friend['description']}\n"
    
    return text

def format_training_text(training: Dict) -> str:
    """Format training information for display"""
    type_emoji = get_training_type_emoji(training['training_type'])
    
    text = (
        f"{type_emoji} *{training['title']}*\n"
        f"📅 {format_date(training['training_date'])}\n"
        f"⏰ {format_time(training.get('training_time'))}\n"
    )
    
    if training.get('location'):
        text += f"📍 {training['location']}\n"
    
    if training.get('description'):
        text += f"📝 {training['description']}\n"
    
    if training['is_completed']:
        text += f"✅ *Выполнено*\n"
    
    return text

async def save_excel_template() -> BytesIO:
    """Create Excel template for friends import"""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Друзья"
    
    # Headers
    headers = ["ФИО", "Дата рождения", "Город", "Заметки", "Описание"]
    
    # Style for headers
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    
    # Apply headers
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
    
    # Sample data
    sample_data = [
        ["Иванов Иван Иванович", "15.05.1990", "Москва", "Друг детства", "Программист"],
        ["Петров Петр Петрович", "20.12.1985", "Санкт-Петербург", "Коллега", "Менеджер"],
        ["Сидорова Анна Сергеевна", "08.03.1992", "Екатеринбург", "Подруга", "Дизайнер"]
    ]
    
    for row, data in enumerate(sample_data, 2):
        for col, value in enumerate(data, 1):
            ws.cell(row=row, column=col, value=value)
    
    # Adjust column widths
    column_widths = [25, 15, 15, 30, 30]
    for col, width in enumerate(column_widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = width
    
    # Save to BytesIO
    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    
    return buffer

def validate_excel_data(data: List[List[str]]) -> List[Dict[str, Any]]:
    """Validate and parse Excel data for friends import"""
    valid_friends = []
    errors = []
    
    for row_num, row in enumerate(data, 2):  # Start from row 2 (skip headers)
        if len(row) < 5:
            errors.append(f"Строка {row_num}: недостаточно колонок")
            continue
        
        friend_data = {
            'full_name': row[0].strip() if row[0] else None,
            'birth_date': None,
            'city': row[2].strip() if len(row) > 2 and row[2] else None,
            'notes': row[3].strip() if len(row) > 3 and row[3] else None,
            'description': row[4].strip() if len(row) > 4 and row[4] else None
        }
        
        # Validate required fields
        if not friend_data['full_name']:
            errors.append(f"Строка {row_num}: ФИО обязательно")
            continue
        
        # Parse birth date
        if row[1] and row[1].strip():
            birth_date = parse_date(row[1].strip())
            if birth_date:
                friend_data['birth_date'] = birth_date
            else:
                errors.append(f"Строка {row_num}: неверный формат даты рождения")
                continue
        
        valid_friends.append(friend_data)
    
    return valid_friends, errors
