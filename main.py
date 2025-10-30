import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from config import config

from handlers import start, time_tracking, finance, tasks, admin, schedule
from reminders import start_reminder_scheduler

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

async def main():
    bot = Bot(token=config.BOT_TOKEN)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    # Register routers
    dp.include_router(start.router)
    dp.include_router(time_tracking.router)
    dp.include_router(finance.router)
    dp.include_router(tasks.router)
    dp.include_router(admin.router)
    dp.include_router(schedule.router)



    # Запускаем планировщик напоминаний в фоне, передавая bot
    asyncio.create_task(start_reminder_scheduler(bot))

    print("🤖 Бот запущен и готов к работе!")
    print("🔄 Планировщик напоминаний активен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())