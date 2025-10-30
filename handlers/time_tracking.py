from aiogram import Router, F
from aiogram.types import Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from datetime import datetime
from database.models import TimeRecord, User
from keyboards.keyboards import get_main_keyboard
from utils.helpers import calculate_work_time
from config import config

router = Router()

# Создаем engine и sessionmaker один раз при запуске, а не для каждого сообщения
engine = create_async_engine(config.DATABASE_URL, echo=True)
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)
@router.message(F.text == "✅ Пришел")
async def start_work(message: Message):
    user_id = message.from_user.id
    now = datetime.now()
    # ВЕРНИ .time() - сохраняй только время
    current_time = now.time()

    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == user_id)
        )

        if not user:
            await message.answer(
                "⚠️ Пожалуйста, сначала используйте команду /start для регистрации!",
                reply_markup=get_main_keyboard()
            )
            return

        # Проверяем, есть ли уже запись на сегодня
        result = await session.execute(
            select(TimeRecord).where(
                TimeRecord.user_id == user.id,
                TimeRecord.date == now.date()
            )
        )
        existing_record = result.scalar_one_or_none()

        if existing_record:
            await message.answer("⚠️ Вы уже отметили начало рабочего дня сегодня!")
            return

        # Создаем новую запись времени
        time_record = TimeRecord(
            user_id=user.id,
            date=now.date(),
            start_time=current_time,  # Передаем time, а не datetime
            status='working'
        )
        session.add(time_record)
        await session.commit()

        await message.answer(
            f"✅ Начало рабочего дня зафиксировано!\n"
            f"🕒 Время: {now.strftime('%H:%M')}",
            reply_markup=get_main_keyboard()
        )

@router.message(F.text == "⏸ Перерыв")
async def toggle_break(message: Message):
    user_id = message.from_user.id
    now = datetime.now()
    # ВЕРНИ .time()
    current_time = now.time()

    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == user_id)
        )

        if not user:
            await message.answer("⚠️ Пожалуйста, сначала используйте команду /start!")
            return

        result = await session.execute(
            select(TimeRecord).where(
                TimeRecord.user_id == user.id,
                TimeRecord.date == now.date()
            )
        )
        time_record = result.scalar_one_or_none()

        if not time_record:
            await message.answer("⚠️ Сначала отметьте начало рабочего дня!")
            return

        if time_record.status == 'working':
            time_record.break_start = current_time  # time, а не datetime
            time_record.status = 'break'
            await session.commit()
            await message.answer("⏸ Перерыв начат")
        elif time_record.status == 'break':
            time_record.break_end = current_time  # time, а не datetime
            time_record.status = 'working'
            await session.commit()
            await message.answer("▶️ Перерыв завершен")

@router.message(F.text == "🏠 Ушел")
async def end_work(message: Message):
    user_id = message.from_user.id
    now = datetime.now()
    # ВЕРНИ .time()
    current_time = now.time()

    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == user_id)
        )

        if not user:
            await message.answer("⚠️ Пожалуйста, сначала используйте команду /start!")
            return

        result = await session.execute(
            select(TimeRecord).where(
                TimeRecord.user_id == user.id,
                TimeRecord.date == now.date()
            )
        )
        time_record = result.scalar_one_or_none()

        if not time_record:
            await message.answer("⚠️ Сначала отметьте начало рабочего дня!")
            return

        if time_record.status == 'break' and time_record.break_start and not time_record.break_end:
            time_record.break_end = current_time  # time, а не datetime
            time_record.status = 'working'
            await session.commit()
            await message.answer("⏸ Перерыв автоматически завершен")

        time_record.end_time = current_time  # time, а не datetime
        time_record.status = 'finished'

        work_time = calculate_work_time(time_record)
        await session.commit()

        response_text = f"🏠 Конец рабочего дня зафиксирован!\n"
        response_text += f"🕒 Время: {now.strftime('%H:%M')}\n"
        response_text += f"⏱ Отработано: {work_time}\n"

        if time_record.break_start and time_record.break_end:
            # Для time объектов нужно использовать datetime.combine для расчетов
            break_start_dt = datetime.combine(time_record.date, time_record.break_start)
            break_end_dt = datetime.combine(time_record.date, time_record.break_end)
            break_duration = break_end_dt - break_start_dt
            break_minutes = int(break_duration.total_seconds() // 60)
            response_text += f"⏸ Перерыв: {break_minutes} минут\n"

        await message.answer(response_text, reply_markup=get_main_keyboard())