import re
from datetime import date

from .errors import TrackerError

_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(text):
    """Parse YYYY-MM-DD into a date. Raises TrackerError for anything else."""
    if not isinstance(text, str) or not _DATE.fullmatch(text):
        raise TrackerError(f"invalid date: {text!r} (expected YYYY-MM-DD)")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise TrackerError(f"invalid date: {text!r}") from None


def format_date(d):
    return d.isoformat() if d else "-"


def today():
    return date.today()
