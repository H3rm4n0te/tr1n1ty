from .errors import InventoryError
from .models import Item
from .validation import validate_item, validate_location


class Inventory:
    def __init__(self, items=()):
        self._items = {}
        for i in items:
            self._items[i.sku] = validate_item(i)

    def all(self):
        return sorted(self._items.values(), key=lambda i: int(i.sku.split("-")[1]))

    def get(self, sku):
        try:
            return self._items[sku]
        except KeyError:
            raise InventoryError(f"unknown SKU {sku}")

    def add(self, sku, name, qty, price_cents, location="UNASSIGNED"):
        if sku in self._items:
            raise InventoryError(f"{sku} already exists")
        item = validate_item(Item(sku, name, qty, price_cents, location))
        self._items[sku] = item
        return item

    def adjust(self, sku, delta):
        item = self.get(sku)
        if item.qty + delta < 0:
            raise InventoryError(f"{sku}: only {item.qty} in stock")
        item.qty += delta
        return item

    def move(self, sku, location):
        item = self.get(sku)
        item.location = validate_location(location)
        return item

    def items_at(self, location):
        return [i for i in self.all() if i.location == location]

    def remove(self, sku):
        self.get(sku)
        return self._items.pop(sku)

    def low_stock(self, threshold):
        return [i for i in self.all() if i.qty < threshold]

    def total_value_cents(self):
        return sum(i.value_cents() for i in self._items.values())
