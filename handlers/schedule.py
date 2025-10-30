from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from datetime import datetime, timedelta, date
from database.models import WorkSchedule, User, TimeRecord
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
    waiting_for_non_work_confirmation = State()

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

        # ОТЛАДОЧНАЯ ИНФОРМАЦИЯ - что нашли в базе
        debug_text = f"🔍 Отладка: найдено {len(schedules)} записей в графике\n"
        for schedule in schedules:
            debug_text += f"📅 {schedule.date}: {schedule.day_type}"
            if schedule.start_time:
                debug_text += f" ({schedule.start_time.strftime('%H:%M')}-{schedule.end_time.strftime('%H:%M')})"
            debug_text += "\n"

        #print(debug_text)  # В консоль для отладки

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

                # ОТЛАДКА для конкретного дня
                debug_info = f"День {day}: "
                if day_schedule:
                    debug_info += f"найден в графике, тип={day_schedule.day_type}"
                    # Принудительно проверяем условие для выходного
                    if day_schedule.day_type == 'day_off':
                        debug_info += " - ЭТО ВЫХОДНОЙ! Должен быть 🔴"
                else:
                    debug_info += "не найден в графике"
                #print(debug_info)  # Смотрим в консоль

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


# ==================== ПРОСМОТР ГРАФИКА СОТРУДНИКА ====================

@router.callback_query(F.data == "view_employee_schedule")
async def view_employee_schedule_menu(callback: CallbackQuery):
    """Меню выбора сотрудника для просмотра графика"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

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

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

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

        # Получаем все рабочие смены на сегодня
        result = await session.execute(
            select(WorkSchedule)
            .where(
                WorkSchedule.date == today,
                WorkSchedule.day_type == 'work'
            )
            .join(User)
        )
        today_schedules = result.scalars().all()

        if not today_schedules:
            await callback.message.answer("📊 На сегодня нет рабочих смен в графике")
            return

        report_text = "📊 Проверка отметок на сегодня:\n\n"

        for schedule in today_schedules:
            # Получаем отметки сотрудника
            time_result = await session.execute(
                select(TimeRecord).where(
                    TimeRecord.user_id == schedule.user_id,
                    TimeRecord.date == today
                )
            )
            time_record = time_result.scalar_one_or_none()

            employee_name = f"{schedule.user.first_name} {schedule.user.last_name or ''}"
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