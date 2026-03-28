from datetime import datetime, date, time, timedelta
from typing import Optional, List, Dict, Any, Tuple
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


def cell_to_date(val: Any) -> Optional[date]:
    """Дата из ячейки Excel (datetime/date) или строки ДД.ММ.ГГГГ."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()
    if not s:
        return None
    return parse_date(s)


def cell_to_time(val: Any) -> Optional[time]:
    """Время из ячейки или строки ЧЧ:ММ."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.time()
    if isinstance(val, time):
        return val
    s = str(val).strip()
    if not s or s.lower() in ("не указано", "-"):
        return None
    return parse_time(s)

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

def get_calendar_with_reminders_keyboard(reminders: List[Dict], selected_date: date) -> InlineKeyboardMarkup:
    """Generate calendar keyboard with reminder delete buttons"""
    builder = InlineKeyboardBuilder()
    
    # Add reminder delete buttons
    for reminder in reminders:
        builder.button(
            text=f"🗑️ {reminder['title']}", 
            callback_data=f"delete_reminder_{reminder['id']}"
        )
    
    # Add navigation buttons
    builder.button(text="📅 Календарь", callback_data="calendar")
    builder.button(text="➕ Создать напоминание", callback_data="create_reminder")
    builder.button(text="👥 Контакты", callback_data="friends")
    builder.button(text="🏒 Тренировки", callback_data="trainings")
    builder.button(text="📊 Статистика", callback_data="statistics")
    builder.button(text="💾 Бэкап Excel", callback_data="backup_menu")
    
    # Adjust layout
    if reminders:
        builder.adjust(*([1] * len(reminders) + [2, 2, 2]))
    else:
        builder.adjust(2, 2, 2)
    
    return builder.as_markup()

def get_calendar_keyboard() -> InlineKeyboardMarkup:
    """Main menu keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="📅 Календарь", callback_data="calendar")
    builder.button(text="➕ Создать напоминание", callback_data="create_reminder")
    builder.button(text="👥 Контакты", callback_data="friends")
    builder.button(text="🏒 Тренировки", callback_data="trainings")
    builder.button(text="📊 Статистика", callback_data="statistics")
    builder.button(text="�️ План на ближайшее время", callback_data="upcoming_plan")
    builder.button(text="� Бэкап Excel", callback_data="backup_menu")
    builder.adjust(2)
    return builder.as_markup()


def get_backup_menu_keyboard() -> InlineKeyboardMarkup:
    """Меню экспорта/импорта полной БД в Excel."""
    builder = InlineKeyboardBuilder()
    builder.button(text="⬇️ Скачать Excel (вся БД)", callback_data="backup_export")
    builder.button(text="⬆️ Добавить из Excel", callback_data="backup_import_merge")
    builder.button(text="🔄 Заменить всё из Excel", callback_data="backup_import_replace")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(1)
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
    builder.adjust(1)
    return builder.as_markup()

def get_friends_list_keyboard(friends: List[Dict]) -> InlineKeyboardMarkup:
    """Generate keyboard for friends list with delete buttons"""
    builder = InlineKeyboardBuilder()
    
    for friend in friends:
        # Add friend info button
        builder.button(
            text=f"🗑️ {friend['full_name']}", 
            callback_data=f"delete_friend_{friend['id']}"
        )
    
    # Add navigation buttons
    builder.button(text="➕ Добавить контакт", callback_data="add_friend")
    builder.button(text="📂 Импорт из Excel", callback_data="import_friends")
    builder.button(text="🔔 День рождения сегодня", callback_data="birthday_today")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    
    # Adjust layout - friend buttons in 1 column, navigation in 2 columns
    if friends:
        builder.adjust(*([1] * len(friends) + [2, 1, 1]))
    else:
        builder.adjust(2, 1, 1)
    
    return builder.as_markup()

def get_friends_menu_keyboard() -> InlineKeyboardMarkup:
    """Friends menu keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="👥 Список", callback_data="friends_list")
    builder.button(text="➕ Добавить контакт", callback_data="add_friend")
    builder.button(text="📂 Импорт из Excel", callback_data="import_friends")
    builder.button(text="🔔 День рождения сегодня", callback_data="birthday_today")
    builder.button(text="⬅️ Назад", callback_data="back_to_main")
    builder.adjust(2)
    return builder.as_markup()

def get_trainings_menu_keyboard() -> InlineKeyboardMarkup:
    """Trainings menu keyboard"""
    builder = InlineKeyboardBuilder()
    builder.button(text="🏒 Хоккей", callback_data="training_hockey")
    builder.button(text="� Статистика тренировок", callback_data="training_stats")
    builder.button(text="�️ План на ближайшее время", callback_data="upcoming_plan")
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
            d = reminder.get('difficulty')
            if d in difficulty_counts:
                difficulty_counts[d] += 1
        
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
        f"{difficulty_emoji} {reminder['title']}\n"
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
        text += f"✅ Выполнено\n"
    
    return text

def format_friend_text(friend: Dict) -> str:
    """Format friend information for display"""
    text = f"👥 {friend['full_name']}\n"
    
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
        f"{type_emoji} {training['title']}\n"
        f"📅 {format_date(training['training_date'])}\n"
        f"⏰ {format_time(training.get('training_time'))}\n"
    )
    
    if training.get('location'):
        text += f"📍 {training['location']}\n"
    
    if training.get('description'):
        text += f"📝 {training['description']}\n"
    
    if training['is_completed']:
        text += f"✅ Выполнено\n"
    
    return text

async def save_excel_template() -> BytesIO:
    """Create Excel template for friends import"""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Контакты"
    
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
        ["Иванов Иван Иванович", "15.05.1990", "Москва", "Знакомый с детства", "Программист"],
        ["Петров Петр Петрович", "20.12.1985", "Санкт-Петербург", "Коллега", "Менеджер"],
        ["Сидорова Анна Сергеевна", "08.03.1992", "Екатеринбург", "Коллега", "Дизайнер"]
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


def _cell_to_bool(val: Any) -> bool:
    if val is None or val == "":
        return False
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    return s in ("1", "true", "yes", "y", "да", "д", "x", "v", "✓")


def _sheet_rows_to_dicts(ws) -> List[Dict[str, Any]]:
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        return []
    headers = [str(h).strip().lower() if h is not None else "" for h in rows[0]]
    out: List[Dict[str, Any]] = []
    for row in rows[1:]:
        cells = [row[i] if i < len(row) else None for i in range(len(headers))]
        if all(
            c is None or (isinstance(c, str) and not str(c).strip())
            for c in cells
        ):
            continue
        rowd: Dict[str, Any] = {}
        for i, h in enumerate(headers):
            if not h:
                continue
            rowd[h] = cells[i] if i < len(cells) else None
        out.append(rowd)
    return out


async def export_full_database_excel(session, user_db_id: int) -> BytesIO:
    """Все напоминания, контакты и тренировки пользователя — несколько листов в одном .xlsx."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from sqlalchemy import select
    from database import Reminder, Friend, Training

    r = await session.execute(
        select(Reminder).where(Reminder.user_id == user_db_id).order_by(Reminder.id)
    )
    reminders = r.scalars().all()
    r = await session.execute(
        select(Friend).where(Friend.user_id == user_db_id).order_by(Friend.id)
    )
    friends = r.scalars().all()
    r = await session.execute(
        select(Training).where(Training.user_id == user_db_id).order_by(Training.id)
    )
    trainings = r.scalars().all()

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")

    def write_header(ws, headers: List[str]) -> None:
        ws.append(headers)
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=c)
            cell.font = header_font
            cell.fill = header_fill

    ws_readme = wb.create_sheet("readme", 0)
    ws_readme["A1"] = "Бэкап business_helper"
    ws_readme["A2"] = (
        "Листы: reminders, friends, trainings. Заголовки — строка 1 (англ.). "
        "Даты: ДД.ММ.ГГГГ, время: ЧЧ:ММ, выполнено: да/нет."
    )

    ws_rem = wb.create_sheet("reminders")
    h_rem = [
        "title",
        "description",
        "reminder_date",
        "reminder_time",
        "location",
        "difficulty",
        "address",
        "people",
        "is_completed",
    ]
    write_header(ws_rem, h_rem)
    for rem in reminders:
        tstr = rem.reminder_time.strftime("%H:%M") if rem.reminder_time else ""
        ws_rem.append(
            [
                rem.title,
                rem.description or "",
                format_date(rem.reminder_date),
                tstr,
                rem.location or "",
                rem.difficulty or "",
                rem.address or "",
                rem.people or "",
                "да" if rem.is_completed else "нет",
            ]
        )

    ws_fr = wb.create_sheet("friends")
    h_fr = ["full_name", "birth_date", "city", "notes", "description"]
    write_header(ws_fr, h_fr)
    for f in friends:
        ws_fr.append(
            [
                f.full_name,
                format_date(f.birth_date) if f.birth_date else "",
                f.city or "",
                f.notes or "",
                f.description or "",
            ]
        )

    ws_tr = wb.create_sheet("trainings")
    h_tr = [
        "training_type",
        "title",
        "description",
        "training_date",
        "training_time",
        "location",
        "is_completed",
    ]
    write_header(ws_tr, h_tr)
    for t in trainings:
        tt = t.training_time.strftime("%H:%M") if t.training_time else ""
        ws_tr.append(
            [
                t.training_type,
                t.title,
                t.description or "",
                format_date(t.training_date),
                tt,
                t.location or "",
                "да" if t.is_completed else "нет",
            ]
        )

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def parse_full_backup_excel(buf: BytesIO) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """
    Читает листы reminders, friends, trainings.
    Возвращает три списка полей для создания моделей и список ошибок (строки с пояснениями).
    """
    import openpyxl

    errors: List[str] = []
    reminders_out: List[Dict[str, Any]] = []
    friends_out: List[Dict[str, Any]] = []
    trainings_out: List[Dict[str, Any]] = []

    wb = openpyxl.load_workbook(buf, read_only=True, data_only=True)
    name_map = {n.lower(): n for n in wb.sheetnames}

    def rows_for(sheet_name: str) -> List[Dict[str, Any]]:
        key = sheet_name.lower()
        if key not in name_map:
            return []
        return _sheet_rows_to_dicts(wb[name_map[key]])

    for i, d in enumerate(rows_for("reminders"), start=2):
        title = d.get("title")
        if title is None or not str(title).strip():
            continue
        title = str(title).strip()
        ds = d.get("reminder_date")
        if ds is None or (isinstance(ds, str) and not str(ds).strip()):
            errors.append(f"reminders строка {i}: нет reminder_date")
            continue
        reminder_date = cell_to_date(ds)
        if not reminder_date:
            errors.append(f"reminders строка {i}: неверная дата (нужно ДД.ММ.ГГГГ)")
            continue
        tm_raw = d.get("reminder_time")
        reminder_time = None
        if tm_raw is not None and str(tm_raw).strip() and str(tm_raw).strip().lower() not in ("не указано", "-"):
            reminder_time = cell_to_time(tm_raw)
            if not reminder_time:
                errors.append(f"reminders строка {i}: неверное время (ЧЧ:ММ)")
                continue
        desc = d.get("description")
        reminders_out.append(
            {
                "title": title,
                "description": str(desc).strip() if desc is not None and str(desc).strip() else None,
                "reminder_date": reminder_date,
                "reminder_time": reminder_time,
                "location": str(d.get("location")).strip() if d.get("location") else None,
                "difficulty": (
                    str(d.get("difficulty")).strip()
                    if d.get("difficulty") is not None and str(d.get("difficulty")).strip()
                    else "easy"
                ),
                "address": str(d.get("address")).strip() if d.get("address") else None,
                "people": str(d.get("people")).strip() if d.get("people") else None,
                "is_completed": _cell_to_bool(d.get("is_completed")),
            }
        )

    for i, d in enumerate(rows_for("friends"), start=2):
        fn = d.get("full_name")
        if fn is None or not str(fn).strip():
            continue
        full_name = str(fn).strip()
        bd_raw = d.get("birth_date")
        birth_date = None
        if bd_raw is not None and str(bd_raw).strip():
            birth_date = cell_to_date(bd_raw)
            if not birth_date:
                errors.append(f"friends строка {i}: неверная дата рождения")
                continue
        friends_out.append(
            {
                "full_name": full_name,
                "birth_date": birth_date,
                "city": str(d.get("city")).strip() if d.get("city") else None,
                "notes": str(d.get("notes")).strip() if d.get("notes") else None,
                "description": str(d.get("description")).strip() if d.get("description") else None,
            }
        )

    for i, d in enumerate(rows_for("trainings"), start=2):
        tt = d.get("training_type")
        tit = d.get("title")
        d_raw = d.get("training_date")
        if not tt or not str(tt).strip():
            continue
        if not tit or not str(tit).strip():
            errors.append(f"trainings строка {i}: нужны training_type и title")
            continue
        if d_raw is None or (isinstance(d_raw, str) and not str(d_raw).strip()):
            errors.append(f"trainings строка {i}: нет training_date")
            continue
        training_date = cell_to_date(d_raw)
        if not training_date:
            errors.append(f"trainings строка {i}: неверная дата")
            continue
        tm_raw = d.get("training_time")
        training_time = None
        if tm_raw is not None and str(tm_raw).strip() and str(tm_raw).strip().lower() not in ("не указано", "-"):
            training_time = cell_to_time(tm_raw)
            if not training_time:
                errors.append(f"trainings строка {i}: неверное время")
                continue
        trainings_out.append(
            {
                "training_type": str(tt).strip(),
                "title": str(tit).strip(),
                "description": str(d.get("description")).strip() if d.get("description") else None,
                "training_date": training_date,
                "training_time": training_time,
                "location": str(d.get("location")).strip() if d.get("location") else None,
                "is_completed": _cell_to_bool(d.get("is_completed")),
            }
        )

    wb.close()
    return reminders_out, friends_out, trainings_out, errors
