"""Day sheet for the front desk: every confirmed booking that occupies part of a local day."""
from . import timeutil


def day_schedule(app, day):
    """Entries for local ``day``, sorted by start, then room id, then booking id.

    A booking is listed on every local day it overlaps. ``from``/``to`` are clipped to the
    day and marked with ``continues_before``/``continues_after`` when the booking runs past
    the day's boundaries.
    """
    day_start, day_end = timeutil.local_day_bounds(day)
    customers = {c.id: c for c in app.customers.all()}
    entries = []
    for b in app.bookings.all():
        if not b.is_confirmed or not timeutil.intervals_overlap(b.start, b.end, day_start, day_end):
            continue
        entries.append({
            "booking_id": b.id, "room_id": b.room_id, "customer_id": b.customer_id,
            "customer_name": customers[b.customer_id].name if b.customer_id in customers else "?",
            "start": b.start, "end": b.end,
            "from": max(b.start, day_start), "to": min(b.end, day_end),
            "continues_before": b.start < day_start, "continues_after": b.end > day_end,
            "attendees": b.attendees,
        })
    entries.sort(key=lambda e: (e["start"], e["room_id"], e["booking_id"]))
    return entries


def render_schedule(day, entries):
    out = [f"Schedule for {day.isoformat()} ({len(entries)} bookings)"]
    for e in entries:
        frm = "..." if e["continues_before"] else timeutil.format_local_time(e["from"])
        to = "..." if e["continues_after"] else timeutil.format_local_time(e["to"])
        out.append(f"{frm:>5}-{to:<5} {e['room_id']:<8} {e['booking_id']}  "
                   f"{e['customer_name']} ({e['attendees']} people)")
    return "\n".join(out)
