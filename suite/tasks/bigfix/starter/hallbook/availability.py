"""Availability index: which rooms are occupied when.

The index is built once per process from the booking repository and then kept up to date
in memory - it is never re-read from disk. A confirmed booking occupies its room for the
half-open interval ``[start, end + room.cleanup_minutes)``; cancelled bookings occupy
nothing.

Contract (README.md "Caches"): any code that creates a booking or changes a booking's
room, start, end or status must call ``AvailabilityIndex.refresh(booking)`` after saving
it. ``refresh`` is idempotent and handles every case (new, moved, cancelled).
"""
from datetime import timedelta

from . import config, timeutil


class AvailabilityIndex:
    def __init__(self, rooms, bookings):
        self.rooms = rooms
        self._busy = {}          # room_id -> {booking_id: (start, occupied_end)}
        for booking in bookings.all():
            self.refresh(booking)

    # -- maintenance -----------------------------------------------------------------------
    def refresh(self, booking):
        """Re-index one booking after it was created or changed."""
        for slots in self._busy.values():
            slots.pop(booking.id, None)
        if booking.is_confirmed:
            cleanup = self._cleanup(booking.room_id)
            self._busy.setdefault(booking.room_id, {})[booking.id] = (
                booking.start, booking.occupied_until(cleanup))

    def forget(self, booking_id):
        for slots in self._busy.values():
            slots.pop(booking_id, None)

    def _cleanup(self, room_id):
        room = self.rooms.find(room_id)
        return room.cleanup_minutes if room else 0

    # -- queries ---------------------------------------------------------------------------
    def conflicts(self, room_id, start, end, ignore=None):
        """Ids of confirmed bookings that clash with a new booking ``[start, end)`` in room.

        The new booking would occupy ``[start, end + cleanup)``; it clashes with an existing
        booking when the two occupied intervals overlap (half-open, so touching is fine).
        """
        occupied_end = end + timedelta(minutes=self._cleanup(room_id))
        clashes = []
        for booking_id, (b_start, b_end) in self._busy.get(room_id, {}).items():
            if booking_id == ignore:
                continue
            if timeutil.intervals_overlap(start, occupied_end, b_start, b_end):
                clashes.append(booking_id)
        return sorted(clashes)

    def is_free(self, room_id, start, end, ignore=None):
        return not self.conflicts(room_id, start, end, ignore=ignore)

    def busy_intervals(self, room_id, start, end):
        """Occupied intervals of a room clipped to ``[start, end)``, sorted by start."""
        out = []
        for b_start, b_end in self._busy.get(room_id, {}).values():
            if timeutil.intervals_overlap(start, end, b_start, b_end):
                out.append((max(start, b_start), min(end, b_end)))
        return sorted(out)

    def free_slots(self, room_id, day, min_minutes=None):
        """Free gaps of a room during one local day, as ``(start, end)`` UTC pairs.

        A gap is listed only if a booking of ``min_minutes`` (default
        config.MIN_BOOKING_MINUTES) plus the room's cleanup buffer fits in it.
        """
        if min_minutes is None:
            min_minutes = config.MIN_BOOKING_MINUTES
        need = min_minutes + self._cleanup(room_id)
        day_start, day_end = timeutil.local_day_bounds(day)
        gaps = []
        cursor = day_start
        for b_start, b_end in self.busy_intervals(room_id, day_start, day_end):
            if b_start > cursor:
                gaps.append((cursor, b_start))
            cursor = max(cursor, b_end)
        if cursor < day_end:
            gaps.append((cursor, day_end))
        return [(s, e) for s, e in gaps if timeutil.minutes_between(s, e) >= need]

    def occupied_minutes(self, room_id, start, end):
        return sum(timeutil.minutes_between(s, e) for s, e in self.busy_intervals(room_id, start, end))
