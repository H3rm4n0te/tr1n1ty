"""Money helpers.

Convention (README.md "Money"): amounts are integers in cents everywhere inside the library.
Decimal strings exist only at the edges (user input, printed output, CSV). Percentages are
basis points (1 bp = 0.01 %). Whenever a computation produces a fraction of a cent it is
rounded to a whole cent *half-up* (0.5 cent goes up) - always through ``div_half_up``.
"""
from decimal import Decimal, InvalidOperation

from .errors import ValidationError

BP_PER_WHOLE = 10000


def parse_amount(text):
    """``"80"``, ``"80.5"``, ``"80.50"`` -> 8050 cents. Rejects negatives and >2 decimals."""
    if isinstance(text, int):
        raise ValidationError("amounts must be given as decimal strings, not ints")
    raw = (text or "").strip().replace(",", "")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ValidationError(f"bad amount {text!r}") from None
    if not value.is_finite() or value < 0:
        raise ValidationError(f"bad amount {text!r}")
    if value.as_tuple().exponent < -2:
        raise ValidationError(f"amount {text!r} has more than 2 decimals")
    return int(value * 100)


def format_cents(cents):
    """8050 -> ``"80.50"``; -5 -> ``"-0.05"``."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(int(cents)), 100)
    return f"{sign}{whole}.{frac:02d}"


def format_money(cents):
    """8050 -> ``"$80.50"`` (used in human-readable output only)."""
    text = format_cents(cents)
    return f"-${text[1:]}" if text.startswith("-") else f"${text}"


def div_half_up(numerator, denominator):
    """Integer division rounded half-up (half away from zero for negative numerators)."""
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    if numerator < 0:
        return -div_half_up(-numerator, denominator)
    return (2 * numerator + denominator) // (2 * denominator)


def apply_bp(amount_cents, bp):
    """``bp`` basis points of ``amount_cents``, rounded half-up to a whole cent."""
    return div_half_up(amount_cents * bp, BP_PER_WHOLE)


def prorate(hourly_rate_cents, minutes):
    """Price of ``minutes`` at ``hourly_rate_cents`` per hour, rounded half-up."""
    if minutes < 0:
        raise ValueError("minutes must not be negative")
    return div_half_up(hourly_rate_cents * minutes, 60)


def parse_percent(text):
    """``"15"`` -> 1500 bp, ``"12.5"`` -> 1250 bp. Must be 0 < p <= 100, max 2 decimals."""
    raw = (text or "").strip().rstrip("%")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        raise ValidationError(f"bad percentage {text!r}") from None
    if not value.is_finite() or value <= 0 or value > 100:
        raise ValidationError(f"percentage must be > 0 and <= 100: {text!r}")
    if value.as_tuple().exponent < -2:
        raise ValidationError(f"percentage {text!r} has more than 2 decimals")
    return int(value * 100)


def format_bp(bp):
    """1250 -> ``"12.50%"``."""
    whole, frac = divmod(int(bp), 100)
    return f"{whole}.{frac:02d}%"
