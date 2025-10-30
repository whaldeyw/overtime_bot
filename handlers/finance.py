from aiogram import Router, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from datetime import datetime
from database.models import FinanceReport, TimeRecord, User
from keyboards.keyboards import get_finance_report_keyboard, get_main_keyboard
from utils.helpers import calculate_work_time
from utils.validators import validate_number
from config import config

router = Router()

# Создаем engine и sessionmaker один раз при запуске
engine = create_async_engine(config.DATABASE_URL, echo=True)
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

class FinanceReportStates(StatesGroup):
    waiting_for_start_balance = State()
    waiting_for_revenue = State()
    waiting_for_expenses = State()
    waiting_for_notes = State()


@router.message(F.text == "💰 Финансовый отчет")
async def start_finance_report(message: Message, state: FSMContext):
    user_id = message.from_user.id

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Check if financial report already submitted today
        result = await session.execute(
            select(FinanceReport).where(
                FinanceReport.user_id == user_id,
                FinanceReport.date == datetime.now().date()
            )
        )
        existing_report = result.scalar_one_or_none()

    if existing_report:
        await message.answer("⚠️ Финансовый отчет за сегодня уже сдан!")
        return

    await state.set_state(FinanceReportStates.waiting_for_start_balance)
    await message.answer(
        "💵 Введите остаток в кассе на начало дня:",
        reply_markup=get_finance_report_keyboard()
    )


@router.message(F.text == "🔙 Отмена отчета")
async def cancel_finance_report(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "❌ Сдача отчета отменена",
        reply_markup=get_main_keyboard()
    )


@router.message(FinanceReportStates.waiting_for_start_balance)
async def process_start_balance(message: Message, state: FSMContext):
    if not validate_number(message.text):
        await message.answer("⚠️ Введите корректную сумму (только числа):")
        return

    await state.update_data(start_balance=float(message.text))
    await state.set_state(FinanceReportStates.waiting_for_revenue)
    await message.answer("💰 Введите выручку за день:")


@router.message(FinanceReportStates.waiting_for_revenue)
async def process_revenue(message: Message, state: FSMContext):
    if not validate_number(message.text):
        await message.answer("⚠️ Введите корректную сумму (только числа):")
        return

    await state.update_data(revenue=float(message.text))
    await state.set_state(FinanceReportStates.waiting_for_expenses)
    await message.answer("📉 Введите расходы за день:")


@router.message(FinanceReportStates.waiting_for_expenses)
async def process_expenses(message: Message, state: FSMContext):
    if not validate_number(message.text):
        await message.answer("⚠️ Введите корректную сумму (только числа):")
        return

    await state.update_data(expenses=float(message.text))
    await state.set_state(FinanceReportStates.waiting_for_notes)
    await message.answer("📝 Введите примечания (или '-' если нет):")


@router.message(FinanceReportStates.waiting_for_notes)
async def process_notes(message: Message, state: FSMContext):
    data = await state.get_data()
    user_id = message.from_user.id

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Сначала находим пользователя
        user = await session.scalar(
            select(User).where(User.telegram_id == user_id)
        )

        if not user:
            await message.answer("⚠️ Пожалуйста, сначала используйте команду /start!")
            await state.clear()
            return

        finance_report = FinanceReport(
            user_id=user.id,  # Используем user.id из таблицы users
            start_balance=data['start_balance'],
            revenue=data['revenue'],
            expenses=data['expenses'],
            notes=message.text if message.text != '-' else None
        )

        session.add(finance_report)
        await session.commit()

        await state.clear()
        await message.answer(
            "✅ Финансовый отчет успешно сдан!",
            reply_markup=get_main_keyboard()
        )


@router.message(F.text == "🏠 Ушел")
async def end_work(message: Message):
    user_id = message.from_user.id
    now = datetime.now()

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Сначала находим пользователя
        user = await session.scalar(
            select(User).where(User.telegram_id == user_id)
        )

        if not user:
            await message.answer("⚠️ Пожалуйста, сначала используйте команду /start!")
            return

        # Check if financial report is submitted
        result = await session.execute(
            select(FinanceReport).where(
                FinanceReport.user_id == user.id,  # Используем user.id
                FinanceReport.date == now.date()
            )
        )
        finance_report = result.scalar_one_or_none()

        if not finance_report:
            await message.answer(
                "⚠️ Нельзя завершить рабочий день без сдачи финансового отчета!\n"
                "Сначала сдайте отчет через меню '💰 Финансовый отчет'"
            )
            return

        # Get today's time record
        result = await session.execute(
            select(TimeRecord).where(
                TimeRecord.user_id == user.id,  # Используем user.id
                TimeRecord.date == now.date()
            )
        )
        time_record = result.scalar_one_or_none()

        if not time_record:
            await message.answer("⚠️ Сначала отметьте начало рабочего дня!")
            return

        # Если пользователь в перерыве, завершаем перерыв автоматически
        if time_record.status == 'break' and time_record.break_start and not time_record.break_end:
            time_record.break_end = now
            time_record.status = 'working'
            await session.commit()
            await message.answer("⏸ Перерыв автоматически завершен")

        # Завершаем рабочий день
        time_record.end_time = now
        time_record.status = 'finished'

        # Вычисляем отработанное время
        work_time = calculate_work_time(time_record)

        await session.commit()

        # Формируем детальную информацию
        response_text = f"🏠 Конец рабочего дня!\n"
        response_text += f"⏱ Отработано: {work_time}\n"
        response_text += f"📊 Отчет сдан: ✅\n"

        # Добавляем информацию о перерывах
        if time_record.break_start and time_record.break_end:
            break_time = time_record.break_end - time_record.break_start
            break_minutes = int(break_time.total_seconds() // 60)
            response_text += f"⏸ Перерыв: {break_minutes} минут"

        await message.answer(response_text, reply_markup=get_main_keyboard())