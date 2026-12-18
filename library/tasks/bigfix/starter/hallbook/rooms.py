"""Room management."""
from . import money, validation
from .errors import ConflictError, PolicyError
from .models import Room


class RoomService:
    def __init__(self, app):
        self.app = app
        self.rooms = app.rooms

    def add(self, room_id, name, capacity, hourly_rate, cleanup_minutes=0, features=()):
        room_id = validation.room_id(room_id)
        if self.rooms.exists(room_id):
            raise ConflictError(f"room {room_id} already exists")
        room = Room(id=room_id, name=validation.name(name, "room name"),
                    capacity=validation.positive_int(capacity, "capacity", 5000),
                    hourly_rate_cents=self._rate(hourly_rate),
                    cleanup_minutes=validation.non_negative_int(cleanup_minutes, "cleanup minutes"),
                    features=sorted({f.strip().lower() for f in features if f.strip()}))
        self.rooms.save(room)
        self.app.audit.record("room.add", room.id, self.app.now(), rate=room.hourly_rate_cents)
        return room

    @staticmethod
    def _rate(value):
        cents = money.parse_amount(value) if isinstance(value, str) else int(value)
        if cents <= 0:
            raise PolicyError("hourly rate must be positive")
        return cents

    def set_rate(self, room_id, hourly_rate):
        """Change the hourly rate. Existing bookings keep the price they were sold at."""
        room = self.rooms.get(room_id)
        old = room.hourly_rate_cents
        room.hourly_rate_cents = self._rate(hourly_rate)
        self.rooms.save(room)
        self.app.audit.record("room.rate", room.id, self.app.now(), old=old, new=room.hourly_rate_cents)
        return room

    def deactivate(self, room_id):
        """Stop selling a room. Existing bookings stay valid."""
        room = self.rooms.get(room_id)
        room.active = False
        self.rooms.save(room)
        self.app.audit.record("room.deactivate", room.id, self.app.now())
        return room

    def get(self, room_id):
        return self.rooms.get(room_id)

    def list(self, include_inactive=False):
        return self.rooms.all() if include_inactive else self.rooms.active()
