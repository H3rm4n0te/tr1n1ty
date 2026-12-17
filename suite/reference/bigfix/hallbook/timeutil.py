"""Time helpers.

Convention (README.md "Time"): every datetime inside the library is a timezone-aware
datetime in UTC. Venue local time only appears at the edges of the system:

* parsing what a user typed (``parse_local``),
* printing (``format_local``),
* deciding which *local calendar day* something belongs to (``local_date``,
  ``local_day_bounds``, ``local_range``).

The venue uses a fixed UTC offset (config.VENUE_UTC_OFFSET_MINUTES), so a local day is
always exactly 24 hours long.
"""
from datetime import date, datetime, timedelta, timezone

from . import config
from .errors import ValidationError

UTC = timezone.utc
VENUE_TZ = timezone(timedelta(minutes=config.VENUE_UTC_OFFSET_MINUTES))

_UTC_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_LOCAL_INPUT_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M")
_LOCAL_OUTPUT_FORMAT = "%Y-%m-%d %H:%M"


# --- conversions -------------------------------------------------------------------------

def ensure_utc(dt):
    """Return ``dt`` converted to UTC. Naive datetimes are a programming error."""
    if not isinstance(dt, datetime):
        raise TypeError(f"expected datetime, got {type(dt).__name__}")
    if dt.tzinfo is None:
        raise ValueError("naive datetime passed where an aware UTC datetime is required")
    return dt.astimezone(UTC)


def parse_utc(text):
    """Parse the storage format ``2026-03-04T01:00:00Z`` into an aware UTC datetime."""
    if not isinstance(text, str) or not text.endswith("Z"):
        raise ValidationError(f"not a UTC timestamp: {text!r}")
    try:
        dt = datetime.strptime(text, _UTC_FORMAT)
    except ValueError:
        raise ValidationError(f"not a UTC timestamp: {text!r}") from None
    return dt.replace(tzinfo=UTC)


def format_utc(dt):
    """Aware datetime -> storage format ``YYYY-MM-DDTHH:MM:SSZ``."""
    return ensure_utc(dt).strftime(_UTC_FORMAT)


def parse_local(text):
    """User input in venue local time (``2026-03-03 20:00``) -> aware UTC datetime."""
    text = (text or "").strip()
    for fmt in _LOCAL_INPUT_FORMATS:
        try:
            naive = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return naive.replace(tzinfo=VENUE_TZ).astimezone(UTC)
    raise ValidationError(f"bad local time {text!r} (expected YYYY-MM-DD HH:MM)")


def to_local(dt):
    """Aware datetime -> the same instant expressed in venue local time."""
    return ensure_utc(dt).astimezone(VENUE_TZ)


def format_local(dt):
    """Aware datetime -> ``YYYY-MM-DD HH:MM`` in venue local time."""
    return to_local(dt).strftime(_LOCAL_OUTPUT_FORMAT)


def format_local_time(dt):
    """Aware datetime -> ``HH:MM`` in venue local time."""
    return to_local(dt).strftime("%H:%M")


def local_date(dt):
    """The venue-local calendar day an instant falls on."""
    return to_local(dt).date()


def parse_date(text):
    """``YYYY-MM-DD`` -> date (a local calendar day)."""
    try:
        return date.fromisoformat((text or "").strip())
    except ValueError:
        raise ValidationError(f"bad date {text!r} (expected YYYY-MM-DD)") from None


# --- day arithmetic ----------------------------------------------------------------------

def local_day_bounds(day):
    """Local calendar day -> half-open UTC interval ``[start, end)`` covering it."""
    start = datetime(day.year, day.month, day.day, tzinfo=VENUE_TZ).astimezone(UTC)
    return start, start + timedelta(days=1)


def local_range(first_day, last_day):
    """Inclusive range of local days -> half-open UTC interval ``[start, end)``.

    ``local_range(d, d)`` is the same as ``local_day_bounds(d)``.
    """
    if last_day < first_day:
        raise ValidationError(f"date range is backwards: {first_day} > {last_day}")
    return local_day_bounds(first_day)[0], local_day_bounds(last_day)[1]


def iter_days(first_day, last_day):
    """Yield every local day from ``first_day`` to ``last_day`` inclusive."""
    day = first_day
    while day <= last_day:
        yield day
        day += timedelta(days=1)


def day_count(first_day, last_day):
    return (last_day - first_day).days + 1


# --- durations ---------------------------------------------------------------------------

def minutes_between(start, end):
    """Exact length of ``[start, end)`` in whole minutes (may span several days).

    Raises ValueError if the interval is not a whole number of minutes; booking times are
    always on whole minutes, so that indicates a bug in the caller.
    """
    delta = ensure_utc(end) - ensure_utc(start)
    seconds = delta.days * 86400 + delta.seconds
    if delta.microseconds or seconds % 60:
        raise ValueError(f"interval is not a whole number of minutes: {delta}")
    return seconds // 60


def whole_minutes_until(now, then):
    """Whole minutes from ``now`` until ``then``, rounded down (negative if past)."""
    delta = ensure_utc(then) - ensure_utc(now)
    return int(delta.total_seconds() // 60)


def overlap_minutes(a_start, a_end, b_start, b_end):
    """Minutes shared by the half-open intervals ``[a_start, a_end)`` and ``[b_start, b_end)``."""
    start = max(a_start, b_start)
    end = min(a_end, b_end)
    if end <= start:
        return 0
    return minutes_between(start, end)


def intervals_overlap(a_start, a_end, b_start, b_end):
    """True if half-open intervals overlap. Touching intervals (a_end == b_start) do not."""
    return a_start < b_end and b_start < a_end


def is_weekend(dt):
    """True if ``dt`` falls on a Saturday or Sunday in venue local time."""
    return to_local(dt).weekday() >= 5


def local_minute_of_day(dt):
    loc = to_local(dt)
    return loc.hour * 60 + loc.minute


# --- clock -------------------------------------------------------------------------------

def utc_now():
    """Current time in UTC, truncated to whole seconds."""
    return datetime.now(UTC).replace(microsecond=0)
