"""Invoice model."""
from dataclasses import dataclass, field

from .money import to_cents, format_cents
from .rounding import round_cents
from .tax import tax_for


@dataclass
class Line:
    description: str
    quantity: int
    unit_price: str          # decimal string, e.g. "19.99"
    discount_pct: float = 0.0

    def gross_cents(self):
        return self.quantity * to_cents(self.unit_price)

    def discount_cents(self):
        return round_cents(self.gross_cents() * self.discount_pct / 100)

    def net_cents(self):
        return self.gross_cents() - self.discount_cents()


@dataclass
class Invoice:
    region: str = "none"
    lines: list = field(default_factory=list)

    def add(self, description, quantity, unit_price, discount_pct=0.0):
        self.lines.append(Line(description, quantity, unit_price, discount_pct))
        return self

    def subtotal_cents(self):
        return sum(l.net_cents() for l in self.lines)

    def tax_cents(self):
        return tax_for(self.region, self.subtotal_cents())

    def total_cents(self):
        return self.subtotal_cents() + self.tax_cents()

    def summary(self):
        return {
            "subtotal": format_cents(self.subtotal_cents()),
            "tax": format_cents(self.tax_cents()),
            "total": format_cents(self.total_cents()),
        }
