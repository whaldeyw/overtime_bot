from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from database.models import Task, User
from keyboards.keyboards import get_admin_keyboard, get_main_keyboard
from config import config
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from datetime import datetime, time, timedelta
from sqlalchemy import func


router = Router()

# Создаем engine и sessionmaker один раз при запуске
engine = create_async_engine(config.DATABASE_URL, echo=True)
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


class CreateTaskStates(StatesGroup):
    waiting_for_employee = State()
    waiting_for_title = State()
    waiting_for_description = State()
    waiting_for_due_date = State()

    waiting_for_recurrence_choice = State()
    waiting_for_recurrence_pattern = State()
    waiting_for_custom_days = State()
    waiting_for_reminder_time = State()


@router.message(F.text == "📋 Задачи")
async def admin_tasks_menu(message: Message):
    """Меню управления задачами для администратора"""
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
                [InlineKeyboardButton(text="➕ Создать задачу", callback_data="create_task")],
                [InlineKeyboardButton(text="📋 Все задачи", callback_data="list_all_tasks")],
                [InlineKeyboardButton(text="👥 Задачи сотрудника", callback_data="view_employee_tasks")],
                [InlineKeyboardButton(text="🔔 Управление напоминаниями", callback_data="manage_reminders")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_admin_menu")]
            ]
        )

        await message.answer("📋 Управление задачами:", reply_markup=keyboard)




@router.callback_query(F.data == "list_all_tasks")
async def list_all_tasks(callback: CallbackQuery):
    """Показать все задачи всех сотрудников с указанием исполнителей"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

        # Используем join для получения данных пользователя в одном запросе
        result = await session.execute(
            select(Task, User)
            .join(User, Task.user_id == User.id)
            .order_by(Task.created_at.desc())
        )
        tasks_with_users = result.all()

        if not tasks_with_users:
            await callback.message.answer("📭 Нет созданных задач")
            return

        tasks_text = "📋 Все задачи сотрудников:\n\n"

        for task, user_obj in tasks_with_users:
            status_emoji = "⏳" if task.status == 'pending' else "🔄" if task.status == 'in_progress' else "✅"
            status_text = "Ожидает" if task.status == 'pending' else "В работе" if task.status == 'in_progress' else "Выполнена"

            tasks_text += f"{status_emoji} <b>{task.title}</b>\n"
            tasks_text += f"👤 <b>Исполнитель:</b> {user_obj.first_name} {user_obj.last_name or ''}\n"
            tasks_text += f"📊 <b>Статус:</b> {status_text}\n"

            if task.description:
                tasks_text += f"📝 <b>Описание:</b> {task.description}\n"
            if task.due_date:
                tasks_text += f"📅 <b>Срок:</b> {task.due_date.strftime('%d.%m.%Y %H:%M')}\n"

            # Добавляем информацию о создателе задачи
            if task.created_by:
                creator = await session.scalar(
                    select(User).where(User.telegram_id == task.created_by)  # Ищем по telegram_id
                )
                if creator:
                    tasks_text += f"🛠️ <b>Поставил:</b> {creator.first_name} {creator.last_name or ''}\n"

            tasks_text += f"🆔 <b>ID задачи:</b> {task.id}\n"
            tasks_text += f"---\n"

        # Если текст слишком длинный, разбиваем на несколько сообщений
        if len(tasks_text) > 4000:
            parts = [tasks_text[i:i + 4000] for i in range(0, len(tasks_text), 4000)]
            for part in parts:
                await callback.message.answer(part, parse_mode='HTML')
        else:
            await callback.message.answer(tasks_text, parse_mode='HTML')

        await callback.answer()

@router.callback_query(F.data == "create_task")
async def create_task_start(callback: CallbackQuery, state: FSMContext):
    """Начало создания задачи"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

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
                    callback_data=f"select_employee_task_{employee.id}"
                )
            ])

        await state.set_state(CreateTaskStates.waiting_for_employee)
        await callback.message.answer("👥 Выберите сотрудника для задачи:", reply_markup=keyboard)
        await callback.answer()


@router.callback_query(F.data.startswith("select_employee_task_"))
async def select_employee_for_task(callback: CallbackQuery, state: FSMContext):
    """Выбор сотрудника для задачи"""
    employee_id = int(callback.data.split("_")[3])
    await state.update_data(employee_id=employee_id)
    await state.set_state(CreateTaskStates.waiting_for_title)

    await callback.message.answer(
        "📝 Введите название задачи:"
    )
    await callback.answer()


@router.message(CreateTaskStates.waiting_for_title)
async def process_task_title(message: Message, state: FSMContext):
    """Обработка названия задачи"""
    await state.update_data(title=message.text)
    await state.set_state(CreateTaskStates.waiting_for_description)

    await message.answer(
        "📄 Введите описание задачи (или отправьте '-' если описание не нужно):"
    )


@router.message(CreateTaskStates.waiting_for_description)
async def process_task_description(message: Message, state: FSMContext):
    """Обработка описания задачи"""
    description = message.text if message.text != '-' else None
    await state.update_data(description=description)
    await state.set_state(CreateTaskStates.waiting_for_due_date)

    await message.answer(
        "📅 Введите срок выполнения задачи в формате ДД.ММ.ГГГГ ЧЧ:ММ\n"
        "Например: 25.12.2024 18:00\n"
        "Или отправьте '-' если срок не установлен:"
    )


@router.message(CreateTaskStates.waiting_for_due_date)
async def process_task_due_date(message: Message, state: FSMContext):
    """Обработка срока выполнения задачи"""
    data = await state.get_data()

    due_date = None
    if message.text != '-':
        try:
            due_date = datetime.strptime(message.text, '%d.%m.%Y %H:%M')
        except ValueError:
            await message.answer("❌ Неверный формат даты! Используйте ДД.ММ.ГГГГ ЧЧ:ММ")
            return
    else:
        # Если срок не установлен, не предлагаем автонапоминания
        await save_task_with_data(message, state, data, due_date)
        return

    await state.update_data(due_date=due_date)

    # Предлагаем настроить автонапоминания
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Да, с напоминаниями", callback_data="recurrence_yes")],
            [InlineKeyboardButton(text="❌ Нет, разовая задача", callback_data="recurrence_no")]
        ]
    )

    await state.set_state(CreateTaskStates.waiting_for_recurrence_choice)
    await message.answer(
        "🔄 Сделать задачу повторяющейся с автонапоминаниями?",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "recurrence_no", CreateTaskStates.waiting_for_recurrence_choice)
async def process_no_recurrence(callback: CallbackQuery, state: FSMContext):
    """Обработка отказа от повторяемости"""
    data = await state.get_data()
    await save_task_with_data(callback.message, state, data, data['due_date'])
    await callback.answer()


@router.callback_query(F.data == "recurrence_yes", CreateTaskStates.waiting_for_recurrence_choice)
async def process_yes_recurrence(callback: CallbackQuery, state: FSMContext):
    """Обработка согласия на повторяемость"""
    await state.update_data(is_recurring=True)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📅 Ежедневно", callback_data="recurrence_daily")],
            [InlineKeyboardButton(text="📆 Еженедельно", callback_data="recurrence_weekly")],
            [InlineKeyboardButton(text="🗓️ Ежемесячно", callback_data="recurrence_monthly")],
            [InlineKeyboardButton(text="⚙️ Выборочные дни", callback_data="recurrence_custom")]
        ]
    )

    await state.set_state(CreateTaskStates.waiting_for_recurrence_pattern)
    await callback.message.answer(
        "🔄 Выберите периодичность напоминаний:",
        reply_markup=keyboard
    )
    await callback.answer()


@router.callback_query(F.data.startswith("recurrence_"), CreateTaskStates.waiting_for_recurrence_pattern)
async def process_recurrence_pattern(callback: CallbackQuery, state: FSMContext):
    """Обработка паттерна повторяемости"""
    pattern = callback.data.replace("recurrence_", "")
    await state.update_data(recurrence_pattern=pattern)

    if pattern == 'custom':
        await state.set_state(CreateTaskStates.waiting_for_custom_days)
        await callback.message.answer(
            "📋 Введите дни недели для напоминаний (через запятую):\n"
            "1 - Понедельник, 2 - Вторник, 3 - Среда, 4 - Четверг,\n"
            "5 - Пятница, 6 - Суббота, 7 - Воскресенье\n"
            "Например: 1,3,5 (пн, ср, пт)"
        )
    else:
        await state.set_state(CreateTaskStates.waiting_for_reminder_time)
        await callback.message.answer(
            "⏰ Введите время напоминания (ЧЧ:ММ):\n"
            "Например: 09:00"
        )
    await callback.answer()


@router.message(CreateTaskStates.waiting_for_custom_days)
async def process_custom_days(message: Message, state: FSMContext):
    """Обработка выборочных дней"""
    try:
        days = [int(d.strip()) for d in message.text.split(',')]
        if all(1 <= day <= 7 for day in days):
            await state.update_data(recurrence_days=message.text)
            await state.set_state(CreateTaskStates.waiting_for_reminder_time)
            await message.answer(
                "⏰ Введите время напоминания (ЧЧ:ММ):\n"
                "Например: 09:00"
            )
        else:
            await message.answer("❌ Дни должны быть от 1 до 7. Попробуйте снова:")
    except ValueError:
        await message.answer("❌ Неверный формат. Используйте числа через запятую:")


@router.message(CreateTaskStates.waiting_for_reminder_time)
async def process_reminder_time(message: Message, state: FSMContext):
    """Обработка времени напоминания"""
    try:
        reminder_time = datetime.strptime(message.text, '%H:%M').time()
        data = await state.get_data()
        await save_task_with_data(message, state, data, data['due_date'], reminder_time)
    except ValueError:
        await message.answer("❌ Неверный формат времени! Используйте ЧЧ:ММ")


async def save_task_with_data(message: Message, state: FSMContext, data: dict, due_date: datetime = None,
                              reminder_time: time = None):
    """Сохранение задачи с данными"""
    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Преобразуем reminder_time в datetime если нужно
        reminder_datetime = None
        if reminder_time and due_date:
            reminder_datetime = datetime.combine(due_date.date(), reminder_time)

        # Получаем информацию о сотруднике для уведомления
        employee = await session.scalar(
            select(User).where(User.id == data['employee_id'])
        )

        if not employee:
            await message.answer("❌ Сотрудник не найден")
            return

        # Создаем задачу
        task = Task(
            user_id=data['employee_id'],
            title=data['title'],
            description=data.get('description'),
            due_date=due_date,
            status='pending',
            created_by=message.from_user.id,
            is_recurring=data.get('is_recurring', False),
            recurrence_pattern=data.get('recurrence_pattern'),
            recurrence_days=data.get('recurrence_days'),
            reminder_time=reminder_datetime
        )

        # Для повторяющихся задач вычисляем следующее напоминание
        if task.is_recurring and reminder_time:
            # Для первого напоминания используем сегодняшнюю дату с указанным временем
            first_reminder = datetime.combine(datetime.now().date(), reminder_time)

            # Если время уже прошло сегодня, вычисляем следующее подходящее
            if first_reminder <= datetime.now():
                task.next_reminder = calculate_next_reminder(
                    due_date,
                    reminder_time,
                    task.recurrence_pattern,
                    task.recurrence_days
                )
            else:
                # Иначе используем сегодняшнее время
                task.next_reminder = first_reminder

        session.add(task)
        await session.commit()

        # 🔔 ОТПРАВЛЯЕМ УВЕДОМЛЕНИЕ ПОЛЬЗОВАТЕЛЮ
        try:
            # Используем bot из текущего сообщения (самый простой и надежный способ)
            bot = message.bot

            notification_text = "🔔 <b>Вам назначена новая задача!</b>\n\n"
            notification_text += f"📝 <b>{task.title}</b>\n"
            if task.description:
                notification_text += f"📄 {task.description}\n"
            if task.due_date:
                notification_text += f"📅 Срок: {task.due_date.strftime('%d.%m.%Y %H:%M')}\n"

            if task.is_recurring:
                notification_text += f"🔄 Повторение: {get_recurrence_name(task.recurrence_pattern)}\n"
                if reminder_time:
                    notification_text += f"⏰ Напоминания: {reminder_time.strftime('%H:%M')}\n"
                if task.next_reminder:
                    notification_text += f"🔔 Следующее напоминание: {task.next_reminder.strftime('%d.%m.%Y %H:%M')}\n"

            notification_text += f"\n💡 Посмотреть задачу: нажмите '📋 Мои задачи'"

            await bot.send_message(
                chat_id=employee.telegram_id,
                text=notification_text,
                parse_mode='HTML'
            )

            print(f"✅ Уведомление отправлено сотруднику {employee.first_name}")

        except Exception as e:
            error_msg = f"❌ Не удалось отправить уведомление сотруднику {employee.first_name}: {e}"
            print(error_msg)
            # Можно также отправить сообщение администратору об ошибке
            await message.answer(f"⚠️ Задача создана, но уведомление не отправлено: {e}")

        # Формируем ответ администратору
        response_text = "✅ Задача успешно создана!\n\n"
        response_text += f"📝 <b>{task.title}</b>\n"
        if task.description:
            response_text += f"📄 {task.description}\n"
        if task.due_date:
            response_text += f"📅 Срок: {task.due_date.strftime('%d.%m.%Y %H:%M')}\n"

        if task.is_recurring:
            response_text += f"🔄 Повторение: {get_recurrence_name(task.recurrence_pattern)}\n"
            if reminder_time:
                response_text += f"⏰ Напоминание: {reminder_time.strftime('%H:%M')}\n"
            if task.next_reminder:
                response_text += f"🔔 Следующее напоминание: {task.next_reminder.strftime('%d.%m.%Y %H:%M')}\n"

        response_text += f"\n👤 Уведомление отправлено: {employee.first_name}"

        await message.answer(response_text, parse_mode='HTML')
        await state.clear()

@router.callback_query(F.data == "back_to_admin_menu")
async def back_to_admin_menu(callback: CallbackQuery, state: FSMContext):
    """Возврат в главное меню администратора"""
    await state.clear()
    await callback.message.answer("👋 Добро пожаловать в панель администратора!",
                                  reply_markup=get_admin_keyboard())
    await callback.answer()


@router.callback_query(F.data == "view_employee_tasks")
async def view_employee_tasks_menu(callback: CallbackQuery):
    """Меню выбора сотрудника для просмотра его задач"""

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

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
                    callback_data=f"view_tasks_{employee.id}"
                )
            ])

        # Добавляем кнопку назад
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_admin_menu")
        ])

        await callback.message.answer("👥 Выберите сотрудника для просмотра его задач:", reply_markup=keyboard)
        await callback.answer()


@router.callback_query(F.data.startswith("view_tasks_"))
async def view_employee_tasks(callback: CallbackQuery):
    """Показать задачи конкретного сотрудника"""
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

        # Получаем задачи сотрудника
        result = await session.execute(
            select(Task).where(Task.user_id == employee_id).order_by(Task.created_at.desc())
        )
        tasks = result.scalars().all()

        if not tasks:
            await callback.message.answer(f"📭 У сотрудника {employee.first_name} нет задач")
            return

        tasks_text = f"📋 Задачи сотрудника {employee.first_name} {employee.last_name or ''}:\n\n"

        for task in tasks:
            status_emoji = "⏳" if task.status == 'pending' else "🔄" if task.status == 'in_progress' else "✅"
            status_text = "Ожидает" if task.status == 'pending' else "В работе" if task.status == 'in_progress' else "Выполнена"

            tasks_text += f"{status_emoji} <b>{task.title}</b>\n"
            tasks_text += f"📊 <b>Статус:</b> {status_text}\n"

            if task.description:
                tasks_text += f"📝 <b>Описание:</b> {task.description}\n"
            if task.due_date:
                tasks_text += f"📅 <b>Срок:</b> {task.due_date.strftime('%d.%m.%Y %H:%M')}\n"

            tasks_text += f"---\n"

        await callback.message.answer(tasks_text, parse_mode='HTML')
        await callback.answer()


def get_recurrence_name(pattern: str) -> str:
    """Возвращает читаемое название паттерна повторения"""
    names = {
        'daily': 'Ежедневно',
        'weekly': 'Еженедельно',
        'monthly': 'Ежемесячно',
        'custom': 'Выборочные дни'
    }
    return names.get(pattern, 'Разово')


def calculate_next_reminder(due_date: datetime, reminder_time: time, pattern: str,
                            recurrence_days: str = None) -> datetime:
    """Вычисляет следующее напоминание для задачи"""
    now = datetime.now()

    # Создаем datetime из текущей даты и времени напоминания
    reminder_datetime = datetime.combine(datetime.now().date(), reminder_time)

    # Если время напоминания уже прошло сегодня, планируем на следующий день
    if reminder_datetime <= now:
        if pattern == 'daily':
            # Ежедневно - добавляем 1 день
            reminder_datetime += timedelta(days=1)
        elif pattern == 'weekly':
            # Еженедельно - добавляем 7 дней
            reminder_datetime += timedelta(days=7)
        elif pattern == 'monthly':
            # Ежемесячно - добавляем 1 месяц
            if reminder_datetime.month == 12:
                reminder_datetime = reminder_datetime.replace(year=reminder_datetime.year + 1, month=1)
            else:
                reminder_datetime = reminder_datetime.replace(month=reminder_datetime.month + 1)
        elif pattern == 'custom' and recurrence_days:
            # Для выборочных дней
            days = [int(d) for d in recurrence_days.split(',')]
            current_weekday = reminder_datetime.weekday() + 1  # 1-7 format

            # Находим следующий подходящий день
            next_days = [day for day in days if day > current_weekday]
            if next_days:
                next_day = min(next_days)
                days_to_add = next_day - current_weekday
            else:
                next_day = min(days)
                days_to_add = (7 - current_weekday) + next_day

            reminder_datetime += timedelta(days=days_to_add)

    return reminder_datetime

@router.callback_query(F.data == "manage_reminders")
async def manage_reminders_menu(callback: CallbackQuery):
    """Меню управления напоминаниями"""
    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к этой функции")
            return

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="👥 Все активные напоминания", callback_data="all_reminders")],
                [InlineKeyboardButton(text="🗑️ Удалить напоминание", callback_data="delete_reminder")],
                [InlineKeyboardButton(text="📊 Статистика напоминаний", callback_data="reminders_stats")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_tasks_menu")]
            ]
        )

        await callback.message.edit_text("🔔 Управление напоминаниями:", reply_markup=keyboard)
        await callback.answer()

@router.callback_query(F.data == "all_reminders")
async def show_all_reminders(callback: CallbackQuery):
    """Показать все активные напоминания"""
    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к этой функции")
            return

        # Получаем все активные напоминания
        result = await session.execute(
            select(Task, User).join(User).where(
                Task.is_recurring == True,
                Task.status != 'completed'
            ).order_by(Task.next_reminder)
        )
        all_reminders = result.all()

        if not all_reminders:
            await callback.message.answer("📭 Нет активных напоминаний в системе")
            return

        reminders_text = "🔔 Все активные напоминания:\n\n"

        for task, task_user in all_reminders:
            reminders_text += f"👤 {task_user.first_name}\n"
            reminders_text += f"📝 {task.title}\n"
            reminders_text += f"🔄 {get_recurrence_name(task.recurrence_pattern)}\n"
            if task.reminder_time:
                reminders_text += f"⏰ {task.reminder_time.strftime('%H:%M')}\n"
            if task.next_reminder:
                reminders_text += f"📅 Следующее: {task.next_reminder.strftime('%d.%m.%Y %H:%M')}\n"
            reminders_text += "---\n"

        await callback.message.answer(reminders_text)
        await callback.answer()


@router.callback_query(F.data == "reminders_stats")
async def show_reminders_stats(callback: CallbackQuery):
    """Статистика напоминаний"""
    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к этой функции")
            return

        # Статистика по напоминаниям
        total_reminders = await session.scalar(
            select(func.count(Task.id)).where(Task.is_recurring == True)
        )

        active_reminders = await session.scalar(
            select(func.count(Task.id)).where(
                Task.is_recurring == True,
                Task.status != 'completed'
            )
        )

        # Статистика по паттернам
        daily_count = await session.scalar(
            select(func.count(Task.id)).where(
                Task.is_recurring == True,
                Task.recurrence_pattern == 'daily'
            )
        )

        weekly_count = await session.scalar(
            select(func.count(Task.id)).where(
                Task.is_recurring == True,
                Task.recurrence_pattern == 'weekly'
            )
        )

        stats_text = "📊 Статистика напоминаний:\n\n"
        stats_text += f"📈 Всего напоминаний: {total_reminders}\n"
        stats_text += f"🎯 Активных: {active_reminders}\n"
        stats_text += f"📅 Ежедневных: {daily_count}\n"
        stats_text += f"📆 Еженедельных: {weekly_count}\n"

        await callback.message.answer(stats_text)
        await callback.answer()


@router.callback_query(F.data == "delete_reminder")
async def delete_reminder_menu(callback: CallbackQuery):
    """Меню выбора напоминания для удаления"""
    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к этой функции")
            return

        # Получаем все активные напоминания
        result = await session.execute(
            select(Task, User).join(User).where(
                Task.is_recurring == True,
                Task.status != 'completed'
            ).order_by(Task.next_reminder)
        )
        all_reminders = result.all()

        if not all_reminders:
            await callback.message.answer("📭 Нет активных напоминаний для удаления")
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[])

        for task, task_user in all_reminders:
            keyboard.inline_keyboard.append([
                InlineKeyboardButton(
                    text=f"🗑️ {task_user.first_name} - {task.title}",
                    callback_data=f"delete_reminder_{task.id}"
                )
            ])

        # Добавляем кнопку назад
        keyboard.inline_keyboard.append([
            InlineKeyboardButton(text="🔙 Назад", callback_data="manage_reminders")
        ])

        await callback.message.edit_text("🗑️ Выберите напоминание для удаления:", reply_markup=keyboard)
        await callback.answer()


@router.callback_query(F.data.startswith("delete_reminder_"))
async def delete_reminder_confirm(callback: CallbackQuery):
    """Подтверждение удаления напоминания"""
    task_id = int(callback.data.split("_")[2])

    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к этой функции")
            return

        # Получаем задачу
        task = await session.scalar(
            select(Task).where(Task.id == task_id)
        )

        if not task:
            await callback.answer("❌ Напоминание не найдено")
            return

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"confirm_delete_{task.id}"),
                    InlineKeyboardButton(text="❌ Отмена", callback_data="manage_reminders")
                ]
            ]
        )

        await callback.message.edit_text(
            f"🗑️ Вы уверены, что хотите удалить напоминание?\n\n"
            f"📝 <b>{task.title}</b>\n"
            f"🔄 {get_recurrence_name(task.recurrence_pattern)}\n"
            f"⏰ {task.reminder_time.strftime('%H:%M') if task.reminder_time else 'Не установлено'}\n",
            reply_markup=keyboard,
            parse_mode='HTML'
        )
        await callback.answer()


@router.callback_query(F.data.startswith("confirm_delete_"))
async def confirm_delete_reminder(callback: CallbackQuery):
    """Подтвержденное удаление напоминания"""
    task_id = int(callback.data.split("_")[2])

    async with AsyncSessionLocal() as session:
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к этой функции")
            return

        # Получаем задачу
        task = await session.scalar(
            select(Task).where(Task.id == task_id)
        )

        if not task:
            await callback.answer("❌ Напоминание не найдено")
            return

        # Сохраняем информацию для сообщения
        task_title = task.title

        # Удаляем повторяемость (превращаем в обычную задачу)
        task.is_recurring = False
        task.recurrence_pattern = None
        task.recurrence_days = None
        task.reminder_time = None
        task.next_reminder = None

        await session.commit()

        await callback.message.edit_text(
            f"✅ Напоминание для задачи <b>'{task_title}'</b> успешно удалено!\n"
            f"Задача сохранена как разовая.",
            parse_mode='HTML'
        )
        await callback.answer()


@router.callback_query(F.data == "back_to_tasks_menu")
async def back_to_tasks_menu(callback: CallbackQuery):
    """Возврат в меню задач"""
    # Создаем сессию для проверки прав доступа
    async with AsyncSessionLocal() as session:
        # Проверяем, является ли пользователь администратором
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user or not user.is_admin:
            await callback.answer("❌ У вас нет доступа к административным функциям")
            return

        # Показываем меню задач администратора
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="➕ Создать задачу", callback_data="create_task")],
                [InlineKeyboardButton(text="📋 Все задачи", callback_data="list_all_tasks")],
                [InlineKeyboardButton(text="👥 Задачи сотрудника", callback_data="view_employee_tasks")],
                [InlineKeyboardButton(text="🔔 Управление напоминаниями", callback_data="manage_reminders")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_admin_menu")]
            ]
        )

        await callback.message.edit_text("📋 Управление задачами:", reply_markup=keyboard)
        await callback.answer()


@router.message(F.text == "📋 Мои задачи")
async def my_tasks_menu(message: Message):
    """Показать задачи текущего пользователя с кнопками управления"""
    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Находим пользователя
        user = await session.scalar(
            select(User).where(User.telegram_id == message.from_user.id)
        )

        if not user:
            await message.answer("❌ Пользователь не найден")
            return

        # Получаем задачи пользователя
        result = await session.execute(
            select(Task).where(
                Task.user_id == user.id,
                Task.status != 'completed'  # Показываем только активные задачи
            ).order_by(
                Task.due_date.asc(),
                Task.created_at.desc()
            )
        )
        tasks = result.scalars().all()

        if not tasks:
            await message.answer("📭 У вас пока нет активных задач")
            return

        # Отправляем краткую инструкцию один раз
        help_text = (
            "💡 <i>Используйте кнопки под каждой задачей для управления</i>\n\n"
            "📋 <b>Ваши активные задачи:</b>"
        )
        await message.answer(help_text, parse_mode='HTML')

        # Отображаем каждую задачу с кнопками
        for task in tasks:
            status_emoji = "⏳" if task.status == 'pending' else "🔄"
            status_text = "Ожидает" if task.status == 'pending' else "В работе"

            task_text = f"{status_emoji} <b>{task.title}</b>\n"
            task_text += f"📊 Статус: {status_text}\n"

            if task.description:
                task_text += f"📝 {task.description}\n"
            if task.due_date:
                task_text += f"📅 Срок: {task.due_date.strftime('%d.%m.%Y %H:%M')}\n"

            task_text += f"🆔 ID: {task.id}"

            # Добавляем кнопки для управления задачей
            keyboard = InlineKeyboardMarkup(inline_keyboard=[])

            if task.status == 'pending':
                keyboard.inline_keyboard.append([
                    InlineKeyboardButton(
                        text="🔄 Начать выполнение",
                        callback_data=f"start_task_{task.id}"
                    )
                ])
            elif task.status == 'in_progress':
                keyboard.inline_keyboard.append([
                    InlineKeyboardButton(
                        text="✅ Завершить задачу",
                        callback_data=f"complete_task_{task.id}"
                    )
                ])

            await message.answer(task_text, reply_markup=keyboard, parse_mode='HTML')


@router.message(F.text.startswith("/complete_task"))
async def complete_my_task(message: Message):
    """Завершение задачи пользователем"""
    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Находим пользователя
        user = await session.scalar(
            select(User).where(User.telegram_id == message.from_user.id)
        )

        if not user:
            await message.answer("❌ Пользователь не найден")
            return

        # Парсим ID задачи из команды
        try:
            task_id = int(message.text.split()[1])
        except (IndexError, ValueError):
            await message.answer(
                "❌ Неверный формат команды.\n"
                "Используйте: /complete_task [ID_задачи]\n\n"
                "ID задачи можно посмотреть в списке ваших задач"
            )
            return

        # Находим задачу
        task = await session.scalar(
            select(Task).where(
                Task.id == task_id,
                Task.user_id == user.id
            )
        )

        if not task:
            await message.answer("❌ Задача не найдена или у вас нет доступа к этой задаче")
            return

        if task.status == 'completed':
            await message.answer("ℹ️ Эта задача уже выполнена")
            return

        # Обновляем статус задачи
        task.status = 'completed'
        await session.commit()

        await message.answer(
            f"✅ Задача <b>'{task.title}'</b> отмечена как выполненная!",
            parse_mode='HTML'
        )


@router.callback_query(F.data.startswith("start_task_"))
async def start_task_callback(callback: CallbackQuery):
    """Обработка начала задачи через кнопку"""
    task_id = int(callback.data.split("_")[2])

    async with AsyncSessionLocal() as session:
        # Находим пользователя
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user:
            await callback.answer("❌ Пользователь не найден")
            return

        # Находим задачу
        task = await session.scalar(
            select(Task).where(
                Task.id == task_id,
                Task.user_id == user.id
            )
        )

        if not task:
            await callback.answer("❌ Задача не найдена")
            return

        if task.status == 'completed':
            await callback.answer("❌ Задача уже завершена")
            return

        if task.status == 'in_progress':
            await callback.answer("ℹ️ Задача уже в работе")
            return

        # Обновляем статус задачи
        task.status = 'in_progress'
        await session.commit()

        # Удаляем старое сообщение с кнопками и показываем уведомление
        await callback.message.delete()
        await callback.message.answer(
            f"🔄 <b>Задача начата!</b>\n\n"
            f"📝 <b>{task.title}</b>\n"
            f"📊 Статус: В работе\n"
            f"⏰ Не забудьте отметить выполнение когда закончите",
            parse_mode='HTML'
        )
        await callback.answer()



@router.callback_query(F.data.startswith("complete_task_"))
async def complete_task_callback(callback: CallbackQuery):
    """Обработка завершения задачи через кнопку"""
    task_id = int(callback.data.split("_")[2])

    async with AsyncSessionLocal() as session:
        # Находим пользователя
        user = await session.scalar(
            select(User).where(User.telegram_id == callback.from_user.id)
        )

        if not user:
            await callback.answer("❌ Пользователь не найден")
            return

        # Находим задачу
        task = await session.scalar(
            select(Task).where(
                Task.id == task_id,
                Task.user_id == user.id
            )
        )

        if not task:
            await callback.answer("❌ Задача не найдена")
            return

        if task.status == 'completed':
            await callback.answer("ℹ️ Задача уже выполнена")
            return

        # Обновляем статус задачи
        task.status = 'completed'
        await session.commit()

        await callback.message.edit_text(
            f"✅ Задача <b>'{task.title}'</b> выполнена!\n\n"
            f"Отличная работа! 🎉",
            parse_mode='HTML'
        )
        await callback.answer()

@router.callback_query(F.data == "back_to_main_menu")
async def back_to_main_menu(callback: CallbackQuery, state: FSMContext):
    """Возврат в главное меню"""
    await state.clear()
    await callback.message.edit_text(
        "👋 Добро пожаловать!",
        reply_markup=get_main_keyboard()
    )
    await callback.answer()

