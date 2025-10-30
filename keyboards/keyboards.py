from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton

def get_main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="✅ Пришел"), KeyboardButton(text="⏸ Перерыв")],
            [KeyboardButton(text="🏠 Ушел"), KeyboardButton(text="💰 Финансовый отчет")],
            [KeyboardButton(text="📋 Мои задачи"), KeyboardButton(text="📊 График")]
        ],
        resize_keyboard=True
    )

def get_admin_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="👥 Сотрудники"), KeyboardButton(text="📊 Отчеты")],
            [KeyboardButton(text="📋 Задачи"), KeyboardButton(text="📅 Графики")],
            [KeyboardButton(text="🔙 Главное меню")]
        ],
        resize_keyboard=True
    )

def get_finance_report_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔙 Отмена отчета")]
        ],
        resize_keyboard=True
    )

def get_task_actions_keyboard(task_id: int):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Выполнено", callback_data=f"complete_task_{task_id}")],
            [InlineKeyboardButton(text="📝 В процессе", callback_data=f"progress_task_{task_id}")]
        ]
    )

def get_admin_tasks_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Создать задачу", callback_data="create_task")],
            [InlineKeyboardButton(text="📋 Список всех задач", callback_data="list_all_tasks")],
            [InlineKeyboardButton(text="👥 Задачи по сотрудникам", callback_data="view_employee_tasks")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_admin_menu")]
        ]
    )