"""Rounding helpers."""


def round_cents(value):
    """Round a fractional number of cents to a whole number of cents."""
    from decimal import Decimal, ROUND_HALF_UP
    return int(Decimal(repr(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
