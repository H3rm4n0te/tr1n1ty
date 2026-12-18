"""Rounding helpers."""


def round_cents(value):
    """Round a fractional number of cents to a whole number of cents."""
    return int(round(value))
