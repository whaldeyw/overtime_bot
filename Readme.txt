# Overtime Bot - Telegram Bot for Work Process Management

## 📋 Описание проекта

Telegram бот для комплексного управления рабочими процессами, включая учет рабочего времени, финансовую отчетность, управление задачами и планирование рабочих графиков.

## ⚙️ Функциональные модули

### 1. 🕐 Модуль учета рабочего времени
- **✅ Пришел** - фиксация начала рабочего дня
- **🏠 Ушел** - завершение рабочего дня (блокируется до сдачи финансового отчета)
- **⏸️ Перерыв** - учет перерывов
- Автоматический расчет отработанного времени
- Защита от повторных отметок

### 2. 💰 Модуль финансовой отчетности
- Остаток в кассе на начало дня
- Выручка за день
- Расходы за день
- Примечания (опционально)
- Валидация числовых значений

### 3. 📋 Модуль управления задачами
- Автонапоминания (повторяющиеся задачи)
- Задачи от руководителей (разовые поручения)
- Автоматическая рассылка напоминаний
- Отслеживание статуса выполнения

### 4. 📅 Модуль рабочих графиков
- Месячное планирование рабочих смен
- Типы дней: рабочий, выходной, отпуск
- Проверка отметок на соответствие графику
- Учет опозданий и ранних уходов

### 5. 👨‍💼 Административная панель
- Несколько администраторов с равными правами
- Просмотр статусов сотрудников в реальном времени
- Мониторинг сдачи финансовых отчетов
- Управление задачами и графиками
- Выгрузка отчетов за периоды

## 🚀 Быстрый запуск (Docker)

### Предварительные требования
- Docker
- Docker Compose
- Telegram Bot Token от [@BotFather](https://t.me/BotFather)

### Запуск проекта

1. **Клонируйте репозиторий:**
```bash
git clone <repository-url>
cd overtime-bot
```

2. **Настройте переменные окружения:**
Создайте файл `.env` в корне проекта:
```env
# Database Configuration
POSTGRES_DB=your_database_name
POSTGRES_USER=your_username
POSTGRES_PASSWORD=your_secure_password
POSTGRES_HOST=postgres
POSTGRES_PORT=5432

# Bot Configuration
BOT_TOKEN=your_telegram_bot_token_here
ADMIN_IDS=your_telegram_id_here,another_admin_id

# Database URL (для приложения)
DATABASE_URL=postgresql+asyncpg://your_username:your_password@postgres:5432/your_database_name
```

3. **Запустите проект:**
```bash
docker-compose up -d --build
```

4. **Проверьте логи:**
```bash
docker-compose logs -f bot
```

## 🛠️ Ручная установка (Virtual Environment)

### Для Windows

1. **Установите Python 3.11+**
2. **Создайте виртуальное окружение:**
```bash
python -m venv venv
venv\Scripts\activate
```

3. **Установите зависимости:**
```bash
pip install -r requirements.txt
```

4. **Настройте базу данных PostgreSQL:**
- Установите PostgreSQL
- Создайте базу данных `mydb`
- Настройте `.env` файл

5. **Запустите бота:**
```bash
python bot.py
```

### Для Linux

1. **Установите Python 3.11+ и зависимости:**
```bash
sudo apt update
sudo apt install python3 python3-pip python3-venv postgresql postgresql-contrib
```

2. **Создайте виртуальное окружение:**
```bash
python3 -m venv venv
source venv/bin/activate
```

3. **Установите зависимости:**
```bash
pip install -r requirements.txt
```

4. **Настройте базу данных:**
```bash
sudo -u postgres psql
CREATE DATABASE mydb;
CREATE USER mydb WITH PASSWORD 'mydb';
GRANT ALL PRIVILEGES ON DATABASE mydb TO mydb;
```

5. **Запустите бота:**
```bash
python bot.py
```

## 📁 Структура проекта

overtime-bot/
├── bot.py                 # Главный файл бота
├── config.py             # Конфигурация
├── database/
│   ├── models.py         # SQLAlchemy модели
│   ├── database.py       # Настройка подключения к БД
│   ├── create_db.py      # Создание и инициализация БД
│   └── __init__.py
├── handlers/
│   ├── time_tracking.py  # Учет рабочего времени
│   ├── finance.py        # Финансовые отчеты
│   ├── tasks.py          # Управление задачами
│   ├── admin.py          # Административные функции
│   ├── schedule.py       # Рабочие графики
│   ├── start.py          # Команда start и регистрация
│   └── __init__.py
├── keyboards/
│   ├── keyboards.py      # Клавиатуры бота
│   └── __init__.py
├── utils/
│   ├── helpers.py        # Вспомогательные функции
│   ├── validators.py     # Валидация данных
│   └── __init__.py
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
└── README.md


## 🐳 Docker Compose структура

Проект использует multi-container приложение:
- **bot** - Python приложение с Aiogram
- **postgres** - База данных PostgreSQL
- **redis** - Кэширование (опционально)

## ⚙️ Конфигурация

### Основные переменные окружения:
- `BOT_TOKEN` - Токен Telegram бота
- `DATABASE_URL` - URL подключения к PostgreSQL
- `ADMIN_IDS` - ID администраторов через запятую

### База данных:
- PostgreSQL 13+
- Автоматическое создание таблиц при запуске
- Миграции через Alembic (в разработке)

## 🎯 Использование

### Для сотрудников:
1. Запустите бота командой `/start`
2. Отмечайте начало/конец рабочего дня
3. Сдавайте финансовые отчеты
4. Получайте и выполняйте задачи

### Для администраторов:
- Просмотр статусов всех сотрудников
- Управление задачами и графиками
- Мониторинг финансовых отчетов

## 🔧 Технологии

- **Python 3.11+** - основной язык
- **Aiogram 3.x** - Telegram Bot Framework
- **SQLAlchemy 2.0** - ORM
- **PostgreSQL** - база данных
- **Docker** - контейнеризация
- **Redis** - кэширование


**Примечание:** Перед запуском в продакшн убедитесь в правильности настройки переменных окружения и безопасности базы данных.