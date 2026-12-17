"""CSV export. Times are written in venue local time, money as decimal strings."""
import csv

from . import money, timeutil

BOOKING_COLUMNS = ["id", "room_id", "customer_id", "start_local", "end_local", "minutes",
                   "attendees", "status", "price", "refund", "promo_code", "notes"]


def booking_rows(bookings):
    for b in sorted(bookings, key=lambda b: (b.start, b.id)):
        yield {"id": b.id, "room_id": b.room_id, "customer_id": b.customer_id,
               "start_local": timeutil.format_local(b.start), "end_local": timeutil.format_local(b.end),
               "minutes": b.duration_minutes, "attendees": b.attendees, "status": b.status,
               "price": money.format_cents(b.price_cents), "refund": money.format_cents(b.refund_cents),
               "promo_code": b.promo_code or "", "notes": b.notes}


def write_bookings_csv(bookings, fh):
    writer = csv.DictWriter(fh, fieldnames=BOOKING_COLUMNS, lineterminator="\n")
    writer.writeheader()
    n = 0
    for row in booking_rows(bookings):
        writer.writerow(row)
        n += 1
    return n


def write_revenue_csv(rows, fh):
    writer = csv.writer(fh, lineterminator="\n")
    writer.writerow(["day", "bookings", "cancelled", "revenue"])
    for r in rows:
        writer.writerow([r["day"].isoformat(), r["bookings"], r["cancelled"],
                         money.format_cents(r["revenue_cents"])])
    return len(rows)
