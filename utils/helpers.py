from datetime import datetime, time, timedelta

def calculate_work_time(time_record):
    """
    Вычисляет отработанное время на основе записи TimeRecord
    """
    if not time_record.start_time:
        return "не определено"

    now = datetime.now()

    # Преобразуем time объекты в datetime для расчетов
    start_datetime = datetime.combine(time_record.date, time_record.start_time)

    # Если end_time еще не установлен, используем текущее время
    if time_record.end_time:
        end_datetime = datetime.combine(time_record.date, time_record.end_time)
        # Если end_time меньше start_time, значит это следующий день
        if time_record.end_time < time_record.start_time:
            end_datetime += timedelta(days=1)
    else:
        end_datetime = now

    total_time = end_datetime - start_datetime

    # Вычитаем время перерыва если есть
    break_time = timedelta(0)
    if time_record.break_start and time_record.break_end:
        break_start_datetime = datetime.combine(time_record.date, time_record.break_start)
        break_end_datetime = datetime.combine(time_record.date, time_record.break_end)
        # Если break_end меньше break_start, значит перерыв перешел на следующий день
        if time_record.break_end < time_record.break_start:
            break_end_datetime += timedelta(days=1)
        break_time = break_end_datetime - break_start_datetime
        total_time -= break_time

    # Преобразуем в часы и минуты
    total_seconds = int(total_time.total_seconds())
    hours = total_seconds // 3600
    minutes = (total_seconds % 3600) // 60

    # Также вычисляем длительность перерыва
    break_seconds = int(break_time.total_seconds())
    break_hours = break_seconds // 3600
    break_minutes = (break_seconds % 3600) // 60

    result = f"{hours}ч {minutes}м"

    # Добавляем информацию о перерыве если он был
    if break_seconds > 0:
        result += f" (перерыв: {break_hours}ч {break_minutes}м)"

    return result