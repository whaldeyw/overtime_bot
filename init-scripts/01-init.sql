-- Установка временной зоны для базы данных
ALTER DATABASE mydb SET timezone TO 'UTC';

-- Создание расширений если нужны
-- CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
-- CREATE EXTENSION IF NOT EXISTS "pg_trgm";

-- Базовые настройки производительности
ALTER SYSTEM SET shared_buffers = '128MB';
ALTER SYSTEM SET effective_cache_size = '512MB';
ALTER SYSTEM SET work_mem = '16MB';

-- Перезагружаем конфигурацию
SELECT pg_reload_conf();