"""Input validation for CLI arguments."""
import re

from .errors import ValidationError

SKU_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{0,19}$")
STATUSES = ("open", "paid", "shipped", "cancelled")
# allowed status changes: current -> set of next statuses
TRANSITIONS = {
    "open": {"paid", "cancelled"},
    "paid": {"shipped", "cancelled"},
    "shipped": set(),
    "cancelled": set(),
}


def sku(text):
    text = text.strip().upper()
    if not SKU_RE.match(text):
        raise ValidationError(f"invalid sku: {text}")
    return text


def product_name(text):
    text = " ".join(text.split())
    if not text:
        raise ValidationError("product name must not be empty")
    return text


def quantity(value, allow_zero=False):
    if value < 0 or (value == 0 and not allow_zero):
        raise ValidationError(f"invalid quantity: {value}")
    return value


def status(text):
    if text not in STATUSES:
        raise ValidationError(f"invalid status: {text} (expected one of {', '.join(STATUSES)})")
    return text


def item_spec(text):
    """'SKU:QTY' -> (sku, qty). QTY defaults to 1."""
    if ":" in text:
        s, _, q = text.partition(":")
        try:
            qty = int(q)
        except ValueError:
            raise ValidationError(f"invalid item: {text}")
    else:
        s, qty = text, 1
    return sku(s), quantity(qty)
