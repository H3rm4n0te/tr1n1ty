"""Customer invoices for a range of local days.

An invoice covers the customer's bookings whose start falls on a local day in
``[first_day, last_day]`` (inclusive). Confirmed bookings appear at their price; cancelled
bookings appear as a "cancellation fee" line for the retained amount (price - refund), and
are left out when nothing was retained. Tax (config.TAX_RATE_BP) is computed ONCE on the
subtotal, rounded half-up. Lines are ordered by booking start, then booking id.
"""
from dataclasses import dataclass, field

from . import config, money, timeutil


@dataclass
class InvoiceLine:
    booking_id: str
    day: object
    room_id: str
    description: str
    amount_cents: int


@dataclass
class Invoice:
    customer_id: str
    customer_name: str
    first_day: object
    last_day: object
    lines: list = field(default_factory=list)
    subtotal_cents: int = 0
    tax_cents: int = 0
    total_cents: int = 0

    def to_dict(self):
        return {"customer_id": self.customer_id, "first_day": self.first_day.isoformat(),
                "last_day": self.last_day.isoformat(),
                "lines": [{"booking_id": l.booking_id, "day": l.day.isoformat(), "room_id": l.room_id,
                           "description": l.description, "amount": money.format_cents(l.amount_cents)}
                          for l in self.lines],
                "subtotal": money.format_cents(self.subtotal_cents),
                "tax": money.format_cents(self.tax_cents),
                "total": money.format_cents(self.total_cents)}


def build_invoice(app, customer_id, first_day, last_day):
    customer = app.customers.get(customer_id)
    start, end = timeutil.local_range(first_day, last_day)
    bookings = [b for b in app.bookings.for_customer(customer.id) if start <= b.start < end]
    bookings.sort(key=lambda b: (b.start, b.id))

    inv = Invoice(customer_id=customer.id, customer_name=customer.name,
                  first_day=first_day, last_day=last_day)
    for b in bookings:
        when = timeutil.format_local(b.start)
        if b.is_confirmed:
            desc = f"{b.room_id} {when}, {b.duration_minutes} min"
            amount = b.price_cents
        else:
            amount = b.retained_cents
            if amount <= 0:
                continue
            desc = f"Cancellation fee {b.room_id} {when}"
        inv.lines.append(InvoiceLine(booking_id=b.id, day=timeutil.local_date(b.start),
                                     room_id=b.room_id, description=desc, amount_cents=amount))
    inv.subtotal_cents = sum(l.amount_cents for l in inv.lines)
    inv.tax_cents = money.apply_bp(inv.subtotal_cents, config.TAX_RATE_BP)
    inv.total_cents = inv.subtotal_cents + inv.tax_cents
    return inv


def render_invoice(inv):
    out = [f"INVOICE {config.VENUE_NAME}",
           f"Customer: {inv.customer_name} ({inv.customer_id})",
           f"Period:   {inv.first_day} to {inv.last_day}", ""]
    for l in inv.lines:
        out.append(f"{l.booking_id}  {l.description:<44} {money.format_cents(l.amount_cents):>10}")
    if not inv.lines:
        out.append("(no billable bookings)")
    out += ["",
            f"{'Subtotal':<51}{money.format_cents(inv.subtotal_cents):>10}",
            f"{'Tax ' + money.format_bp(config.TAX_RATE_BP):<51}{money.format_cents(inv.tax_cents):>10}",
            f"{'Total':<51}{money.format_cents(inv.total_cents):>10}"]
    return "\n".join(out)
