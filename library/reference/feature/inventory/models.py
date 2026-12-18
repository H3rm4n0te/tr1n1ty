from dataclasses import dataclass, asdict


@dataclass
class Item:
    sku: str
    name: str
    qty: int
    price_cents: int
    location: str = "UNASSIGNED"

    def value_cents(self):
        return self.qty * self.price_cents

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(sku=d["sku"], name=d["name"], qty=int(d["qty"]), price_cents=int(d["price_cents"]),
                   location=d.get("location", "UNASSIGNED"))
