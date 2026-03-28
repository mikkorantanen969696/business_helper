import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import settings
from database import async_session, init_db
from handlers import router
from scheduler import init_scheduler

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(
    token=settings.bot_token,
    default=DefaultBotProperties(
        parse_mode=ParseMode.HTML,
        disable_notification=False,
    ),
)

dp = Dispatcher(storage=MemoryStorage())


async def session_middleware(handler, event, data):
    async with async_session() as session:
        data["session"] = session
        return await handler(event, data)


async def main():
    await init_db()
    dp.update.middleware(session_middleware)
    dp.include_router(router)
    await init_scheduler(bot)
    logger.info("Starting bot...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
