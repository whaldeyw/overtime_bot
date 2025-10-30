def validate_number(text: str) -> bool:
    try:
        float(text)
        return True
    except ValueError:
        return False

def validate_time_format(text: str) -> bool:
    try:
        from datetime import datetime
        datetime.strptime(text, '%H:%M')
        return True
    except ValueError:
        return False