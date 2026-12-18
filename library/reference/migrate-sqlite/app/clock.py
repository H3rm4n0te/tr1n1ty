"""Time source. Tests and scripted runs set APP_NOW to get deterministic timestamps."""
import datetime
import os

FORMAT = "%Y-%m-%d %H:%M:%S"


def now():
    """Current time as 'YYYY-MM-DD HH:MM:SS' (local time), or the value of $APP_NOW if it is set."""
    fixed = os.environ.get("APP_NOW")
    if fixed:
        return fixed
    return datetime.datetime.now().strftime(FORMAT)


def parse_date(text):
    """Validate a 'YYYY-MM-DD' date given on the command line and return it unchanged."""
    try:
        datetime.datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        from .errors import ValidationError
        raise ValidationError(f"invalid date: {text} (expected YYYY-MM-DD)")
    return text
