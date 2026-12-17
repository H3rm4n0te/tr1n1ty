"""Application object: wires storage, repositories, the availability index and services.

    app = App("data")                      # real clock
    app = App("data", now=some_utc_dt)     # fixed clock (tests, back-dating)

Everything in one process should share one App so that the repositories' caches and the
availability index stay consistent (README.md "Caches").
"""
import os

from . import timeutil
from .audit import AuditLog
from .availability import AvailabilityIndex
from .booking_service import BookingService
from .cancellation import CancellationService
from .customers import CustomerService
from .discounts import PromoService
from .pricing import PricingEngine
from .repository import BookingRepository, CustomerRepository, PromoRepository, RoomRepository
from .rooms import RoomService
from .storage import JsonStore


class App:
    def __init__(self, data_dir, now=None):
        if now is not None:
            now = timeutil.ensure_utc(now)
        self._fixed_now = now
        self.store = JsonStore(data_dir)
        self.audit = AuditLog(os.path.join(self.store.root, "audit.log"))

        self.rooms = RoomRepository(self.store)
        self.customers = CustomerRepository(self.store)
        self.promos = PromoRepository(self.store)
        self.bookings = BookingRepository(self.store)

        self.availability = AvailabilityIndex(self.rooms, self.bookings)
        self.pricing = PricingEngine(self.rooms, self.customers, self.promos)

        self.room_service = RoomService(self)
        self.customer_service = CustomerService(self)
        self.promo_service = PromoService(self)
        self.booking_service = BookingService(self)
        self.cancellation_service = CancellationService(self)

    def now(self):
        return self._fixed_now if self._fixed_now is not None else timeutil.utc_now()

    def set_now(self, now):
        """Move the fixed clock (tests). ``None`` switches back to the real clock."""
        self._fixed_now = timeutil.ensure_utc(now) if now is not None else None
