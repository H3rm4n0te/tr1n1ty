"""Booking prices.

Price of a booking (README.md "Pricing"), all steps in integer cents, each rounded half-up:

1. base       = room hourly rate x booked minutes / 60
2. surcharge  = WEEKEND_SURCHARGE_BP of base, if the booking starts on a local Sat/Sun
3. tier       = the customer's TIER_DISCOUNT_BP of (base + surcharge)
4. promo      = promo percent of (base + surcharge - tier)
5. total      = base + surcharge - tier - promo

Tax is not part of a booking's price; it is added on invoices (invoicing.py).
"""
from dataclasses import dataclass, asdict

from . import config, discounts, money, timeutil


@dataclass
class Quote:
    room_id: str
    customer_id: str
    minutes: int
    base_cents: int
    surcharge_cents: int
    tier_discount_cents: int
    promo_discount_cents: int
    total_cents: int
    promo_code: object = None

    def to_dict(self):
        return asdict(self)

    def lines(self):
        """Human-readable breakdown, one ``(label, cents)`` pair per non-zero step."""
        out = [(f"Room {self.room_id}, {self.minutes} min", self.base_cents)]
        if self.surcharge_cents:
            out.append(("Weekend surcharge", self.surcharge_cents))
        if self.tier_discount_cents:
            out.append(("Member discount", -self.tier_discount_cents))
        if self.promo_discount_cents:
            out.append((f"Promo {self.promo_code}", -self.promo_discount_cents))
        out.append(("Total", self.total_cents))
        return out


def _billable_minutes(start, end):
    """Length of the booking in minutes; bookings may last several days."""
    duration = end - start
    return duration.seconds // 60


class PricingEngine:
    def __init__(self, rooms, customers, promos):
        self.rooms = rooms
        self.customers = customers
        self.promos = promos

    def quote(self, room_id, customer_id, start, end, promo_code=None, check_promo=True):
        room = self.rooms.get(room_id)
        customer = self.customers.get(customer_id)
        minutes = _billable_minutes(start, end)

        base = money.prorate(room.hourly_rate_cents, minutes)
        surcharge = money.apply_bp(base, config.WEEKEND_SURCHARGE_BP) if timeutil.is_weekend(start) else 0
        gross = base + surcharge
        tier = money.apply_bp(gross, config.TIER_DISCOUNT_BP[customer.tier])
        after_tier = gross - tier

        promo_cut = 0
        if promo_code:
            promo = self.promos.get(promo_code)
            if check_promo:
                discounts.check_applicable(promo, start)
            promo_cut = discounts.discount_cents(promo, after_tier)

        return Quote(room_id=room.id, customer_id=customer.id, minutes=minutes, base_cents=base,
                     surcharge_cents=surcharge, tier_discount_cents=tier,
                     promo_discount_cents=promo_cut, total_cents=after_tier - promo_cut,
                     promo_code=promo_code)
