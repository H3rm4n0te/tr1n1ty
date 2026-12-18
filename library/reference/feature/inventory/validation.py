import re

from .errors import InventoryError

SKU_RE = re.compile(r"^SKU-\d+$")
LOC_RE = re.compile(r"^[A-Z]-\d{2}$")


def validate_location(loc):
    if loc != "UNASSIGNED" and not LOC_RE.fullmatch(loc or ""):
        raise InventoryError(f"bad location {loc!r} (expected e.g. A-03 or UNASSIGNED)")
    return loc


def validate_item(item):
    if not SKU_RE.match(item.sku):
        raise InventoryError(f"bad SKU {item.sku!r} (expected SKU-<number>)")
    if not item.name.strip():
        raise InventoryError("name must not be empty")
    if item.qty < 0:
        raise InventoryError("quantity cannot be negative")
    if item.price_cents < 0:
        raise InventoryError("price cannot be negative")
    validate_location(item.location)
    return item
