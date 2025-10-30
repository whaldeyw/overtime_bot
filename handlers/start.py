from aiogram import Router
from aiogram.types import Message
from aiogram.filters import CommandStart
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy import select
from database.models import User
from keyboards.keyboards import get_main_keyboard, get_admin_keyboard
from config import config

router = Router()

# Создаем engine и sessionmaker один раз при запуске, а не для каждого сообщения
engine = create_async_engine(config.DATABASE_URL, echo=True)
AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

@router.message(CommandStart())
async def cmd_start(message: Message):
    user_id = message.from_user.id

    # Создаем сессию для этого запроса
    async with AsyncSessionLocal() as session:
        # Check if user exists
        user = await session.scalar(
            select(User).where(User.telegram_id == user_id)
        )

        if not user:
            # Create new user
            user = User(
                telegram_id=user_id,
                username=message.from_user.username,
                first_name=message.from_user.first_name,
                last_name=message.from_user.last_name,
                is_admin=(user_id in config.ADMIN_IDS)
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)

        # Определяем клавиатуру и текст
        if user.is_admin:
            keyboard = get_admin_keyboard()
            text = "👋 Добро пожаловать в панель администратора!"
        else:
            keyboard = get_main_keyboard()
            text = "👋 Добро пожаловать! Используйте кнопки для управления рабочим процессом."

        await message.answer(text, reply_markup=keyboard)