import asyncio
import logging
from datetime import datetime
from sqlalchemy import select
from database.models import Task, User
from aiogram import Bot

# Настройка логирования
logger = logging.getLogger(__name__)


async def check_and_send_reminders(bot: Bot):
    """Проверка и отправка напоминаний"""
    from handlers.tasks import AsyncSessionLocal

    try:
        async with AsyncSessionLocal() as session:
            # Находим задачи, для которых пора отправить напоминание
            result = await session.execute(
                select(Task, User).join(User).where(
                    Task.is_recurring == True,
                    Task.next_reminder <= datetime.now(),
                    Task.status != 'completed'
                )
            )
            tasks_for_reminder = result.all()

            if not tasks_for_reminder:
                return

            for task, user in tasks_for_reminder:
                try:
                    # Отправляем напоминание
                    reminder_text = f"🔔 <b>Напоминание о задаче</b>\n\n"
                    reminder_text += f"📝 {task.title}\n"
                    if task.description:
                        reminder_text += f"📄 {task.description}\n"
                    reminder_text += f"🔄 {get_recurrence_name(task.recurrence_pattern)}\n"
                    reminder_text += f"⏰ Время напоминания: {task.reminder_time.strftime('%H:%M') if task.reminder_time else 'Не установлено'}\n"

                    await bot.send_message(
                        chat_id=user.telegram_id,
                        text=reminder_text,
                        parse_mode='HTML'
                    )

                    # Обновляем следующее напоминание
                    from handlers.tasks import calculate_next_reminder

                    # Вычисляем следующее напоминание
                    if task.due_date and task.reminder_time:
                        task.next_reminder = calculate_next_reminder(
                            task.due_date,
                            task.reminder_time.time() if hasattr(task.reminder_time, 'time') else task.reminder_time,
                            task.recurrence_pattern,
                            task.recurrence_days
                        )

                    logger.info(f"✅ Напоминание отправлено пользователю {user.first_name} для задачи '{task.title}'")

                except Exception as e:
                    logger.error(f"❌ Ошибка отправки напоминания пользователю {user.first_name}: {e}")

            await session.commit()

    except Exception as e:
        logger.error(f"❌ Ошибка в процессе проверки напоминаний: {e}")


def get_recurrence_name(pattern: str) -> str:
    """Возвращает читаемое название паттерна повторения"""
    names = {
        'daily': 'Ежедневно',
        'weekly': 'Еженедельно',
        'monthly': 'Ежемесячно',
        'custom': 'Выборочные дни'
    }
    return names.get(pattern, 'Разово')


async def start_reminder_scheduler(bot: Bot):
    """Запуск планировщика напоминаний"""
    logger.info("🔄 Планировщик напоминаний запущен")

    while True:
        try:
            await check_and_send_reminders(bot)
            # Ждем 30 секунд перед следующей проверкой
            await asyncio.sleep(30)
        except Exception as e:
            logger.error(f"❌ Ошибка в планировщике напоминаний: {e}")
            await asyncio.sleep(60)  # Ждем минуту при ошибке