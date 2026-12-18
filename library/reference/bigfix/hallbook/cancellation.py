"""Cancelling bookings and refunds.

Refund policy (README.md "Cancellation"): the notice period is the number of whole minutes
from the moment of cancellation until the booking's start. The first row of
config.CANCELLATION_TIERS whose minimum notice is met gives the refund in basis points of
the booking price (rounded half-up). The refund is added to the customer's store credit.
"""
from . import config, money, timeutil
from .errors import PolicyError


def refund_bp(notice_minutes):
    for min_notice, bp in config.CANCELLATION_TIERS:
        if notice_minutes >= min_notice:
            return bp
    return 0


class CancellationService:
    def __init__(self, app):
        self.app = app
        self.bookings = app.bookings

    def preview(self, booking_id):
        """``(notice_minutes, refund_bp, refund_cents)`` if the booking were cancelled now."""
        booking = self.bookings.get(booking_id)
        notice = timeutil.whole_minutes_until(self.app.now(), booking.start)
        bp = refund_bp(notice)
        return notice, bp, money.apply_bp(booking.price_cents, bp)

    def cancel(self, booking_id, reason=""):
        booking = self.bookings.get(booking_id)
        if not booking.is_confirmed:
            raise PolicyError(f"booking {booking.id} is already {booking.status}")
        now = self.app.now()
        if now >= booking.start:
            raise PolicyError(f"booking {booking.id} has already started")

        notice, bp, refund = self.preview(booking.id)
        booking.status = "cancelled"
        booking.cancelled_at = now
        booking.refund_cents = refund
        if reason:
            booking.notes = (booking.notes + " | " if booking.notes else "") + f"cancelled: {reason.strip()}"
        self.bookings.save(booking)
        self.app.availability.refresh(booking)

        if refund:
            self.app.customer_service.add_credit(booking.customer_id, refund, f"refund {booking.id}")
        self.app.audit.record("booking.cancel", booking.id, now, notice_minutes=notice,
                              refund=refund)
        return booking
