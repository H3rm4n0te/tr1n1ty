"""Creating, moving and looking up bookings."""
from . import discounts, validation
from .errors import ConflictError, PolicyError
from .models import Booking


class BookingService:
    def __init__(self, app):
        self.app = app
        self.bookings = app.bookings
        self.rooms = app.rooms
        self.customers = app.customers
        self.index = app.availability
        self.pricing = app.pricing

    def quote(self, room_id, customer_id, start, end, promo_code=None):
        validation.booking_times(start, end)
        promo_code = validation.promo_code(promo_code) if promo_code else None
        return self.pricing.quote(room_id, customer_id, start, end, promo_code)

    def create(self, room_id, customer_id, start, end, attendees=1, promo_code=None, notes=""):
        room = self.rooms.get(room_id)
        customer = self.customers.get(customer_id)
        if not room.active:
            raise PolicyError(f"room {room.id} is not available for new bookings")
        validation.booking_times(start, end)
        validation.not_in_past(start, self.app.now())
        attendees = validation.attendees(room, attendees)
        promo_code = validation.promo_code(promo_code) if promo_code else None

        clashes = self.index.conflicts(room.id, start, end)
        if clashes:
            raise ConflictError(f"room {room.id} is not free: overlaps {', '.join(clashes)}")

        quote = self.pricing.quote(room.id, customer.id, start, end, promo_code)
        booking = Booking(id=None, room_id=room.id, customer_id=customer.id, start=start, end=end,
                          attendees=attendees, price_cents=quote.total_cents, promo_code=promo_code,
                          notes=(notes or "").strip(), created_at=self.app.now())
        self.bookings.add(booking)
        self.index.refresh(booking)
        if promo_code:
            discounts.record_use(self.app.promos, promo_code)
        self.app.audit.record("booking.create", booking.id, self.app.now(), room=room.id,
                              price=booking.price_cents)
        return booking

    def reschedule(self, booking_id, start, end):
        """Move a confirmed booking to new times in the same room and re-price it.

        The promo code (if any) stays attached without being checked or used again.
        """
        booking = self.bookings.get(booking_id)
        if not booking.is_confirmed:
            raise PolicyError(f"booking {booking.id} is {booking.status}")
        validation.booking_times(start, end)
        validation.not_in_past(start, self.app.now())
        clashes = self.index.conflicts(booking.room_id, start, end, ignore=booking.id)
        if clashes:
            raise ConflictError(f"room {booking.room_id} is not free: overlaps {', '.join(clashes)}")
        quote = self.pricing.quote(booking.room_id, booking.customer_id, start, end,
                                   booking.promo_code, check_promo=False)
        old = (booking.start, booking.end, booking.price_cents)
        booking.start, booking.end, booking.price_cents = start, end, quote.total_cents
        self.bookings.save(booking)
        self.index.refresh(booking)
        self.app.audit.record("booking.reschedule", booking.id, self.app.now(),
                              old_price=old[2], price=booking.price_cents)
        return booking

    def get(self, booking_id):
        return self.bookings.get(booking_id)

    def all(self):
        return self.bookings.all()
