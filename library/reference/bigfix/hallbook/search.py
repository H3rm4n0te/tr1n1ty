"""Filtering, sorting and paginating bookings (used by ``hallbook list``)."""
from dataclasses import dataclass

from . import config, timeutil, validation
from .errors import ValidationError


@dataclass
class BookingFilter:
    room_id: object = None
    customer_id: object = None
    status: object = None        # "confirmed", "cancelled" or None for both
    first_day: object = None     # local day, inclusive, on the booking start
    last_day: object = None      # local day, inclusive, on the booking start
    text: object = None          # case-insensitive substring of the notes

    def matches(self, b):
        if self.room_id and b.room_id != self.room_id:
            return False
        if self.customer_id and b.customer_id != self.customer_id:
            return False
        if self.status and b.status != self.status:
            return False
        if self.first_day is not None and b.start < timeutil.local_day_bounds(self.first_day)[0]:
            return False
        if self.last_day is not None and b.start >= timeutil.local_day_bounds(self.last_day)[1]:
            return False
        if self.text and self.text.lower() not in (b.notes or "").lower():
            return False
        return True


SORT_KEYS = {
    "start": lambda b: (b.start, b.id),
    "price": lambda b: (-b.price_cents, b.start, b.id),
    "created": lambda b: (b.created_at, b.id),
    "room": lambda b: (b.room_id, b.start, b.id),
}


@dataclass
class Page:
    items: list
    page: int
    page_size: int
    total: int
    total_pages: int

    @property
    def has_next(self):
        return self.page < self.total_pages

    @property
    def has_previous(self):
        return self.page > 1

    @property
    def first_number(self):
        """1-based position of the first item on this page (0 if the page is empty)."""
        return (self.page - 1) * self.page_size + 1 if self.items else 0

    @property
    def last_number(self):
        return self.first_number + len(self.items) - 1 if self.items else 0


def paginate(items, page=1, page_size=None):
    """Return page ``page`` (1-based) of ``items``.

    ``total_pages`` is the number of pages needed to show every item (an empty list has one
    empty page). Asking for a page after the last one raises ValidationError.
    """
    page = validation.page(page)
    page_size = validation.page_size(config.DEFAULT_PAGE_SIZE if page_size is None else page_size)
    total = len(items)
    total_pages = max(1, -(-total // page_size))
    if page > total_pages:
        raise ValidationError(f"page {page} does not exist (last page is {total_pages})")
    offset = (page - 1) * page_size
    return Page(items=items[offset:offset + page_size], page=page, page_size=page_size,
                total=total, total_pages=total_pages)


def search(bookings, flt=None, sort="start", page=1, page_size=None):
    if sort not in SORT_KEYS:
        raise ValidationError(f"unknown sort {sort!r} (choose from {', '.join(SORT_KEYS)})")
    flt = flt or BookingFilter()
    if flt.first_day and flt.last_day and flt.last_day < flt.first_day:
        raise ValidationError("date range is backwards")
    found = sorted((b for b in bookings if flt.matches(b)), key=SORT_KEYS[sort])
    return paginate(found, page, page_size)
