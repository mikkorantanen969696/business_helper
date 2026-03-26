from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from datetime import datetime, time, date, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List
import asyncio

from database import Reminder, Friend, User
from utils import get_today_birthdays, format_date, format_friend_text
from config import settings
from aiogram import Bot
import logging

logger = logging.getLogger(__name__)

class NotificationScheduler:
    def __init__(self, bot: Bot):
        self.bot = bot
        self.scheduler = AsyncIOScheduler()
        self.setup_jobs()
    
    def setup_jobs(self):
        """Setup scheduled jobs"""
        # Daily birthday check at 9:00 AM
        self.scheduler.add_job(
            self.check_birthdays,
            CronTrigger(hour=9, minute=0),
            id="birthdays_check",
            name="Daily birthday check",
            replace_existing=True
        )
        
        # Daily reminder check every hour
        self.scheduler.add_job(
            self.check_reminders,
            CronTrigger(minute=0),
            id="reminders_check",
            name="Hourly reminder check",
            replace_existing=True
        )
        
        # Daily statistics at 9:00 PM
        self.scheduler.add_job(
            self.send_daily_statistics,
            CronTrigger(hour=21, minute=0),
            id="daily_stats",
            name="Daily statistics",
            replace_existing=True
        )
    
    async def start(self):
        """Start the scheduler"""
        self.scheduler.start()
        logger.info("Scheduler started")
    
    async def shutdown(self):
        """Shutdown the scheduler"""
        self.scheduler.shutdown()
        logger.info("Scheduler shutdown")
    
    async def check_birthdays(self):
        """Check for today's birthdays and send notifications"""
        from database import async_session
        
        async with async_session() as session:
            try:
                # Get owner user
                user_result = await session.execute(
                    select(User).where(User.telegram_id == settings.owner_id)
                )
                user = user_result.scalar_one_or_none()
                
                if not user:
                    logger.warning("Owner user not found")
                    return
                
                # Get all friends
                friends_result = await session.execute(
                    select(Friend).where(Friend.user_id == user.id)
                )
                friends = friends_result.scalars().all()
                
                # Convert to list format for utils function
                friends_list = []
                for friend in friends:
                    friends_list.append({
                        'id': friend.id,
                        'full_name': friend.full_name,
                        'birth_date': friend.birth_date,
                        'city': friend.city,
                        'notes': friend.notes,
                        'description': friend.description
                    })
                
                today_birthdays = get_today_birthdays(friends_list)
                
                if today_birthdays:
                    message = "🎂 **Сегодня день рождения!**\n\n"
                    
                    for birthday_friend in today_birthdays:
                        message += f"🎉 {birthday_friend['full_name']} ({birthday_friend['age']} лет)\n"
                        
                        if birthday_friend.get('city'):
                            message += f"🏙️ {birthday_friend['city']}\n"
                        
                        if birthday_friend.get('notes'):
                            message += f"📝 {birthday_friend['notes']}\n"
                        
                        message += "\n"
                    
                    message += "🎊 Не забудь поздравить!"
                    
                    await self.bot.send_message(
                        chat_id=settings.owner_id,
                        text=message
                    )
                    
                    logger.info(f"Sent birthday notification for {len(today_birthdays)} friends")
                
            except Exception as e:
                logger.error(f"Error checking birthdays: {e}")
    
    async def check_reminders(self):
        """Check for upcoming reminders and send notifications"""
        from database import async_session
        
        async with async_session() as session:
            try:
                # Get owner user
                user_result = await session.execute(
                    select(User).where(User.telegram_id == settings.owner_id)
                )
                user = user_result.scalar_one_or_none()
                
                if not user:
                    logger.warning("Owner user not found")
                    return
                
                # Get reminders for today and tomorrow
                today = date.today()
                tomorrow = today + timedelta(days=1)
                
                reminders_result = await session.execute(
                    select(Reminder)
                    .where(Reminder.user_id == user.id)
                    .where(Reminder.is_completed == False)
                    .where(
                        (Reminder.reminder_date == today) |
                        (Reminder.reminder_date == tomorrow)
                    )
                )
                reminders = reminders_result.scalars().all()
                
                current_time = datetime.now().time()
                
                for reminder in reminders:
                    should_notify = False
                    notification_text = ""
                    
                    if reminder.reminder_date == today:
                        # Today's reminders
                        if reminder.reminder_time:
                            # Check if it's time to notify (15 minutes before)
                            reminder_datetime = datetime.combine(today, reminder.reminder_time)
                            notification_time = reminder_datetime - timedelta(minutes=15)
                            
                            current_datetime = datetime.now()
                            
                            if (current_datetime >= notification_time and 
                                current_datetime < reminder_datetime):
                                should_notify = True
                                notification_text = f"⏰ **Напоминание через 15 минут!**\n\n"
                        else:
                            # Reminders without specific time - notify at 9:00 AM
                            if current_time.hour == 9 and current_time.minute == 0:
                                should_notify = True
                                notification_text = f"📝 **Напоминание на сегодня:**\n\n"
                    
                    elif reminder.reminder_date == tomorrow:
                        # Tomorrow's reminders - notify at 9:00 PM
                        if current_time.hour == 21 and current_time.minute == 0:
                            should_notify = True
                            notification_text = f"📅 **Напоминание на завтра:**\n\n"
                    
                    if should_notify:
                        notification_text += f"📌 **{reminder.title}**\n"
                        notification_text += f"📅 {format_date(reminder.reminder_date)}\n"
                        
                        if reminder.reminder_time:
                            notification_text += f"⏰ {format_time(reminder.reminder_time)}\n"
                        
                        if reminder.location:
                            notification_text += f"📍 {reminder.location}\n"
                        
                        if reminder.address:
                            notification_text += f"🏠 {reminder.address}\n"
                        
                        if reminder.description:
                            notification_text += f"📝 {reminder.description}\n"
                        
                        await self.bot.send_message(
                            chat_id=settings.owner_id,
                            text=notification_text
                        )
                        
                        logger.info(f"Sent reminder notification: {reminder.title}")
                
            except Exception as e:
                logger.error(f"Error checking reminders: {e}")
    
    async def send_daily_statistics(self):
        """Send daily statistics at 9:00 PM"""
        from database import async_session
        from utils import get_difficulty_emoji
        
        async with async_session() as session:
            try:
                # Get owner user
                user_result = await session.execute(
                    select(User).where(User.telegram_id == settings.owner_id)
                )
                user = user_result.scalar_one_or_none()
                
                if not user:
                    logger.warning("Owner user not found")
                    return
                
                # Get today's completed tasks
                today = date.today()
                
                reminders_result = await session.execute(
                    select(Reminder)
                    .where(Reminder.user_id == user.id)
                    .where(Reminder.reminder_date == today)
                )
                reminders = reminders_result.scalars().all()
                
                completed_count = sum(1 for r in reminders if r.is_completed)
                total_count = len(reminders)
                
                # Get training stats
                trainings_result = await session.execute(
                    select(Training)
                    .where(Training.user_id == user.id)
                    .where(Training.training_date == today)
                )
                trainings = trainings_result.scalars().all()
                
                completed_trainings = sum(1 for t in trainings if t.is_completed)
                total_trainings = len(trainings)
                
                # Format message
                message = f"📊 **Итоги дня ({format_date(today)})**\n\n"
                
                if total_count > 0:
                    completion_rate = (completed_count / total_count) * 100
                    message += f"📝 Задачи: {completed_count}/{total_count} выполнено ({completion_rate:.1f}%)\n"
                else:
                    message += f"📝 Задач на сегодня не было\n"
                
                if total_trainings > 0:
                    training_rate = (completed_trainings / total_trainings) * 100
                    message += f"🏆 Тренировки: {completed_trainings}/{total_trainings} выполнено ({training_rate:.1f}%)\n"
                else:
                    message += f"🏆 Тренировок сегодня не было\n"
                
                # Add motivational message
                if total_count > 0 and completion_rate >= 80:
                    message += f"\n🎉 Отличный результат! Ты молодец!"
                elif total_count > 0 and completion_rate >= 50:
                    message += f"\n💪 Хорошая работа! Продолжай в том же духе!"
                elif total_count > 0:
                    message += f"\n🤔 Есть куда расти, но не сдавайся!"
                else:
                    message += f"\n😴 Отдых - это тоже работа!"
                
                await self.bot.send_message(
                    chat_id=settings.owner_id,
                    text=message
                )
                
                logger.info("Sent daily statistics")
                
            except Exception as e:
                logger.error(f"Error sending daily statistics: {e}")
    
    async def schedule_reminder_notification(self, reminder_id: int, reminder_date: date, reminder_time: time = None):
        """Schedule a specific reminder notification"""
        try:
            if reminder_time:
                # Schedule 15 minutes before reminder time
                reminder_datetime = datetime.combine(reminder_date, reminder_time)
                notification_time = reminder_datetime - timedelta(minutes=15)
                
                job_id = f"reminder_{reminder_id}"
                
                self.scheduler.add_job(
                    self.send_specific_reminder,
                    DateTrigger(run_date=notification_time),
                    id=job_id,
                    args=[reminder_id],
                    replace_existing=True
                )
                
                logger.info(f"Scheduled reminder notification for reminder {reminder_id} at {notification_time}")
        
        except Exception as e:
            logger.error(f"Error scheduling reminder notification: {e}")
    
    async def send_specific_reminder(self, reminder_id: int):
        """Send a specific reminder notification"""
        from database import async_session
        
        async with async_session() as session:
            try:
                reminder_result = await session.execute(
                    select(Reminder).where(Reminder.id == reminder_id)
                )
                reminder = reminder_result.scalar_one_or_none()
                
                if not reminder or reminder.is_completed:
                    return
                
                message = f"⏰ **Напоминание через 15 минут!**\n\n"
                message += f"📌 **{reminder.title}**\n"
                message += f"📅 {format_date(reminder.reminder_date)}\n"
                
                if reminder.reminder_time:
                    message += f"⏰ {format_time(reminder.reminder_time)}\n"
                
                if reminder.location:
                    message += f"📍 {reminder.location}\n"
                
                if reminder.address:
                    message += f"🏠 {reminder.address}\n"
                
                if reminder.description:
                    message += f"📝 {reminder.description}\n"
                
                await self.bot.send_message(
                    chat_id=settings.owner_id,
                    text=message
                )
                
                logger.info(f"Sent specific reminder notification: {reminder.title}")
                
            except Exception as e:
                logger.error(f"Error sending specific reminder: {e}")
    
    async def cancel_reminder_notification(self, reminder_id: int):
        """Cancel a specific reminder notification"""
        try:
            job_id = f"reminder_{reminder_id}"
            self.scheduler.remove_job(job_id)
            logger.info(f"Cancelled reminder notification for reminder {reminder_id}")
        except Exception as e:
            logger.error(f"Error cancelling reminder notification: {e}")

# Global scheduler instance
notification_scheduler = None

async def init_scheduler(bot: Bot):
    """Initialize the notification scheduler"""
    global notification_scheduler
    notification_scheduler = NotificationScheduler(bot)
    await notification_scheduler.start()
    return notification_scheduler

def get_scheduler() -> NotificationScheduler:
    """Get the global scheduler instance"""
    return notification_scheduler
