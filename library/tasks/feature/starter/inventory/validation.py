import re

from .errors import InventoryError

SKU_RE = re.compile(r"^SKU-\d+$")


def validate_item(item):
    if not SKU_RE.match(item.sku):
        raise InventoryError(f"bad SKU {item.sku!r} (expected SKU-<number>)")
    if not item.name.strip():
        raise InventoryError("name must not be empty")
    if item.qty < 0:
        raise InventoryError("quantity cannot be negative")
    if item.price_cents < 0:
        raise InventoryError("price cannot be negative")
    return item
