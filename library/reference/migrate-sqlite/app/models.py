"""Plain data objects returned by the repository layer. Money is integer cents."""
from dataclasses import dataclass, field
from typing import List, Optional

from . import money


@dataclass
class Product:
    id: int
    sku: str
    name: str
    price: int
    stock: int
    deleted_at: Optional[str] = None

    @classmethod
    def from_row(cls, row):
        return cls(row["id"], row["sku"], row["name"], row["price_cents"], row["qty_on_hand"], row["deleted_at"])


@dataclass
class OrderItem:
    id: int
    order_id: int
    product_id: int
    sku: str
    name: str
    qty: int
    unit_price: int

    @property
    def line_total(self):
        return money.line_total(self.qty, self.unit_price)

    @classmethod
    def from_row(cls, row):
        return cls(row["id"], row["order_id"], row["product_id"], row["sku"], row["name"], row["qty"],
                   row["unit_price_cents"])


@dataclass
class Order:
    id: int
    customer_id: Optional[int]
    customer_name: Optional[str]
    customer_email: Optional[str]
    customer_phone: Optional[str]
    created_at: str
    status: str
    items: List[OrderItem] = field(default_factory=list)

    @property
    def total(self):
        return money.add(i.line_total for i in self.items)

    @classmethod
    def from_row(cls, row):
        return cls(row["id"], row["customer_id"], row["customer_name"], row["customer_email"],
                   row["customer_phone"], row["created_at"], row["status"])
