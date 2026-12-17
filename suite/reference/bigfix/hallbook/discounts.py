"""Promo codes.

A promo code gives ``percent_bp`` off a booking's price after the tier discount. It is
valid for bookings whose *start* falls on a local calendar day between ``first_day`` and
``last_day`` inclusive, and at most ``max_uses`` times (None = unlimited). A use is
recorded when a booking is created with the code; rescheduling does not use it again and
cancelling does not give the use back.
"""
from . import money, timeutil, validation
from .errors import ConflictError, PolicyError
from .models import Promo


class PromoService:
    def __init__(self, app):
        self.app = app
        self.promos = app.promos

    def add(self, code, percent, first_day, last_day, max_uses=None):
        code = validation.promo_code(code)
        if self.promos.exists(code):
            raise ConflictError(f"promo code {code} already exists")
        bp = money.parse_percent(percent) if isinstance(percent, str) else int(percent)
        if last_day < first_day:
            raise PolicyError("promo last day is before its first day")
        if max_uses is not None:
            max_uses = validation.positive_int(max_uses, "max uses")
        promo = Promo(code=code, percent_bp=bp, first_day=first_day, last_day=last_day,
                      max_uses=max_uses)
        self.promos.save(promo)
        self.app.audit.record("promo.add", code, self.app.now(), percent_bp=bp)
        return promo

    def list(self):
        return self.promos.all()


def check_applicable(promo, start):
    """Raise PolicyError unless ``promo`` may be used for a booking starting at ``start``."""
    day = timeutil.local_date(start)
    if not (promo.first_day <= day <= promo.last_day):
        raise PolicyError(f"promo code {promo.code} is valid for bookings starting "
                          f"{promo.first_day} to {promo.last_day} only")
    if promo.max_uses is not None and promo.uses >= promo.max_uses:
        raise PolicyError(f"promo code {promo.code} has been used up")


def discount_cents(promo, amount_cents):
    return money.apply_bp(amount_cents, promo.percent_bp)


def record_use(promos, code):
    promo = promos.get(code)
    promo.uses += 1
    promos.save(promo)
    return promo
