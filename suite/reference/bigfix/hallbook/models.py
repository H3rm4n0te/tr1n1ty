"""Plain data classes and their JSON (dict) representations.

Datetimes are stored as UTC strings (``timeutil.format_utc``); local calendar days (promo
validity) as ISO dates. Money is integer cents, percentages basis points.
"""
from dataclasses import dataclass, field, asdict
from datetime import timedelta

from . import timeutil


@dataclass
class Room:
    id: str
    name: str
    capacity: int
    hourly_rate_cents: int
    cleanup_minutes: int = 0
    features: list = field(default_factory=list)
    active: bool = True

    def to_dict(self):
        d = asdict(self)
        d["features"] = sorted(self.features)
        return d

    @classmethod
    def from_dict(cls, d):
        return cls(id=d["id"], name=d["name"], capacity=int(d["capacity"]),
                   hourly_rate_cents=int(d["hourly_rate_cents"]),
                   cleanup_minutes=int(d.get("cleanup_minutes", 0)),
                   features=list(d.get("features", [])), active=bool(d.get("active", True)))


@dataclass
class Customer:
    id: str
    name: str
    email: str
    tier: str = "standard"
    credit_cents: int = 0

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(id=d["id"], name=d["name"], email=d["email"], tier=d.get("tier", "standard"),
                   credit_cents=int(d.get("credit_cents", 0)))


@dataclass
class Promo:
    code: str
    percent_bp: int
    first_day: object            # datetime.date, local calendar day, inclusive
    last_day: object             # datetime.date, local calendar day, inclusive
    max_uses: object = None      # int or None (unlimited)
    uses: int = 0

    @property
    def id(self):
        return self.code

    def to_dict(self):
        return {"code": self.code, "percent_bp": self.percent_bp,
                "first_day": self.first_day.isoformat(), "last_day": self.last_day.isoformat(),
                "max_uses": self.max_uses, "uses": self.uses}

    @classmethod
    def from_dict(cls, d):
        return cls(code=d["code"], percent_bp=int(d["percent_bp"]),
                   first_day=timeutil.parse_date(d["first_day"]),
                   last_day=timeutil.parse_date(d["last_day"]),
                   max_uses=d.get("max_uses"), uses=int(d.get("uses", 0)))


@dataclass
class Booking:
    id: object                   # str once saved, None before
    room_id: str
    customer_id: str
    start: object                # aware UTC datetime
    end: object                  # aware UTC datetime, exclusive
    attendees: int
    price_cents: int
    status: str = "confirmed"
    promo_code: object = None
    notes: str = ""
    created_at: object = None    # aware UTC datetime
    cancelled_at: object = None  # aware UTC datetime
    refund_cents: int = 0

    @property
    def duration_minutes(self):
        return timeutil.minutes_between(self.start, self.end)

    @property
    def is_confirmed(self):
        return self.status == "confirmed"

    def occupied_until(self, cleanup_minutes):
        """End of the time the room is unavailable: booking end plus the room's cleanup buffer."""
        return self.end + timedelta(minutes=cleanup_minutes)

    @property
    def retained_cents(self):
        """Money the venue keeps: the full price if confirmed, price minus refund if cancelled."""
        if self.status == "cancelled":
            return self.price_cents - self.refund_cents
        return self.price_cents

    def to_dict(self):
        def ts(v):
            return timeutil.format_utc(v) if v is not None else None
        return {"id": self.id, "room_id": self.room_id, "customer_id": self.customer_id,
                "start": ts(self.start), "end": ts(self.end), "attendees": self.attendees,
                "price_cents": self.price_cents, "status": self.status,
                "promo_code": self.promo_code, "notes": self.notes,
                "created_at": ts(self.created_at), "cancelled_at": ts(self.cancelled_at),
                "refund_cents": self.refund_cents}

    @classmethod
    def from_dict(cls, d):
        def ts(v):
            return timeutil.parse_utc(v) if v else None
        return cls(id=d["id"], room_id=d["room_id"], customer_id=d["customer_id"],
                   start=ts(d["start"]), end=ts(d["end"]), attendees=int(d["attendees"]),
                   price_cents=int(d["price_cents"]), status=d.get("status", "confirmed"),
                   promo_code=d.get("promo_code"), notes=d.get("notes", ""),
                   created_at=ts(d.get("created_at")), cancelled_at=ts(d.get("cancelled_at")),
                   refund_cents=int(d.get("refund_cents", 0)))
