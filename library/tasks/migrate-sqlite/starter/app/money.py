"""Money helpers. Prices are dollars stored as floating point numbers."""
import math

from .errors import ValidationError


def parse_price(text):
    """Parse a price typed on the command line, e.g. '19.99' -> 19.99."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise ValidationError(f"invalid price: {text}")
    if not math.isfinite(value) or value < 0:
        raise ValidationError(f"invalid price: {text}")
    return value


def fmt(amount):
    """Format an amount of money for display: 2 decimals, no currency sign."""
    return f"{amount:.2f}"


def line_total(qty, unit_price):
    return qty * unit_price


def add(amounts):
    total = 0.0
    for a in amounts:
        total += a
    return total
