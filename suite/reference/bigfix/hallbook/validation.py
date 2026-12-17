"""Input validation shared by the services and the CLI. Every function raises
ValidationError (or PolicyError for business rules) and returns the cleaned value."""
import re

from . import config, timeutil
from .errors import PolicyError, ValidationError

_ROOM_ID = re.compile(r"^[A-Z][A-Z0-9-]{0,15}$")
_PROMO = re.compile(r"^[A-Z0-9]{3,20}$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def room_id(value):
    value = (value or "").strip().upper()
    if not _ROOM_ID.match(value):
        raise ValidationError(f"bad room id {value!r} (letters, digits, '-', max 16)")
    return value


def name(value, what="name"):
    value = " ".join((value or "").split())
    if not value or len(value) > 80:
        raise ValidationError(f"{what} must be 1-80 characters")
    return value


def positive_int(value, what, maximum=None):
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{what} must be a whole number") from None
    if n < 1 or (maximum is not None and n > maximum):
        raise ValidationError(f"{what} must be between 1 and {maximum or 'infinity'}")
    return n


def non_negative_int(value, what):
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValidationError(f"{what} must be a whole number") from None
    if n < 0:
        raise ValidationError(f"{what} must not be negative")
    return n


def email(value):
    value = (value or "").strip()
    if not _EMAIL.match(value):
        raise ValidationError(f"bad email address {value!r}")
    return value


def tier(value):
    value = (value or "").strip().lower()
    if value not in config.TIERS:
        raise ValidationError(f"unknown tier {value!r} (choose from {', '.join(config.TIERS)})")
    return value


def promo_code(value):
    value = (value or "").strip().upper()
    if not _PROMO.match(value):
        raise ValidationError(f"bad promo code {value!r} (3-20 letters/digits)")
    return value


def booking_times(start, end):
    """Check a requested booking interval; return its length in minutes."""
    if end <= start:
        raise ValidationError("booking must end after it starts")
    minutes = timeutil.minutes_between(start, end)
    step = config.BOOKING_STEP_MINUTES
    for label, moment in (("start", start), ("end", end)):
        if timeutil.local_minute_of_day(moment) % step or moment.second:
            raise ValidationError(f"booking {label} must be on a {step}-minute boundary")
    if minutes < config.MIN_BOOKING_MINUTES:
        raise ValidationError(f"bookings must be at least {config.MIN_BOOKING_MINUTES} minutes")
    if minutes > config.MAX_BOOKING_MINUTES:
        raise ValidationError(f"bookings may be at most {config.MAX_BOOKING_MINUTES // 60} hours")
    return minutes


def not_in_past(start, now):
    if start <= now:
        raise PolicyError("cannot book or move a booking to a time that has already started")


def attendees(room, value):
    n = positive_int(value, "attendees")
    if n > room.capacity:
        raise PolicyError(f"room {room.id} holds at most {room.capacity} people (asked for {n})")
    return n


def page(value):
    return positive_int(value, "page")


def page_size(value):
    return positive_int(value, "page size", config.MAX_PAGE_SIZE)


def status(value):
    if value is None:
        return None
    value = value.strip().lower()
    if value not in config.BOOKING_STATUSES:
        raise ValidationError(f"unknown status {value!r}")
    return value
