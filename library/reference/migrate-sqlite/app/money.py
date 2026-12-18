"""Money helpers. Amounts are integer cents."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

from .errors import ValidationError

PRICE_RE = re.compile(r"^[0-9]+(\.[0-9]{1,2})?$")


def parse_price(text):
    """Parse a price typed on the command line, e.g. '19.99' -> 1999 (cents). At most 2 decimals."""
    t = (text or "").strip()
    if not PRICE_RE.match(t):
        raise ValidationError(f"invalid price: {text}")
    return int(Decimal(t) * 100)


def cents_from_float(value):
    """Legacy REAL dollars -> cents: shortest repr of the float, rounded half up."""
    try:
        d = Decimal(repr(float(value)))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError(f"invalid money value: {value!r}")
    return int((d * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def fmt(cents):
    """Format an amount of cents for display: 2 decimals, no currency sign."""
    sign = "-" if cents < 0 else ""
    cents = abs(int(cents))
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def line_total(qty, unit_price):
    return qty * unit_price


def add(amounts):
    return sum(amounts, 0)
