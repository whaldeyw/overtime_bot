from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from datetime import datetime, timedelta, date
from database.models import WorkSchedule, User, TimeRecord, Task
from keyboards.keyboards import get_main_keyboard, get_admin_keyboard
from config import config
import calendar

router = Router()

# Создаем engine и sessionmaker для работы с базой данных
engine = create_async_engine(config.DATABASE_URL, echo=True)
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


class ScheduleStates(StatesGroup):
    # Состояния для добавления одной смены
    waiting_for_employee = State()
    waiting_for_date = State()
    waiting_for_day_type = State()
    waiting_for_start_time = State()
    waiting_for_end_time = State()

    # Состояния для массового добавления
    waiting_for_batch_date = State()
    waiting_for_batch_type = State()


# ==================== ПОЛЬЗОВАТЕЛЬСКИЕ ФУНКЦИИ ====================

@router.message(F.text == "📊 График")
async def show_my_schedule(message: Message):
    """Показать график сотрудника на текущий месяц"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        user_id = message.from_user.id

        user = await session.scalar(
            select(User).where(User.telegram_id == user_id)
        )

        if not user:
            await message.answer("⚠️ Пожалуйста, сначала используйте команду /start!")
            return

        # Получаем текущий месяц
        today = datetime.now().date()
        first_day = today.replace(day=1)
        last_day = (first_day + timedelta(days=32)).replace(day=1) - timedelta(days=1)

        # Получаем график на месяц
        result = await session.execute(
            select(WorkSchedule).where(
                WorkSchedule.user_id == user.id,
                WorkSchedule.date >= first_day,
                WorkSchedule.date <= last_day
            ).order_by(WorkSchedule.date)
        )
        schedules = result.scalars().all()

        # Создаем календарь
        cal = calendar.monthcalendar(today.year, today.month)
        month_name = calendar.month_name[today.month]

        schedule_text = f"📅 Ваш график на {month_name} {today.year}:\n\n"

        # Словарь для хранения графика по дням
        schedule_dict = {schedule.date: schedule for schedule in schedules}

        for week in cal:
            for day in week:
                if day == 0:
                    schedule_text += "    "
                    continue

                current_date = date(today.year, today.month, day)
                day_schedule = schedule_dict.get(current_date)

                # Определяем эмодзи для дня
                if day == today.day:
                    day_emoji = "🔸"  # Оранжевый ромб для текущего дня
                elif day_schedule and day_schedule.day_type == 'day_off':
                    day_emoji = "🔴"  # Красный кружок для выходных
                elif day_schedule and day_schedule.day_type == 'vacation':
                    day_emoji = "🟣"  # Фиолетовый кружок для отпуска
                elif day_schedule and day_schedule.day_type == 'work':
                    day_emoji = "🟢"  # Зеленый кружок для рабочих дней
                else:
                    day_emoji = "⚪"  # Белый кружок для не назначенных дней

                schedule_text += f"{day_emoji}{day:2d} "

                # ОДИН блок условий для текста
                if day_schedule:
                    if day_schedule.day_type == 'work':
                        start_time = day_schedule.start_time.strftime('%H:%M') if day_schedule.start_time else "??:??"
                        end_time = day_schedule.end_time.strftime('%H:%M') if day_schedule.end_time else "??:??"
                        schedule_text += f"Работа ({start_time}-{end_time})"
                    elif day_schedule.day_type == 'day_off':
                        schedule_text += "Выходной"
                    elif day_schedule.day_type == 'vacation':
                        schedule_text += "Отпуск"
                else:
                    schedule_text += "Не назначено"

                schedule_text += "\n"
            schedule_text += "\n"

        # Добавляем легенду
        schedule_text += "\n📋 Легенда:\n"
        schedule_text += "🟢 - Рабочий день\n"
        schedule_text += "🔴 - Выходной\n"
        schedule_text += "🟣 - Отпуск\n"
        schedule_text += "⚪ - Не назначено\n"
        schedule_text += "🔸 - Сегодня\n"

        # Добавляем статистику по отметкам
        await add_attendance_stats(message, session, user.id, schedule_text, first_day, last_day)


async def add_attendance_stats(message: Message, session: AsyncSession, user_id: int, schedule_text: str,
                               first_day: date, last_day: date):
    """Добавить статистику посещаемости"""
    # Получаем отметки времени за период
    result = await session.execute(
        select(TimeRecord).where(
            TimeRecord.user_id == user_id,
            TimeRecord.date >= first_day,
            TimeRecord.date <= last_day
        )
    )
    time_records = result.scalars().all()

    # Получаем рабочие дни по графику
    schedule_result = await session.execute(
        select(WorkSchedule).where(
            WorkSchedule.user_id == user_id,
            WorkSchedule.date >= first_day,
            WorkSchedule.date <= last_day,
            WorkSchedule.day_type == 'work'
        )
    )
    work_days = schedule_result.scalars().all()

    # Статистика
    total_work_days = len(work_days)
    attended_days = len([r for r in time_records if r.start_time])
    late_days = 0
    early_leaves = 0

    # Проверяем опоздания и ранние уходы
    for record in time_records:
        if not record.start_time:
            continue

        # Находим соответствующий день в графике
        schedule_for_day = next((s for s in work_days if s.date == record.date), None)
        if schedule_for_day and schedule_for_day.start_time:
            scheduled_start = schedule_for_day.start_time
            actual_start = record.start_time

            # Проверка опоздания (более 5 минут)
            if actual_start > scheduled_start.replace(tzinfo=actual_start.tzinfo) + timedelta(minutes=5):
                late_days += 1

            # Проверка раннего ухода (если есть end_time)
            if record.end_time and schedule_for_day.end_time:
                scheduled_end = schedule_for_day.end_time
                actual_end = record.end_time
                if actual_end < scheduled_end.replace(tzinfo=actual_end.tzinfo) - timedelta(minutes=5):
                    early_leaves += 1

    stats_text = f"\n📊 Статистика за месяц:\n"
    stats_text += f"✅ Отработано дней: {attended_days}/{total_work_days}\n"
    stats_text += f"⏰ Опозданий: {late_days}\n"
    stats_text += f"🏠 Ранних уходов: {early_leaves}\n"

    if attended_days > 0 and total_work_days > 0:
        attendance_rate = (attended_days / total_work_days) * 100
        stats_text += f"📈 Процент посещаемости: {attendance_rate:.1f}%"

    await message.answer(schedule_text + stats_text)


# ==================== АДМИНИСТРАТИВНЫЕ ФУНКЦИИ ====================

@router.message(F.text == "📅 Графики")
async def admin_schedule_menu(message: Message, state: FSMContext):
    """Меню управления графиками для администратора"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == message.from_user.id)
        )

        if not user or not user.is_admin:
            await message.answer("❌ У вас нет доступа к административным функциям")
            return

        # Очищаем состояние при каждом входе в меню
        current_state = await state.get_state()
        if current_state:
            await state.clear()

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➕ Добавить смену", callback_data="add_schedule")],
                [InlineKeyboardButton(text="👥 График сотрудника", callback_data="view_employee_schedule")],
                [InlineKeyboardButton(text="📊 Проверить отметки", callback_data="check_attendance")],
                [InlineKeyboardButton(text="📋 Массовое добавление", callback_data="batch_schedule")]
            ]
        )

        await message.answer("📅 Управление рабочими графиками:", reply_markup=keyboard)


# ДОБАВЛЯЕМ ОБРАБОТЧИКИ ДЛЯ СОТРУДНИКОВ И ОТЧЕТОВ

@router.message(F.text == "👥 Сотрудники")
async def employees_menu(message: Message):
    """Меню управления сотрудниками"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == message.from_user.id)
        )

        if not user or not user.is_admin:
            await message.answer("❌ У вас нет доступа к административным функциям")
            return

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📊 Список сотрудников", callback_data="list_employees")],
                [InlineKeyboardButton(text="📈 Статистика сотрудников", callback_data="employees_stats")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_admin_menu")]
            ]
        )

        await message.answer("👥 Управление сотрудниками:", reply_markup=keyboard)


@router.callback_query(F.data == "list_employees")
async def list_employees(callback: CallbackQuery):
    """Показать список всех сотрудников"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

        # Получаем всех сотрудников (не админов)
        result = await session.execute(
            select(User).where(User.is_admin == False).order_by(User.first_name)
        )
        employees = result.scalars().all()

        if not employees:
            await callback.message.answer("📭 Нет зарегистрированных сотрудников")
            return

        employees_text = "👥 Список сотрудников:\n\n"

        for employee in employees:
            employees_text += f"👤 {employee.first_name} {employee.last_name or ''}\n"
            employees_text += f"   📧 @{employee.username or 'нет username'}\n"
            employees_text += f"   🆔 ID: {employee.telegram_id}\n"
            employees_text += f"   📅 Зарегистрирован: {employee.created_at.strftime('%d.%m.%Y')}\n"
            employees_text += "---\n"

        await callback.message.answer(employees_text)
        await callback.answer()


@router.callback_query(F.data == "employees_stats")
async def employees_stats(callback: CallbackQuery):
    """Показать статистику по сотрудникам"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

        # Статистика по сотрудникам
        today = datetime.now().date()
        week_ago = today - timedelta(days=7)

        # Общее количество сотрудников
        total_employees = await session.scalar(
            select(func.count(User.id)).where(User.is_admin == False)
        )

        # Активные сотрудники (отмечались за последнюю неделю)
        active_employees = await session.scalar(
            select(func.count(func.distinct(TimeRecord.user_id))).where(
                TimeRecord.date >= week_ago
            )
        )

        # Статистика по задачам
        total_tasks = await session.scalar(select(func.count(Task.id)))
        completed_tasks = await session.scalar(
            select(func.count(Task.id)).where(Task.status == 'completed')
        )

        stats_text = "📈 Статистика сотрудников:\n\n"
        stats_text += f"👥 Всего сотрудников: {total_employees}\n"
        stats_text += f"🎯 Активных (неделя): {active_employees}\n"
        stats_text += f"📋 Всего задач: {total_tasks}\n"
        stats_text += f"✅ Выполнено задач: {completed_tasks}\n"

        if total_tasks > 0:
            completion_rate = (completed_tasks / total_tasks) * 100
            stats_text += f"📊 Процент выполнения: {completion_rate:.1f}%\n"

        await callback.message.answer(stats_text)
        await callback.answer()


@router.message(F.text == "📊 Отчеты")
async def reports_menu(message: Message):
    """Меню отчетов"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == message.from_user.id)
        )

        if not user or not user.is_admin:
            await message.answer("❌ У вас нет доступа к административным функциям")
            return

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="📅 Отчет за сегодня", callback_data="report_today")],
                [InlineKeyboardButton(text="📆 Отчет за неделю", callback_data="report_week")],
                [InlineKeyboardButton(text="📈 Отчет за месяц", callback_data="report_month")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_admin_menu")]
            ]
        )

        await message.answer("📊 Отчеты и аналитика:", reply_markup=keyboard)


@router.callback_query(F.data == "report_today")
async def report_today(callback: CallbackQuery):
    """Отчет за сегодня"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

        today = datetime.now().date()

        # Статистика за сегодня
        today_records = await session.scalar(
            select(func.count(TimeRecord.id)).where(TimeRecord.date == today)
        )

        working_today = await session.scalar(
            select(func.count(WorkSchedule.id)).where(
                WorkSchedule.date == today,
                WorkSchedule.day_type == 'work'
            )
        )

        report_text = f"📅 Отчет за {today.strftime('%d.%m.%Y')}:\n\n"
        report_text += f"⏰ Отметили время: {today_records or 0}\n"
        report_text += f"👥 По графику работают: {working_today or 0}\n"

        await callback.message.answer(report_text)
        await callback.answer()


@router.callback_query(F.data == "report_week")
async def report_week(callback: CallbackQuery):
    """Отчет за неделю"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

        today = datetime.now().date()
        week_ago = today - timedelta(days=7)

        # Статистика за неделю
        week_records = await session.scalar(
            select(func.count(TimeRecord.id)).where(TimeRecord.date >= week_ago)
        )

        unique_employees = await session.scalar(
            select(func.count(func.distinct(TimeRecord.user_id))).where(TimeRecord.date >= week_ago)
        )

        report_text = f"📆 Отчет за неделю ({week_ago.strftime('%d.%m.%Y')} - {today.strftime('%d.%m.%Y')}):\n\n"
        report_text += f"⏰ Всего отметок: {week_records or 0}\n"
        report_text += f"👥 Уникальных сотрудников: {unique_employees or 0}\n"
        report_text += f"📅 Среднее в день: {round((week_records or 0) / 7, 1)}\n"

        await callback.message.answer(report_text)
        await callback.answer()


@router.callback_query(F.data == "report_month")
async def report_month(callback: CallbackQuery):
    """Отчет за месяц"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

        today = datetime.now().date()
        month_ago = today - timedelta(days=30)

        # Статистика за месяц
        month_records = await session.scalar(
            select(func.count(TimeRecord.id)).where(TimeRecord.date >= month_ago)
        )

        unique_employees = await session.scalar(
            select(func.count(func.distinct(TimeRecord.user_id))).where(TimeRecord.date >= month_ago)
        )

        report_text = f"📈 Отчет за месяц ({month_ago.strftime('%d.%m.%Y')} - {today.strftime('%d.%m.%Y')}):\n\n"
        report_text += f"⏰ Всего отметок: {month_records or 0}\n"
        report_text += f"👥 Уникальных сотрудников: {unique_employees or 0}\n"
        report_text += f"📅 Среднее в день: {round((month_records or 0) / 30, 1)}\n"

        await callback.message.answer(report_text)
        await callback.answer()


@router.callback_query(F.data == "back_to_admin_menu")
async def back_to_admin_menu(callback: CallbackQuery):
    """Возврат в главное меню администратора"""
    await callback.message.answer("👋 Добро пожаловать в панель администратора!",
                                  reply_markup=get_admin_keyboard())
    await callback.answer()

# ==================== ДОБАВЛЕНИЕ ОДНОЙ СМЕНЫ ====================

@router.callback_query(F.data == "add_schedule")
async def start_add_schedule(callback: CallbackQuery, state: FSMContext):
    """Начало процесса добавления смены"""
    from database.database import db

    async for session in db.get_session():
        # Получаем список сотрудников
        result = await session.execute(
            select(User).where(User.is_admin == False).order_by(User.first_name)
        )
        employees = result.scalars().all()

        if not employees:
            await callback.message.answer("❌ Нет доступных сотрудников")
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[])
        for employee in employees:
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(
                    text=f"{employee.first_name} {employee.last_name or ''}",
                    callback_data=f"select_employee_{employee.id}"
                )
            ])

        await state.set_state(ScheduleStates.waiting_for_employee)
        await callback.message.answer("👥 Выберите сотрудника:", reply_markup=keyboard)
        await callback.answer()


@router.callback_query(F.data.startswith("select_employee_"))
async def select_employee_for_schedule(callback: CallbackQuery, state: FSMContext):
    """Выбор сотрудника для добавления в график"""
    employee_id = int(callback.data.split("_")[2])
    await state.update_data(employee_id=employee_id)
    await state.set_state(ScheduleStates.waiting_for_date)

    await callback.message.answer(
        "📅 Введите дату смены в формате ДД.ММ.ГГГГ:\n"
        "Например: 15.12.2024"
    )
    await callback.answer()


@router.message(ScheduleStates.waiting_for_date)
async def process_schedule_date(message: Message, state: FSMContext):
    """Обработка даты смены"""
    try:
        schedule_date = datetime.strptime(message.text, '%d.%m.%Y').date()

        if schedule_date < datetime.now().date():
            await message.answer("⚠️ Нельзя добавлять смены в прошедшие даты!")
            return

        await state.update_data(schedule_date=schedule_date)

        # Проверяем, это массовое добавление или индивидуальное
        data = await state.get_data()
        if 'batch_type' in data:
            # Это массовое добавление - переходим к сохранению
            await process_batch_schedule(message, state)
        else:
            # Это индивидуальное добавление - показываем выбор типа дня
            await state.set_state(ScheduleStates.waiting_for_day_type)
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🟢 Рабочий день", callback_data="day_type_work")],
                    [InlineKeyboardButton(text="🔴 Выходной", callback_data="day_type_day_off")],
                    [InlineKeyboardButton(text="🟣 Отпуск", callback_data="day_type_vacation")]
                ]
            )
            await message.answer("Выберите тип дня:", reply_markup=keyboard)

    except ValueError:
        await message.answer("❌ Неверный формат даты! Используйте ДД.ММ.ГГГГ")


@router.callback_query(F.data.startswith("day_type_"))
async def process_day_type(callback: CallbackQuery, state: FSMContext):
    """Обработка типа дня"""
    # Прямое сравнение callback data
    if callback.data == "day_type_work":
        day_type = "work"
    elif callback.data == "day_type_day_off":
        day_type = "day_off"
    elif callback.data == "day_type_vacation":
        day_type = "vacation"
    else:
        await callback.answer("❌ Неизвестный тип дня")
        return

    await state.update_data(day_type=day_type)
    print(f"🔍 DAY_TYPE: {day_type}")

    data = await state.get_data()

    if day_type == 'work':
        await state.set_state(ScheduleStates.waiting_for_start_time)
        await callback.message.answer("⏰ Введите время начала смены (формат ЧЧ:ММ):")
    else:
        # Для выходных и отпуска время не нужно
        await save_schedule(callback, state, data)

    await callback.answer()


@router.message(ScheduleStates.waiting_for_start_time)
async def process_start_time(message: Message, state: FSMContext):
    """Обработка времени начала смены"""
    try:
        start_time = datetime.strptime(message.text, '%H:%M').time()
        await state.update_data(start_time=start_time)
        await state.set_state(ScheduleStates.waiting_for_end_time)
        await message.answer("⏰ Введите время окончания смены (формат ЧЧ:ММ):")
    except ValueError:
        await message.answer("❌ Неверный формат времени! Используйте ЧЧ:ММ")


@router.message(ScheduleStates.waiting_for_end_time)
async def process_end_time(message: Message, state: FSMContext):
    """Обработка времени окончания смены и сохранение графика"""
    try:
        end_time = datetime.strptime(message.text, '%H:%M').time()
        await state.update_data(end_time=end_time)

        data = await state.get_data()
        await save_schedule_message(message, state, data)

    except ValueError:
        await message.answer("❌ Неверный формат времени! Используйте ЧЧ:ММ")


async def save_schedule(callback: CallbackQuery, state: FSMContext, data: dict):
    """Сохранение графика (для callback)"""
    from database.database import db
    async for session in db.get_session():
        await save_schedule_data(session, data)
        await callback.message.answer("✅ График успешно сохранен!")
        await state.clear()


async def save_schedule_message(message: Message, state: FSMContext, data: dict):
    """Сохранение графика (для message)"""
    from database.database import db
    async for session in db.get_session():
        await save_schedule_data(session, data)
        await message.answer("✅ График успешно сохранен!")
        await state.clear()


async def save_schedule_data(session: AsyncSession, data: dict):
    """Сохранение данных графика в БД"""
    # Проверяем, есть ли employee_id (индивидуальное добавление)
    if 'employee_id' not in data:
        raise KeyError("employee_id отсутствует в данных")

    # Проверяем, нет ли уже графика на эту дату
    result = await session.execute(
        select(WorkSchedule).where(
            WorkSchedule.user_id == data['employee_id'],
            WorkSchedule.date == data['schedule_date']
        )
    )
    existing_schedule = result.scalar_one_or_none()

    if existing_schedule:
        # Обновляем существующий график
        existing_schedule.day_type = data['day_type']
        if data['day_type'] == 'work':
            existing_schedule.start_time = datetime.combine(data['schedule_date'], data['start_time'])
            existing_schedule.end_time = datetime.combine(data['schedule_date'], data['end_time'])
        else:
            existing_schedule.start_time = None
            existing_schedule.end_time = None
    else:
        # Создаем новый график
        schedule = WorkSchedule(
            user_id=data['employee_id'],
            date=data['schedule_date'],
            day_type=data['day_type']
        )

        if data['day_type'] == 'work':
            schedule.start_time = datetime.combine(data['schedule_date'], data['start_time'])
            schedule.end_time = datetime.combine(data['schedule_date'], data['end_time'])

        session.add(schedule)

    await session.commit()


# ==================== МАССОВОЕ ДОБАВЛЕНИЕ ====================

@router.callback_query(F.data == "batch_schedule")
async def batch_schedule_menu(callback: CallbackQuery, state: FSMContext):
    """Меню массового добавления графиков"""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📅 Добавить выходные", callback_data="batch_day_off")],
            [InlineKeyboardButton(text="🏖️ Добавить отпуск", callback_data="batch_vacation")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_schedule_menu")]
        ]
    )

    await callback.message.answer(
        "📋 Массовое добавление графиков:\n\n"
        "Выберите тип массового действия:",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data == "batch_day_off")
async def batch_add_day_off(callback: CallbackQuery, state: FSMContext):
    """Массовое добавление выходных"""
    await state.set_state(ScheduleStates.waiting_for_batch_date)
    await state.update_data(batch_type='day_off')

    await callback.message.answer(
        "📅 Массовое добавление выходных\n\n"
        "Введите дату в формате ДД.ММ.ГГГГ:\n"
        "Например: 15.12.2024"
    )
    await callback.answer()


@router.callback_query(F.data == "batch_vacation")
async def batch_add_vacation(callback: CallbackQuery, state: FSMContext):
    """Массовое добавление отпуска"""
    await state.set_state(ScheduleStates.waiting_for_batch_date)
    await state.update_data(batch_type='vacation')

    await callback.message.answer(
        "🏖️ Массовое добавление отпуска\n\n"
        "Введите дату в формате ДД.ММ.ГГГГ:\n"
        "Например: 15.12.2024"
    )
    await callback.answer()


@router.message(ScheduleStates.waiting_for_batch_date)
async def process_batch_date(message: Message, state: FSMContext):
    """Обработка даты для массового добавления"""
    try:
        schedule_date = datetime.strptime(message.text, '%d.%m.%Y').date()

        if schedule_date < datetime.now().date():
            await message.answer("⚠️ Нельзя добавлять смены в прошедшие даты!")
            return

        await state.update_data(schedule_date=schedule_date)
        await process_batch_schedule(message, state)

    except ValueError:
        await message.answer("❌ Неверный формат даты! Используйте ДД.ММ.ГГГГ")


async def process_batch_schedule(message: Message, state: FSMContext):
    """Обработка массового добавления графика"""
    from database.database import db

    data = await state.get_data()
    schedule_date = data['schedule_date']
    batch_type = data['batch_type']

    async for session in db.get_session():
        # Получаем всех сотрудников (не админов)
        result = await session.execute(
            select(User).where(User.is_admin == False)
        )
        employees = result.scalars().all()

        if not employees:
            await message.answer("❌ Нет доступных сотрудников")
            await state.clear()
            return

        added_count = 0
        updated_count = 0

        for employee in employees:
            # Проверяем, есть ли уже график на эту дату
            existing_schedule = await session.scalar(
                select(WorkSchedule).where(
                    WorkSchedule.user_id == employee.id,
                    WorkSchedule.date == schedule_date
                )
            )

            if existing_schedule:
                # Обновляем существующий
                existing_schedule.day_type = batch_type
                existing_schedule.start_time = None
                existing_schedule.end_time = None
                updated_count += 1
            else:
                # Создаем новый
                new_schedule = WorkSchedule(
                    user_id=employee.id,
                    date=schedule_date,
                    day_type=batch_type
                )
                session.add(new_schedule)
                added_count += 1

        await session.commit()

        type_name = "выходных" if batch_type == 'day_off' else "отпусков"
        await message.answer(
            f"✅ Массовое добавление {type_name} завершено!\n\n"
            f"📅 Дата: {schedule_date.strftime('%d.%m.%Y')}\n"
            f"👥 Добавлено: {added_count} записей\n"
            f"✏️ Обновлено: {updated_count} записей\n"
            f"📊 Всего обработано: {len(employees)} сотрудников"
        )

        await state.clear()


# ==================== ПРОСМОТР ГРАФИКА СОТРУДНИКА ====================

@router.callback_query(F.data == "view_employee_schedule")
async def view_employee_schedule_menu(callback: CallbackQuery):
    """Меню выбора сотрудника для просмотра графика"""
    from database.database import db

    async for session in db.get_session():
        # Получаем список всех сотрудников
        result = await session.execute(
            select(User).where(User.is_admin == False).order_by(User.first_name)
        )
        employees = result.scalars().all()

        if not employees:
            await callback.message.answer("❌ Нет доступных сотрудников")
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[])
        for employee in employees:
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(
                    text=f"{employee.first_name} {employee.last_name or ''}",
                    callback_data=f"view_schedule_{employee.id}"
                )
            ])

        # Добавляем кнопку назад
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_schedule_menu")
        ])

        await callback.message.answer("👥 Выберите сотрудника для просмотра графика:", reply_markup=keyboard)
        await callback.answer()


@router.callback_query(F.data.startswith("view_schedule_"))
async def view_employee_schedule(callback: CallbackQuery):
    """Показывает график выбранного сотрудника"""
    employee_id = int(callback.data.split("_")[2])

    from database.database import db
    async for session in db.get_session():
        # Получаем информацию о сотруднике
        employee = await session.scalar(
            select(User).where(User.id == employee_id)
        )

        if not employee:
            await callback.message.answer("❌ Сотрудник не найден")
            return

        # Получаем текущий месяц
        today = datetime.now().date()
        first_day = today.replace(day=1)
        last_day = (first_day + timedelta(days=32)).replace(day=1) - timedelta(days=1)

        # Получаем график на месяц
        result = await session.execute(
            select(WorkSchedule).where(
                WorkSchedule.user_id == employee_id,
                WorkSchedule.date >= first_day,
                WorkSchedule.date <= last_day
            ).order_by(WorkSchedule.date)
        )
        schedules = result.scalars().all()

        # Создаем календарь
        cal = calendar.monthcalendar(today.year, today.month)
        month_name = calendar.month_name[today.month]

        schedule_text = f"📅 График сотрудника {employee.first_name} {employee.last_name or ''} на {month_name} {today.year}:\n\n"

        # Словарь для хранения графика по дням
        schedule_dict = {schedule.date: schedule for schedule in schedules}

        for week in cal:
            for day in week:
                if day == 0:
                    schedule_text += "    "
                    continue

                current_date = date(today.year, today.month, day)
                day_schedule = schedule_dict.get(current_date)

                if day == today.day:
                    schedule_text += "🔸"
                else:
                    schedule_text += "• "

                schedule_text += f"{day:2d} "

                if day_schedule:
                    if day_schedule.day_type == 'work':
                        start_time = day_schedule.start_time.strftime('%H:%M') if day_schedule.start_time else "??:??"
                        end_time = day_schedule.end_time.strftime('%H:%M') if day_schedule.end_time else "??:??"
                        schedule_text += f"🟢 Раб. ({start_time}-{end_time})"
                    elif day_schedule.day_type == 'day_off':
                        schedule_text += "🔴 Выходной"
                    elif day_schedule.day_type == 'vacation':
                        schedule_text += "🟣 Отпуск"
                else:
                    schedule_text += "⚪ Не назначено"

                schedule_text += "\n"
            schedule_text += "\n"

        # Добавляем статистику по отметкам
        await add_employee_attendance_stats(callback, session, employee, schedule_text, first_day, last_day)


async def add_employee_attendance_stats(callback: CallbackQuery, session: AsyncSession, employee: User,
                                        schedule_text: str, first_day: date, last_day: date):
    """Добавляет статистику посещаемости для сотрудника"""
    # Получаем отметки времени за период
    result = await session.execute(
        select(TimeRecord).where(
            TimeRecord.user_id == employee.id,
            TimeRecord.date >= first_day,
            TimeRecord.date <= last_day
        )
    )
    time_records = result.scalars().all()

    # Получаем рабочие дни по графику
    schedule_result = await session.execute(
        select(WorkSchedule).where(
            WorkSchedule.user_id == employee.id,
            WorkSchedule.date >= first_day,
            WorkSchedule.date <= last_day,
            WorkSchedule.day_type == 'work'
        )
    )
    work_days = schedule_result.scalars().all()

    # Статистика
    total_work_days = len(work_days)
    attended_days = len([r for r in time_records if r.start_time])
    late_days = 0
    early_leaves = 0

    # Проверяем опоздания и ранние уходы
    for record in time_records:
        if not record.start_time:
            continue

        # Находим соответствующий день в графике
        schedule_for_day = next((s for s in work_days if s.date == record.date), None)
        if schedule_for_day and schedule_for_day.start_time:
            scheduled_start = schedule_for_day.start_time
            actual_start = record.start_time

            # Проверка опоздания (более 5 минут)
            if actual_start > scheduled_start.replace(tzinfo=actual_start.tzinfo) + timedelta(minutes=5):
                late_days += 1

            # Проверка раннего ухода (если есть end_time)
            if record.end_time and schedule_for_day.end_time:
                scheduled_end = schedule_for_day.end_time
                actual_end = record.end_time
                if actual_end < scheduled_end.replace(tzinfo=actual_end.tzinfo) - timedelta(minutes=5):
                    early_leaves += 1

    stats_text = f"\n📊 Статистика за месяц:\n"
    stats_text += f"✅ Отработано дней: {attended_days}/{total_work_days}\n"
    stats_text += f"⏰ Опозданий: {late_days}\n"
    stats_text += f"🏠 Ранних уходов: {early_leaves}\n"

    if attended_days > 0 and total_work_days > 0:
        attendance_rate = (attended_days / total_work_days) * 100
        stats_text += f"📈 Процент посещаемости: {attendance_rate:.1f}%"

    # Кнопка назад
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад к выбору сотрудника", callback_data="view_employee_schedule")]
        ]
    )

    await callback.message.answer(schedule_text + stats_text, reply_markup=keyboard)
    await callback.answer()


# ==================== ПРОВЕРКА ОТМЕТОК ====================

@router.callback_query(F.data == "check_attendance")
async def check_attendance_compliance(callback: CallbackQuery):
    """Проверка соответствия отметок графику"""
    from database.database import db

    async for session in db.get_session():
        today = datetime.now().date()

        # Получаем все рабочие смены на сегодня с JOIN пользователей
        result = await session.execute(
            select(WorkSchedule, User)
            .join(User, WorkSchedule.user_id == User.id)
            .where(
                WorkSchedule.date == today,
                WorkSchedule.day_type == 'work'
            )
        )
        today_schedules_with_users = result.all()

        if not today_schedules_with_users:
            await callback.message.answer("📊 На сегодня нет рабочих смен в графике")
            return

        report_text = "📊 Проверка отметок на сегодня:\n\n"

        for schedule, user in today_schedules_with_users:
            # Получаем отметки сотрудника
            time_result = await session.execute(
                select(TimeRecord).where(
                    TimeRecord.user_id == schedule.user_id,
                    TimeRecord.date == today
                )
            )
            time_record = time_result.scalar_one_or_none()

            # Используем user из JOIN запроса, а не ленивую загрузку
            employee_name = f"{user.first_name} {user.last_name or ''}"
            report_text += f"👤 {employee_name}\n"

            if not time_record or not time_record.start_time:
                report_text += "❌ Отметка о начале дня отсутствует\n"
            else:
                scheduled_start = schedule.start_time
                actual_start = time_record.start_time

                # Проверка опоздания
                if actual_start > scheduled_start.replace(tzinfo=actual_start.tzinfo) + timedelta(minutes=5):
                    delay_minutes = (actual_start - scheduled_start.replace(tzinfo=actual_start.tzinfo)).seconds // 60
                    report_text += f"⏰ ОПОЗДАНИЕ: {delay_minutes} мин.\n"
                else:
                    report_text += "✅ Пришел вовремя\n"

                # Проверка раннего ухода
                if time_record.end_time and schedule.end_time:
                    scheduled_end = schedule.end_time
                    actual_end = time_record.end_time

                    if actual_end < scheduled_end.replace(tzinfo=actual_end.tzinfo) - timedelta(minutes=5):
                        early_minutes = (scheduled_end.replace(tzinfo=actual_end.tzinfo) - actual_end).seconds // 60
                        report_text += f"🏠 РАННИЙ УХОД: {early_minutes} мин.\n"
                    else:
                        report_text += "✅ Ушел вовремя\n"
                else:
                    report_text += "📝 Рабочий день не завершен\n"

            report_text += "---\n"

        await callback.message.answer(report_text)
        await callback.answer()

# ==================== НАВИГАЦИЯ ====================

@router.callback_query(F.data == "back_to_schedule_menu")
async def back_to_schedule_menu(callback: CallbackQuery, state: FSMContext):
    """Возврат в главное меню графиков"""
    await state.clear()

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Добавить смену", callback_data="add_schedule")],
            [InlineKeyboardButton(text="👥 График сотрудника", callback_data="view_employee_schedule")],
            [InlineKeyboardButton(text="📊 Проверить отметки", callback_data="check_attendance")],
            [InlineKeyboardButton(text="📋 Массовое добавление", callback_data="batch_schedule")]
        ]
    )

    await callback.message.answer("📅 Управление рабочими графиками:", reply_markup=keyboard)
    await callback.answer()