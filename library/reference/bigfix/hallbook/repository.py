"""Repositories: typed access to the JSON store with a per-process cache.

Each repository loads its collection once (lazily) and keeps model objects in memory.
Callers always receive *copies*: mutating a returned object changes nothing until it is
passed back to ``save()``. ``save()`` writes through to the store and updates the cache, so
everything that reads through the same repository sees the change immediately.

Derived in-memory structures that live outside the repositories (the availability index in
availability.py) are NOT updated by ``save()``; see README.md "Caches".
"""
import copy

from .errors import NotFoundError
from .models import Booking, Customer, Promo, Room


class _Repository:
    collection = None
    model = None
    key_field = "id"
    label = "record"

    def __init__(self, store):
        self.store = store
        self._cache = None

    def _items(self):
        if self._cache is None:
            self._cache = {}
            for rec in self.store.all(self.collection):
                obj = self.model.from_dict(rec)
                self._cache[getattr(obj, self.key_field)] = obj
        return self._cache

    def invalidate(self):
        """Drop the cache; the next read reloads from disk."""
        self._cache = None

    def find(self, key):
        obj = self._items().get(key)
        return copy.deepcopy(obj) if obj is not None else None

    def get(self, key):
        obj = self.find(key)
        if obj is None:
            raise NotFoundError(f"{self.label} {key} not found")
        return obj

    def exists(self, key):
        return key in self._items()

    def all(self):
        items = self._items()
        return [copy.deepcopy(items[k]) for k in sorted(items)]

    def save(self, obj):
        key = getattr(obj, self.key_field)
        self.store.put(self.collection, key, obj.to_dict())
        self._items()[key] = copy.deepcopy(obj)
        return obj

    def count(self):
        return len(self._items())


class RoomRepository(_Repository):
    collection, model, label = "rooms", Room, "room"

    def active(self):
        return [r for r in self.all() if r.active]


class CustomerRepository(_Repository):
    collection, model, label = "customers", Customer, "customer"

    def by_email(self, email):
        email = email.strip().lower()
        for c in self.all():
            if c.email.lower() == email:
                return c
        return None


class PromoRepository(_Repository):
    collection, model, label = "promos", Promo, "promo code"
    key_field = "code"


class BookingRepository(_Repository):
    collection, model, label = "bookings", Booking, "booking"

    def add(self, booking):
        """Store a new booking, assign its id and return it."""
        rec = booking.to_dict()
        rec.pop("id", None)
        booking.id = self.store.insert(self.collection, rec)
        self._items()[booking.id] = copy.deepcopy(booking)
        return booking

    def for_room(self, room_id):
        return [b for b in self.all() if b.room_id == room_id]

    def for_customer(self, customer_id):
        return [b for b in self.all() if b.customer_id == customer_id]

    def starting_in(self, start, end):
        """Bookings whose start lies in the half-open UTC interval ``[start, end)``."""
        return [b for b in self.all() if start <= b.start < end]
